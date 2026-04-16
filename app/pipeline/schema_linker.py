"""
Schema linking using BM25 keyword search and fuzzy string matching.
Retrieves the most relevant tables and columns for a given user query.
"""
from __future__ import annotations

import re
from rank_bm25 import BM25Okapi
from rapidfuzz import fuzz
from app.models import SchemaTable
from app.schema.glossary import BusinessGlossary


class SchemaLinker:
    def __init__(self, tables: list[SchemaTable], glossary: BusinessGlossary | None = None):
        self.tables = tables
        self.glossary = glossary or BusinessGlossary()
        self._table_lookup = {t.full_name: t for t in tables}

        # Build BM25 index over table descriptions
        self._corpus = []
        self._corpus_keys = []
        for table in tables:
            doc = self._table_to_doc(table)
            self._corpus.append(doc.split())
            self._corpus_keys.append(table.full_name)

        self._bm25 = BM25Okapi(self._corpus) if self._corpus else None

    def _table_to_doc(self, table: SchemaTable) -> str:
        """Convert a table to a searchable document string."""
        parts = [
            table.schema_name,
            table.table_name,
            table.description or "",
        ]
        for col in table.columns:
            parts.append(col.name)
            parts.append(col.description or "")

        # Split camelCase and PascalCase into separate words
        text = " ".join(parts)
        text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
        text = re.sub(r"[_\-.]", " ", text)
        return text.lower()

    def link(self, query: str, top_k: int = 5) -> list[SchemaTable]:
        """Find the most relevant tables for a natural language query."""
        if not self.tables:
            return []

        # Expand query terms with business glossary
        query_terms = re.findall(r"\w+", query.lower())
        expanded = self.glossary.expand_terms(query_terms)

        # BM25 scoring
        bm25_scores = {}
        if self._bm25:
            tokenized_query = expanded
            scores = self._bm25.get_scores(tokenized_query)
            for i, score in enumerate(scores):
                bm25_scores[self._corpus_keys[i]] = score

        # Fuzzy matching on table and column names
        fuzzy_scores = {}
        for table in self.tables:
            best_score = 0.0
            for term in query_terms:
                # Match against table name
                score = fuzz.partial_ratio(term, table.table_name.lower()) / 100.0
                best_score = max(best_score, score)

                # Match against column names
                for col in table.columns:
                    col_score = fuzz.partial_ratio(term, col.name.lower()) / 100.0
                    best_score = max(best_score, col_score)

            fuzzy_scores[table.full_name] = best_score

        # Combine scores (weighted)
        combined = {}
        for key in set(list(bm25_scores.keys()) + list(fuzzy_scores.keys())):
            bm25 = bm25_scores.get(key, 0.0)
            fuzzy = fuzzy_scores.get(key, 0.0)
            # Normalize BM25 scores
            max_bm25 = max(bm25_scores.values()) if bm25_scores else 1.0
            norm_bm25 = bm25 / max_bm25 if max_bm25 > 0 else 0.0
            combined[key] = 0.6 * norm_bm25 + 0.4 * fuzzy

        # Sort and return top-K
        ranked = sorted(combined.items(), key=lambda x: x[1], reverse=True)
        results = []
        for key, score in ranked[:top_k]:
            if score > 0.1:  # minimum relevance threshold
                results.append(self._table_lookup[key])

        # Always include tables connected by foreign keys
        results = self._expand_with_fk_tables(results)
        return results

    def _expand_with_fk_tables(self, tables: list[SchemaTable]) -> list[SchemaTable]:
        """Add tables connected via foreign keys to the result set."""
        table_names = {t.full_name for t in tables}
        extra = []

        for table in tables:
            for fk in table.foreign_keys:
                target = fk["to_table"]
                if target not in table_names and target in self._table_lookup:
                    extra.append(self._table_lookup[target])
                    table_names.add(target)

        return tables + extra
