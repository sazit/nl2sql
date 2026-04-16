from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class Intent(str, Enum):
    GENERAL_CHAT = "general_chat"
    METADATA = "metadata"
    DATA_QUERY = "data_query"
    CLARIFICATION = "clarification"


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=2000)
    session_id: Optional[str] = None


class ConversationState(BaseModel):
    """Structured state tracking instead of raw message history."""
    entities: list[str] = Field(default_factory=list)
    filters: dict[str, str] = Field(default_factory=dict)
    time_range: Optional[str] = None
    metric: Optional[str] = None
    topic: Optional[str] = None
    last_sql: Optional[str] = None
    turn_count: int = 0


class SchemaColumn(BaseModel):
    name: str
    data_type: str
    is_nullable: bool = True
    description: Optional[str] = None


class SchemaTable(BaseModel):
    schema_name: str
    table_name: str
    columns: list[SchemaColumn] = Field(default_factory=list)
    primary_keys: list[str] = Field(default_factory=list)
    foreign_keys: list[dict] = Field(default_factory=list)
    description: Optional[str] = None

    @property
    def full_name(self) -> str:
        return f"{self.schema_name}.{self.table_name}"


class LLMOutput(BaseModel):
    """Structured output from the LLM."""
    intent: str = ""
    relevant_tables: list[str] = Field(default_factory=list)
    relevant_columns: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    sql: str = ""
    explanation: str = ""


class SQLResult(BaseModel):
    success: bool
    columns: list[str] = Field(default_factory=list)
    rows: list[list] = Field(default_factory=list)
    row_count: int = 0
    error: Optional[str] = None


class ChatResponse(BaseModel):
    message: str
    intent: Intent = Intent.GENERAL_CHAT
    sql: Optional[str] = None
    result: Optional[SQLResult] = None
    clarification_options: list[str] = Field(default_factory=list)
