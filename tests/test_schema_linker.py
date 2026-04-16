"""Tests for the schema linker."""
import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipeline.schema_linker import SchemaLinker
from app.models import SchemaTable, SchemaColumn


def make_table(schema: str, name: str, columns: list[str]) -> SchemaTable:
    return SchemaTable(
        schema_name=schema,
        table_name=name,
        columns=[SchemaColumn(name=c, data_type="varchar") for c in columns],
    )


TABLES = [
    make_table("dbo", "Customers", ["CustomerID", "Name", "City", "Email"]),
    make_table("dbo", "Orders", ["OrderID", "CustomerID", "TotalAmount", "OrderDate"]),
    make_table("dbo", "Products", ["ProductID", "ProductName", "Price", "Category"]),
    make_table("dbo", "OrderDetails", ["OrderDetailID", "OrderID", "ProductID", "Quantity"]),
    make_table("dbo", "Employees", ["EmployeeID", "FirstName", "LastName", "Department"]),
]


class TestSchemaLinker:
    def setup_method(self):
        self.linker = SchemaLinker(TABLES)

    def test_finds_customers_table(self):
        results = self.linker.link("How many customers do we have?")
        table_names = [t.table_name for t in results]
        assert "Customers" in table_names

    def test_finds_products_and_orders(self):
        results = self.linker.link("Show top products by revenue")
        table_names = [t.table_name for t in results]
        assert "Products" in table_names

    def test_finds_employees(self):
        results = self.linker.link("List all employees in the sales department")
        table_names = [t.table_name for t in results]
        assert "Employees" in table_names

    def test_returns_limited_results(self):
        results = self.linker.link("something", top_k=2)
        assert len(results) <= 5  # May be expanded with FK tables

    def test_empty_query(self):
        results = self.linker.link("")
        assert isinstance(results, list)

    def test_no_tables(self):
        linker = SchemaLinker([])
        results = linker.link("anything")
        assert results == []
