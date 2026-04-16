from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    # Azure OpenAI
    azure_openai_endpoint: str
    azure_openai_api_key: str
    azure_openai_deployment: str = "gpt-4o"
    azure_openai_api_version: str = "2024-08-01-preview"

    # SQL Server
    sql_server_host: str
    sql_server_database: str
    sql_server_username: str
    sql_server_password: str
    sql_server_driver: str = "{ODBC Driver 18 for SQL Server}"

    # Application
    allowed_schemas: str = "dbo"
    allowed_tables: str = ""
    max_result_rows: int = 100
    query_timeout_seconds: int = 30
    max_retries: int = 2
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def allowed_schema_list(self) -> list[str]:
        return [s.strip() for s in self.allowed_schemas.split(",") if s.strip()]

    @property
    def allowed_table_list(self) -> list[str]:
        if not self.allowed_tables:
            return []
        return [t.strip() for t in self.allowed_tables.split(",") if t.strip()]

    @property
    def connection_string(self) -> str:
        return (
            f"DRIVER={self.sql_server_driver};"
            f"SERVER={self.sql_server_host};"
            f"DATABASE={self.sql_server_database};"
            f"UID={self.sql_server_username};"
            f"PWD={self.sql_server_password};"
            f"Encrypt=yes;TrustServerCertificate=no;"
        )


def get_settings() -> Settings:
    return Settings()
