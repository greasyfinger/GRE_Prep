"""Enrichment domain: sourced etymology and lexical relations.

Enrichment is factual and attributed (``docs/SOURCES.md``). Like the catalog,
it is split into independently testable stages: acquisition (adapters read a
pinned local snapshot and validate it), normalization (pure, deterministic
records with full provenance), and population (persist into curated tables).

The LLM never owns any of this data; it may only phrase a teaching hook over
already-sourced facts.
"""

from __future__ import annotations
