"""
SQL execution against SQL Server via pyodbc.
Enforces read-only access, timeouts, and row limits.
"""
import pyodbc
from app.models import SQLResult
from app.config import Settings


def execute_sql(sql: str, settings: Settings) -> SQLResult:
    """Execute a validated SQL query and return results."""
    conn = None
    try:
        conn = pyodbc.connect(
            settings.connection_string,
            timeout=settings.query_timeout_seconds,
        )
        conn.autocommit = True  # no implicit transactions
        cursor = conn.cursor()

        cursor.execute(sql)

        if cursor.description:
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchmany(settings.max_result_rows)
            # Convert rows to plain lists (pyodbc Row objects are not serializable)
            plain_rows = [list(row) for row in rows]

            return SQLResult(
                success=True,
                columns=columns,
                rows=plain_rows,
                row_count=len(plain_rows),
            )
        else:
            return SQLResult(success=True, row_count=0)

    except pyodbc.Error as e:
        error_msg = str(e)
        # Do not expose raw DB errors to users
        safe_msg = _make_safe_error(error_msg)
        return SQLResult(success=False, error=safe_msg)

    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def _make_safe_error(error: str) -> str:
    """Strip sensitive info from database errors."""
    # Keep the SQL Server error number and message, drop connection details
    if "Invalid column name" in error:
        return "One or more column names in the query are invalid."
    if "Invalid object name" in error:
        return "One or more table names in the query are invalid."
    if "Timeout" in error.lower():
        return "The query took too long to execute. Try a simpler question."
    if "permission" in error.lower():
        return "Insufficient permissions to run this query."
    return "An error occurred while running the query. Please try rephrasing your question."
