"""
Load database schema metadata from SQL Server.
Reads tables, columns, types, primary keys, and foreign keys
from INFORMATION_SCHEMA and sys views.
"""
import pyodbc
from app.models import SchemaTable, SchemaColumn
from app.config import Settings


def load_schema(settings: Settings) -> list[SchemaTable]:
    """Connect to SQL Server and load all table metadata."""
    conn = pyodbc.connect(settings.connection_string, timeout=settings.query_timeout_seconds)
    cursor = conn.cursor()

    tables = _load_tables(cursor, settings)
    _load_columns(cursor, tables)
    _load_primary_keys(cursor, tables)
    _load_foreign_keys(cursor, tables)

    cursor.close()
    conn.close()
    return list(tables.values())


def _load_tables(cursor, settings: Settings) -> dict[str, SchemaTable]:
    """Load table names filtered by allowed schemas."""
    allowed = settings.allowed_schema_list
    placeholders = ",".join(["?" for _ in allowed])

    query = f"""
        SELECT TABLE_SCHEMA, TABLE_NAME
        FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_TYPE = 'BASE TABLE'
          AND TABLE_SCHEMA IN ({placeholders})
        ORDER BY TABLE_SCHEMA, TABLE_NAME
    """
    cursor.execute(query, allowed)

    tables = {}
    allowed_tables = settings.allowed_table_list

    for row in cursor.fetchall():
        schema_name, table_name = row
        if allowed_tables and table_name not in allowed_tables:
            continue
        key = f"{schema_name}.{table_name}"
        tables[key] = SchemaTable(schema_name=schema_name, table_name=table_name)

    return tables


def _load_columns(cursor, tables: dict[str, SchemaTable]):
    """Load column details for each table."""
    if not tables:
        return

    schema_names = list({t.schema_name for t in tables.values()})
    placeholders = ",".join(["?" for _ in schema_names])

    query = f"""
        SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, DATA_TYPE, IS_NULLABLE
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA IN ({placeholders})
        ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION
    """
    cursor.execute(query, schema_names)

    for row in cursor.fetchall():
        key = f"{row.TABLE_SCHEMA}.{row.TABLE_NAME}"
        if key in tables:
            tables[key].columns.append(
                SchemaColumn(
                    name=row.COLUMN_NAME,
                    data_type=row.DATA_TYPE,
                    is_nullable=row.IS_NULLABLE == "YES",
                )
            )


def _load_primary_keys(cursor, tables: dict[str, SchemaTable]):
    """Load primary key columns for each table."""
    if not tables:
        return

    schema_names = list({t.schema_name for t in tables.values()})
    placeholders = ",".join(["?" for _ in schema_names])

    query = f"""
        SELECT
            kcu.TABLE_SCHEMA,
            kcu.TABLE_NAME,
            kcu.COLUMN_NAME
        FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
        JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
            ON tc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME
            AND tc.TABLE_SCHEMA = kcu.TABLE_SCHEMA
        WHERE tc.CONSTRAINT_TYPE = 'PRIMARY KEY'
          AND tc.TABLE_SCHEMA IN ({placeholders})
    """
    cursor.execute(query, schema_names)

    for row in cursor.fetchall():
        key = f"{row.TABLE_SCHEMA}.{row.TABLE_NAME}"
        if key in tables:
            tables[key].primary_keys.append(row.COLUMN_NAME)


def _load_foreign_keys(cursor, tables: dict[str, SchemaTable]):
    """Load foreign key relationships."""
    if not tables:
        return

    schema_names = list({t.schema_name for t in tables.values()})
    placeholders = ",".join(["?" for _ in schema_names])

    query = f"""
        SELECT
            fk.TABLE_SCHEMA AS from_schema,
            fk.TABLE_NAME AS from_table,
            cu.COLUMN_NAME AS from_column,
            pk.TABLE_SCHEMA AS to_schema,
            pk.TABLE_NAME AS to_table,
            pt.COLUMN_NAME AS to_column
        FROM INFORMATION_SCHEMA.REFERENTIAL_CONSTRAINTS rc
        JOIN INFORMATION_SCHEMA.TABLE_CONSTRAINTS fk
            ON rc.CONSTRAINT_NAME = fk.CONSTRAINT_NAME
            AND rc.CONSTRAINT_SCHEMA = fk.CONSTRAINT_SCHEMA
        JOIN INFORMATION_SCHEMA.TABLE_CONSTRAINTS pk
            ON rc.UNIQUE_CONSTRAINT_NAME = pk.CONSTRAINT_NAME
            AND rc.UNIQUE_CONSTRAINT_SCHEMA = pk.CONSTRAINT_SCHEMA
        JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE cu
            ON rc.CONSTRAINT_NAME = cu.CONSTRAINT_NAME
            AND rc.CONSTRAINT_SCHEMA = cu.CONSTRAINT_SCHEMA
        JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE pt
            ON rc.UNIQUE_CONSTRAINT_NAME = pt.CONSTRAINT_NAME
            AND rc.UNIQUE_CONSTRAINT_SCHEMA = pt.CONSTRAINT_SCHEMA
        WHERE fk.TABLE_SCHEMA IN ({placeholders})
    """
    cursor.execute(query, schema_names)

    for row in cursor.fetchall():
        key = f"{row.from_schema}.{row.from_table}"
        if key in tables:
            tables[key].foreign_keys.append({
                "from_column": row.from_column,
                "to_table": f"{row.to_schema}.{row.to_table}",
                "to_column": row.to_column,
            })


def format_schema_for_prompt(tables: list[SchemaTable]) -> str:
    """Format schema tables into a string for LLM prompts."""
    lines = []
    for table in tables:
        cols = ", ".join(
            f"{c.name} ({c.data_type})" for c in table.columns
        )
        lines.append(f"Table: {table.full_name} [{cols}]")

        if table.primary_keys:
            lines.append(f"  Primary Key: {', '.join(table.primary_keys)}")

        for fk in table.foreign_keys:
            lines.append(
                f"  FK: {fk['from_column']} -> {fk['to_table']}.{fk['to_column']}"
            )

    return "\n".join(lines)
