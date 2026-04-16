"""
Pipeline orchestrator. Wires all stages together:
Intent -> Schema Linking -> SQL Generation -> Validation -> Execution
Handles self-correction retries and conversation state updates.
"""
from __future__ import annotations

import time
import uuid
from openai import AzureOpenAI
from app.config import Settings
from app.models import Intent, ChatResponse, SQLResult, SchemaTable
from app.pipeline.intent import classify_intent
from app.pipeline.schema_linker import SchemaLinker
from app.pipeline.sql_generator import (
    generate_sql,
    generate_correction,
    answer_metadata_question,
)
from app.pipeline.validator import validate_sql, SQLValidationError
from app.pipeline.executor import execute_sql
from app.schema.loader import format_schema_for_prompt
from app.conversation.state import ConversationManager
from app.utils.logging import QueryLogger, QueryLog


GENERAL_RESPONSES = {
    "hello": "Hello! I can help you query the database. Ask me anything about your data.",
    "hi": "Hi there! What would you like to know about your data?",
    "hey": "Hey! Ready to help you explore the data. What's your question?",
    "help": "I can answer questions about your database in plain English. "
            "Try asking things like 'How many customers do we have?' or "
            "'Show me top 10 products by revenue'.",
    "thanks": "You're welcome! Let me know if you have more questions.",
    "thank you": "Happy to help! Ask away if you need anything else.",
    "bye": "Goodbye! Come back anytime you need data.",
}


class NL2SQLPipeline:
    def __init__(
        self,
        settings: Settings,
        tables: list[SchemaTable],
        client: AzureOpenAI,
    ):
        self.settings = settings
        self.tables = tables
        self.client = client
        self.schema_linker = SchemaLinker(tables)
        self.conversation = ConversationManager()
        self.logger = QueryLogger(settings.log_level)
        self._full_schema_text = format_schema_for_prompt(tables)

    def process(self, message: str, session_id: str | None = None) -> ChatResponse:
        """Process a user message through the full pipeline."""
        session_id = session_id or str(uuid.uuid4())
        start_time = time.time()
        log_entry = QueryLog(session_id=session_id, user_query=message)

        # Stage 1: Intent Classification
        intent = classify_intent(message, self.client, self.settings)
        log_entry.intent = intent.value

        if intent == Intent.GENERAL_CHAT:
            return self._handle_general_chat(message)

        if intent == Intent.METADATA:
            return self._handle_metadata(message)

        if intent == Intent.CLARIFICATION:
            return ChatResponse(
                message="Could you provide more detail? For example, which tables or "
                        "metrics are you interested in?",
                intent=Intent.CLARIFICATION,
            )

        # Stage 2: Schema Linking
        relevant_tables = self.schema_linker.link(message)
        if not relevant_tables:
            return ChatResponse(
                message="I could not find any relevant tables for your question. "
                        "Could you rephrase or be more specific?",
                intent=Intent.CLARIFICATION,
            )

        # Get conversation context
        conv_context = self.conversation.format_for_prompt(session_id)

        # Stage 3: SQL Generation
        llm_output = generate_sql(
            question=message,
            tables=relevant_tables,
            conversation_context=conv_context,
            client=self.client,
            settings=self.settings,
        )
        log_entry.generated_sql = llm_output.sql

        if not llm_output.sql:
            return ChatResponse(
                message=llm_output.explanation or "I was not able to generate a query for that question.",
                intent=Intent.DATA_QUERY,
            )

        # Stage 4: Validation and Execution (with retries)
        result = self._validate_and_execute(
            question=message,
            llm_output_sql=llm_output.sql,
            relevant_tables=relevant_tables,
            log_entry=log_entry,
        )

        # Update conversation state
        self.conversation.update_state(
            session_id=session_id,
            entities=llm_output.relevant_tables,
            topic=llm_output.intent,
            last_sql=llm_output.sql if result.success else None,
        )

        # Log
        log_entry.execution_success = result.success
        log_entry.row_count = result.row_count
        log_entry.latency_ms = (time.time() - start_time) * 1000
        if result.error:
            log_entry.error = result.error
        self.logger.log_query(log_entry)

        # Build response
        if result.success:
            explanation = llm_output.explanation
            if result.row_count == 0:
                explanation += "\n\nThe query returned no results."
            return ChatResponse(
                message=explanation,
                intent=Intent.DATA_QUERY,
                sql=llm_output.sql,
                result=result,
            )
        else:
            return ChatResponse(
                message=f"I ran into an issue: {result.error}",
                intent=Intent.DATA_QUERY,
                sql=llm_output.sql,
            )

    def _validate_and_execute(
        self,
        question: str,
        llm_output_sql: str,
        relevant_tables: list[SchemaTable],
        log_entry: QueryLog,
    ) -> SQLResult:
        """Validate, execute, and retry on failure."""
        sql = llm_output_sql

        for attempt in range(1 + self.settings.max_retries):
            # Validate
            try:
                validated_sql = validate_sql(
                    sql, relevant_tables, self.settings.max_result_rows
                )
            except SQLValidationError as e:
                if attempt < self.settings.max_retries:
                    correction = generate_correction(
                        question=question,
                        previous_sql=sql,
                        error=str(e),
                        tables=relevant_tables,
                        client=self.client,
                        settings=self.settings,
                    )
                    sql = correction.sql
                    log_entry.retries += 1
                    continue
                return SQLResult(success=False, error=str(e))

            # Execute
            result = execute_sql(validated_sql, self.settings)
            if result.success:
                return result

            # Retry on execution error
            if attempt < self.settings.max_retries and result.error:
                correction = generate_correction(
                    question=question,
                    previous_sql=validated_sql,
                    error=result.error,
                    tables=relevant_tables,
                    client=self.client,
                    settings=self.settings,
                )
                sql = correction.sql
                log_entry.retries += 1
                continue

            return result

        return SQLResult(success=False, error="Failed after multiple retries.")

    def _handle_general_chat(self, message: str) -> ChatResponse:
        lower = message.lower().strip()
        for key, response in GENERAL_RESPONSES.items():
            if key in lower:
                return ChatResponse(message=response, intent=Intent.GENERAL_CHAT)
        return ChatResponse(
            message="I am a database assistant. Ask me questions about your data!",
            intent=Intent.GENERAL_CHAT,
        )

    def _handle_metadata(self, message: str) -> ChatResponse:
        answer = answer_metadata_question(
            question=message,
            schema_text=self._full_schema_text,
            client=self.client,
            settings=self.settings,
        )
        return ChatResponse(message=answer, intent=Intent.METADATA)
