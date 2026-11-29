"""Hermetic pins for the evidence-GC reference predicate.

`_is_referenced` is the last guard between a superseded evidence object and an
irrecoverable delete. Its live coverage (`test_evidence_gc_postgres.py`) needs a
PostgreSQL instance, which is not always available (and is deliberately not
started under a launch hold). These tests use a stub session -- no DB, no network,
no object store -- to pin the predicate's boolean contract and the shape of the
query the real guard relies on.
"""

from __future__ import annotations

import pytest
from sqlalchemy.dialects import postgresql

from app.evidence_gc import _is_referenced


class _StubDB:
    """Minimal AsyncSession stand-in: records statements, returns a canned scalar."""

    def __init__(self, result):
        self.result = result
        self.statements = []

    async def scalar(self, statement):
        self.statements.append(statement)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _rendered_sql(db: _StubDB) -> str:
    assert len(db.statements) == 1, "the predicate must issue exactly one scalar query"
    return str(
        db.statements[0].compile(
            dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )


@pytest.mark.asyncio
async def test_is_referenced_boolean_mapping():
    present = _StubDB("measurement-1")
    assert await _is_referenced(present, "org-1", "doc-1") is True
    _rendered_sql(present)

    absent = _StubDB(None)
    assert await _is_referenced(absent, "org-1", "doc-1") is False
    _rendered_sql(absent)


@pytest.mark.asyncio
async def test_is_referenced_query_shape():
    """The guard only protects evidence if the live-row filter is intact."""
    db = _StubDB(None)
    await _is_referenced(db, "org-1", "doc-1")
    sql = _rendered_sql(db)

    assert "sync_entities.entity_id" in sql
    assert "sync_entities.organization_id = 'org-1'" in sql
    assert "'measurement', 'customer_requirement'" in sql
    assert "sync_entities.deleted_at IS NULL" in sql
    assert '"evidenceReferences": ["doc-1"]' in sql
    assert '"evidenceReferenceIDs": ["doc-1"]' in sql
    assert "LIMIT 1" in sql


@pytest.mark.asyncio
async def test_is_referenced_malformed_document_id_cannot_inject_sql():
    """A hostile document id stays data inside the JSON literal, never SQL text."""
    evil = 'x"] OR 1=1 --\n\ttail'
    db = _StubDB(None)
    assert await _is_referenced(db, "org-1", evil) is False
    sql = _rendered_sql(db)

    # Only the two JSONB containment literals may carry the hostile text; it must
    # never appear as SQL text outside them (e.g. before the first literal).
    literals = sql.split("CAST('")[1:]
    assert len(literals) == 2
    assert "OR 1=1" not in sql.split("CAST('", 1)[0]
    assert all("OR 1=1" in literal for literal in literals)


@pytest.mark.asyncio
async def test_is_referenced_fail_closed_on_db_error():
    """A failed lookup must not be reported as 'not referenced'."""
    db = _StubDB(RuntimeError("db unavailable"))
    with pytest.raises(RuntimeError, match="db unavailable"):
        await _is_referenced(db, "org-1", "doc-1")
    _rendered_sql(db)
