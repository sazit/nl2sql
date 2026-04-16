"""
Structured conversation state management.
Tracks entities, filters, and context across turns instead of raw message history.
"""
from __future__ import annotations

from app.models import ConversationState

MAX_TURNS = 5


class ConversationManager:
    def __init__(self):
        self._sessions: dict[str, ConversationState] = {}

    def get_state(self, session_id: str) -> ConversationState:
        if session_id not in self._sessions:
            self._sessions[session_id] = ConversationState()
        return self._sessions[session_id]

    def update_state(
        self,
        session_id: str,
        entities: list[str] | None = None,
        filters: dict[str, str] | None = None,
        time_range: str | None = None,
        metric: str | None = None,
        topic: str | None = None,
        last_sql: str | None = None,
    ):
        state = self.get_state(session_id)
        state.turn_count += 1

        if entities:
            # Keep unique, most recent entities up front
            combined = entities + [e for e in state.entities if e not in entities]
            state.entities = combined[:10]

        if filters:
            state.filters.update(filters)

        if time_range is not None:
            state.time_range = time_range

        if metric is not None:
            state.metric = metric

        if topic is not None:
            state.topic = topic

        if last_sql is not None:
            state.last_sql = last_sql

        # Reset context on topic shift (simple heuristic)
        if state.turn_count > MAX_TURNS and topic and topic != state.topic:
            self.reset_session(session_id)
            state = self.get_state(session_id)
            state.topic = topic

    def reset_session(self, session_id: str):
        self._sessions.pop(session_id, None)

    def format_for_prompt(self, session_id: str) -> str:
        state = self.get_state(session_id)
        if state.turn_count == 0:
            return ""

        parts = []
        if state.topic:
            parts.append(f"Topic: {state.topic}")
        if state.entities:
            parts.append(f"Entities: {', '.join(state.entities)}")
        if state.filters:
            filters_str = ", ".join(f"{k}={v}" for k, v in state.filters.items())
            parts.append(f"Filters: {filters_str}")
        if state.time_range:
            parts.append(f"Time range: {state.time_range}")
        if state.last_sql:
            parts.append(f"Previous SQL: {state.last_sql}")

        if not parts:
            return ""

        return "Conversation context:\n" + "\n".join(f"- {p}" for p in parts)
