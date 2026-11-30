"""Offline contract tests for the pure sync request fingerprint (S-55a).

``request_fingerprint`` is the only thing distinguishing a legitimate replay from a
reused ``clientMutationID`` carrying different bytes. These tests pin that contract
with in-memory ``SyncRecord`` fixtures: no DB, no network, no live state.
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.idempotency import request_fingerprint
from app.schemas import SyncRecord

UPDATED_AT = datetime(2026, 10, 14, 12, 0, tzinfo=timezone.utc)


def record(**overrides) -> SyncRecord:
    values = {
        "id": "rec-1",
        "entityType": "item",
        "entityID": "item-1",
        "updatedAt": UPDATED_AT,
        "payload": b'{"name":"roller","qty":2}',
        "baseServerRevision": 3,
        "serverRevision": None,
        "clientMutationID": "m-1",
        "deletedAt": None,
    }
    values.update(overrides)
    return SyncRecord(**values)


def test_fingerprint_is_stable_and_a_64_hex_digest():
    first = request_fingerprint(record())
    second = request_fingerprint(record())
    assert first == second
    assert len(first) == 64
    assert all(char in "0123456789abcdef" for char in first)


def test_transport_only_fields_do_not_change_the_fingerprint():
    # A retry may mint a new wire `id`, carry a newly assigned server revision, or
    # arrive under a different mutation id; none of those are request *content*, so
    # they must not defeat replay detection.
    baseline = request_fingerprint(record())
    assert request_fingerprint(record(id="rec-999")) == baseline
    assert request_fingerprint(record(serverRevision=42)) == baseline
    assert request_fingerprint(record(clientMutationID="m-999")) == baseline


def test_every_content_field_changes_the_fingerprint():
    baseline = request_fingerprint(record())
    changed = (
        record(entityType="project"),
        record(entityID="item-2"),
        record(baseServerRevision=4),
        record(updatedAt=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)),
        record(deletedAt=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc)),
        record(payload=b'{"name":"roller","qty":3}'),
    )
    for candidate in changed:
        assert request_fingerprint(candidate) != baseline


def test_payload_bytes_are_fingerprinted_not_just_the_identity():
    # Same identity, one different payload byte: the collision guard relies on the
    # digest changing, otherwise a reused id would be mislabelled a replay.
    assert request_fingerprint(
        record(payload=b'{"qty":2}')
    ) != request_fingerprint(record(payload=b'{"qty":3}'))


def test_equivalent_payload_representations_share_a_fingerprint():
    # Pydantic coerces a str payload to bytes. The digest is over the decoded wire
    # bytes, so the caller's str/bytes representation must not matter.
    raw = b'{"name":"roller"}'
    assert request_fingerprint(record(payload=raw)) == request_fingerprint(
        record(payload=raw.decode("utf-8"))
    )
