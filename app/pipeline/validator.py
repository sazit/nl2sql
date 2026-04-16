"""
SQL validation using sqlglot for T-SQL AST parsing.
Ensures generated SQL is safe to execute (SELECT-only, valid references, row limits).
"""
import sqlglot
from sqlglot import exp
from app.models import SchemaTable


# Dangerous statement types that must be blocked
BLOCKED_STATEMENT_TYPES = {
    exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create,
    exp.AlterTable, exp.Command,
}

# Dangerous T-SQL keywords to check for (beyond what sqlglot catches)
BLOCKED_KEYWORDS = {
    "exec", "execute", "xp_", "sp_", "openrowset", "opendatasource",
    "openquery", "bulk", "reconfigure", "shutdown", "dbcc",
    "declare", "set ", "waitfor",
}


class SQLValidationError(Exception):
    pass


def validate_sql(
    sql: str,
    allowed_tables: list[SchemaTable],
    max_rows: int = 100,
) -> str:
    """
    Validate and sanitize a T-SQL query.
    Returns the validated (and possibly modified) SQL.
    Raises SQLValidationError if the query is unsafe.
    """
    if not sql or not sql.strip():
        raise SQLValidationError("Empty SQL query")

    sql = sql.strip().rstrip(";")

    # Check for blocked keywords (case-insensitive)
    lower_sql = sql.lower()
    for keyword in BLOCKED_KEYWORDS:
        if keyword in lower_sql:
            raise SQLValidationError(f"Blocked keyword detected: {keyword}")

    # Parse with sqlglot using T-SQL dialect
    try:
        parsed = sqlglot.parse(sql, dialect="tsql")
    except sqlglot.errors.ParseError as e:
        raise SQLValidationError(f"SQL syntax error: {e}")

    if not parsed:
        raise SQLValidationError("Failed to parse SQL")

    # Must be exactly one statement
    if len(parsed) != 1:
        raise SQLValidationError("Only single SELECT statements are allowed")

    statement = parsed[0]

    # Must be a SELECT (or a CTE leading to a SELECT)
    if not _is_safe_select(statement):
        raise SQLValidationError("Only SELECT statements and CTEs are allowed")

    # Validate table references against the allowlist
    if allowed_tables:
        _validate_table_references(statement, allowed_tables)

    # Enforce TOP N if not already present
    sql = _enforce_row_limit(sql, statement, max_rows)

    return sql


def _is_safe_select(statement) -> bool:
    """Check that the statement is a SELECT or CTE-wrapped SELECT."""
    if isinstance(statement, exp.Select):
        return True

    # Allow WITH ... SELECT (CTEs)
    if isinstance(statement, exp.With):
        # The final expression should be a SELECT
        final = statement.find(exp.Select)
        return final is not None

    # Block everything else
    for blocked_type in BLOCKED_STATEMENT_TYPES:
        if isinstance(statement, blocked_type):
            return False

    return False


def _validate_table_references(statement, allowed_tables: list[SchemaTable]):
    """Ensure all referenced tables exist in the allowed schema."""
    allowed_names = set()
    for table in allowed_tables:
        allowed_names.add(table.full_name.lower())
        allowed_names.add(table.table_name.lower())
        allowed_names.add(f"[{table.schema_name}].[{table.table_name}]".lower())

    for table_ref in statement.find_all(exp.Table):
        ref_name = table_ref.name.lower() if table_ref.name else ""
        schema_name = table_ref.db.lower() if table_ref.db else ""

        full_ref = f"{schema_name}.{ref_name}" if schema_name else ref_name

        if ref_name and full_ref not in allowed_names and ref_name not in allowed_names:
            raise SQLValidationError(
                f"Table '{full_ref or ref_name}' is not in the allowed table list"
            )


def _enforce_row_limit(sql: str, statement, max_rows: int) -> str:
    """Add TOP N to the outermost SELECT if not already present."""
    # Check if TOP is already specified
    if statement.find(exp.Limit) or "top " in sql.lower().split("select")[0:2][-1]:
        return sql

    # Use sqlglot to add the limit
    try:
        modified = statement.limit(max_rows, dialect="tsql")
        return modified.sql(dialect="tsql")
    except Exception:
        # Fallback: simple string insertion after the first SELECT
        idx = sql.upper().find("SELECT")
        if idx >= 0:
            return sql[:idx + 6] + f" TOP {max_rows}" + sql[idx + 6:]
        return sql
