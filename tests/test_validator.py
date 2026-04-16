"""Tests for the SQL validator."""
import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipeline.validator import validate_sql, SQLValidationError
from app.models import SchemaTable, SchemaColumn


def make_table(schema: str, name: str, columns: list[str]) -> SchemaTable:
    return SchemaTable(
        schema_name=schema,
        table_name=name,
        columns=[SchemaColumn(name=c, data_type="varchar") for c in columns],
    )


TABLES = [
    make_table("dbo", "Customers", ["CustomerID", "Name", "City"]),
    make_table("dbo", "Orders", ["OrderID", "CustomerID", "TotalAmount", "OrderDate"]),
]


class TestValidateSQL:
    def test_valid_select(self):
        sql = "SELECT CustomerID, Name FROM dbo.Customers"
        result = validate_sql(sql, TABLES)
        assert "SELECT" in result.upper()

    def test_blocks_insert(self):
        with pytest.raises(SQLValidationError):
            validate_sql("INSERT INTO dbo.Customers VALUES (1, 'test', 'NYC')", TABLES)

    def test_blocks_delete(self):
        with pytest.raises(SQLValidationError):
            validate_sql("DELETE FROM dbo.Customers WHERE CustomerID = 1", TABLES)

    def test_blocks_drop(self):
        with pytest.raises(SQLValidationError):
            validate_sql("DROP TABLE dbo.Customers", TABLES)

    def test_blocks_exec(self):
        with pytest.raises(SQLValidationError):
            validate_sql("EXEC sp_who2", TABLES)

    def test_blocks_multiple_statements(self):
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT 1; DROP TABLE dbo.Customers", TABLES)

    def test_empty_sql(self):
        with pytest.raises(SQLValidationError):
            validate_sql("", TABLES)

    def test_enforces_row_limit(self):
        sql = "SELECT CustomerID FROM dbo.Customers"
        result = validate_sql(sql, TABLES, max_rows=50)
        assert result is not None

    def test_blocks_unknown_table(self):
        with pytest.raises(SQLValidationError, match="not in the allowed"):
            validate_sql("SELECT * FROM dbo.SecretTable", TABLES)

    def test_allows_join(self):
        sql = """
            SELECT c.Name, o.TotalAmount
            FROM dbo.Customers c
            JOIN dbo.Orders o ON c.CustomerID = o.CustomerID
        """
        result = validate_sql(sql, TABLES)
        assert "JOIN" in result.upper()

    def test_blocks_openrowset(self):
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT * FROM OPENROWSET('SQLNCLI', 'server')", TABLES)

    def test_blocks_declare(self):
        with pytest.raises(SQLValidationError):
            validate_sql("DECLARE @x INT; SELECT @x = 1", TABLES)
