"""
SQL generation using Azure OpenAI.
Builds structured prompts and parses LLM responses.
"""
import json
from openai import AzureOpenAI
from app.models import LLMOutput, SchemaTable
from app.config import Settings
from app.prompts.templates import (
    SYSTEM_PROMPT,
    SCHEMA_CONTEXT_TEMPLATE,
    FEW_SHOT_EXAMPLES,
    USER_QUERY_TEMPLATE,
    SELF_CORRECTION_PROMPT,
    METADATA_PROMPT,
)
from app.schema.loader import format_schema_for_prompt


def generate_sql(
    question: str,
    tables: list[SchemaTable],
    conversation_context: str,
    client: AzureOpenAI,
    settings: Settings,
) -> LLMOutput:
    """Generate T-SQL from a natural language question."""
    schema_text = format_schema_for_prompt(tables)
    system = SYSTEM_PROMPT.format(max_rows=settings.max_result_rows)
    schema_ctx = SCHEMA_CONTEXT_TEMPLATE.format(schema=schema_text)
    user_msg = USER_QUERY_TEMPLATE.format(question=question)

    messages = [
        {"role": "system", "content": system + schema_ctx + FEW_SHOT_EXAMPLES},
    ]

    if conversation_context:
        messages.append({"role": "system", "content": conversation_context})

    messages.append({"role": "user", "content": user_msg})

    response = client.chat.completions.create(
        model=settings.azure_openai_deployment,
        messages=messages,
        temperature=0,
        max_tokens=2000,
        response_format={"type": "json_object"},
    )

    return _parse_llm_response(response.choices[0].message.content)


def generate_correction(
    question: str,
    previous_sql: str,
    error: str,
    tables: list[SchemaTable],
    client: AzureOpenAI,
    settings: Settings,
) -> LLMOutput:
    """Ask the LLM to fix a failed SQL query."""
    schema_text = format_schema_for_prompt(tables)
    system = SYSTEM_PROMPT.format(max_rows=settings.max_result_rows)
    schema_ctx = SCHEMA_CONTEXT_TEMPLATE.format(schema=schema_text)

    # Sanitize error message to avoid leaking internals
    safe_error = _sanitize_error(error)

    correction = SELF_CORRECTION_PROMPT.format(
        error=safe_error, question=question, sql=previous_sql
    )

    messages = [
        {"role": "system", "content": system + schema_ctx},
        {"role": "user", "content": correction},
    ]

    response = client.chat.completions.create(
        model=settings.azure_openai_deployment,
        messages=messages,
        temperature=0,
        max_tokens=2000,
        response_format={"type": "json_object"},
    )

    return _parse_llm_response(response.choices[0].message.content)


def answer_metadata_question(
    question: str,
    schema_text: str,
    client: AzureOpenAI,
    settings: Settings,
) -> str:
    """Answer a question about the database schema."""
    prompt = METADATA_PROMPT.format(schema=schema_text, question=question)

    response = client.chat.completions.create(
        model=settings.azure_openai_deployment,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=1000,
    )

    return response.choices[0].message.content.strip()


def _parse_llm_response(content: str) -> LLMOutput:
    """Parse the structured JSON response from the LLM."""
    try:
        data = json.loads(content)
        return LLMOutput(
            intent=data.get("intent", ""),
            relevant_tables=data.get("relevant_tables", []),
            relevant_columns=data.get("relevant_columns", []),
            assumptions=data.get("assumptions", []),
            sql=data.get("sql", ""),
            explanation=data.get("explanation", ""),
        )
    except (json.JSONDecodeError, KeyError):
        # If parsing fails, try to extract SQL directly
        return LLMOutput(
            intent="parse_error",
            explanation="Failed to parse LLM response. Raw output: " + content[:200],
        )


def _sanitize_error(error: str) -> str:
    """Remove sensitive details from SQL error messages."""
    # Strip connection strings, server names, file paths
    import re
    sanitized = re.sub(r"(server|host|Server)[\s=:]+\S+", "[server]", error)
    sanitized = re.sub(r"(password|pwd|Password)[\s=:]+\S+", "[redacted]", sanitized)
    sanitized = re.sub(r"[A-Za-z]:\\[^\s]+", "[path]", sanitized)
    return sanitized[:500]
