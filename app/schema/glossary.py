"""
Business glossary for mapping natural language terms to schema elements.
Maps common business terms to actual table and column names.
"""
from __future__ import annotations


DEFAULT_GLOSSARY: dict[str, list[str]] = {
    # Example mappings. Customize these for your database.
    "revenue": ["TotalSales", "SalesAmount", "Revenue", "Amount"],
    "profit": ["Profit", "NetProfit", "GrossProfit", "Margin"],
    "customer": ["Customer", "Client", "Buyer", "Account"],
    "order": ["Order", "SalesOrder", "PurchaseOrder"],
    "product": ["Product", "Item", "SKU", "Goods"],
    "employee": ["Employee", "Staff", "Worker", "Associate"],
    "date": ["OrderDate", "CreatedDate", "TransactionDate", "Date"],
    "quantity": ["Quantity", "Qty", "Units", "Count"],
    "price": ["Price", "UnitPrice", "ListPrice", "Cost"],
    "region": ["Region", "Territory", "Area", "Zone"],
    "category": ["Category", "ProductCategory", "Type", "Group"],
}


class BusinessGlossary:
    def __init__(self, glossary: dict[str, list[str]] | None = None):
        self.glossary = glossary or DEFAULT_GLOSSARY
        self._reverse_map = self._build_reverse_map()

    def _build_reverse_map(self) -> dict[str, str]:
        """Map each synonym back to the business term."""
        reverse = {}
        for term, synonyms in self.glossary.items():
            for syn in synonyms:
                reverse[syn.lower()] = term
        return reverse

    def lookup(self, term: str) -> list[str]:
        """Find schema-level synonyms for a business term."""
        key = term.lower()
        if key in self.glossary:
            return self.glossary[key]
        if key in self._reverse_map:
            return self.glossary[self._reverse_map[key]]
        return []

    def expand_terms(self, terms: list[str]) -> list[str]:
        """Expand a list of terms with all known synonyms."""
        expanded = set(terms)
        for term in terms:
            expanded.update(s.lower() for s in self.lookup(term))
        return list(expanded)
