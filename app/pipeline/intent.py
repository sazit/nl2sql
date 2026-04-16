"""
Intent classification for incoming user messages.
Routes messages to the right pipeline stage.
"""
from __future__ import annotations

import json
from openai import AzureOpenAI
from app.models import Intent
from app.prompts.templates import INTENT_CLASSIFICATION_PROMPT
from app.config import Settings

# Keywords that strongly signal a data query
DATA_KEYWORDS = {
    "how many", "count", "total", "sum", "average", "avg", "show me",
    "list", "find", "get", "top", "bottom", "highest", "lowest",
    "compare", "between", "more than", "less than", "greater",
    "sales", "revenue", "orders", "customers", "products",
    "last month", "this year", "yesterday", "today",
    "group by", "per", "by region", "by category", "breakdown",
}

METADATA_KEYWORDS = {
    "what tables", "which tables", "what columns", "describe table",
    "schema", "what fields", "show tables", "list tables",
    "what data", "structure",
}

CHAT_KEYWORDS = {
    "hello", "hi", "hey", "thanks", "thank you", "bye",
    "help", "what can you do", "who are you",
}


def classify_intent_fast(message: str) -> Intent | None:
    """Quick keyword-based classification. Returns None if unsure."""
    lower = message.lower().strip()

    for kw in CHAT_KEYWORDS:
        if lower.startswith(kw) or lower == kw:
            return Intent.GENERAL_CHAT

    for kw in METADATA_KEYWORDS:
        if kw in lower:
            return Intent.METADATA

    matches = sum(1 for kw in DATA_KEYWORDS if kw in lower)
    if matches >= 1:
        return Intent.DATA_QUERY

    return None


def classify_intent_llm(message: str, client: AzureOpenAI, settings: Settings) -> Intent:
    """Use the LLM for ambiguous cases."""
    prompt = INTENT_CLASSIFICATION_PROMPT.format(message=message)

    response = client.chat.completions.create(
        model=settings.azure_openai_deployment,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=20,
    )

    result = response.choices[0].message.content.strip().lower()

    mapping = {
        "general_chat": Intent.GENERAL_CHAT,
        "metadata": Intent.METADATA,
        "data_query": Intent.DATA_QUERY,
        "clarification": Intent.CLARIFICATION,
    }
    return mapping.get(result, Intent.CLARIFICATION)


def classify_intent(message: str, client: AzureOpenAI, settings: Settings) -> Intent:
    """Classify with fast keywords first, fall back to LLM."""
    fast = classify_intent_fast(message)
    if fast is not None:
        return fast
    return classify_intent_llm(message, client, settings)
