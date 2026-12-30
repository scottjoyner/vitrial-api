"""Offline contract for the two pure authority-shaping helpers behind admin bootstrap.

`bootstrap_identity` compares `_membership_authority(stored_membership)` with
`_requested_authority(request)` and bumps `organization.authorization_revision` (which
invalidates outstanding bearer sessions) only when they differ. Both helpers are pure,
but their only prior coverage lived in a POSTGRES_INTEGRATION-gated test, so the
order/dedup normalization that prevents a no-op re-bootstrap from revoking every
session was not pinned hermetically. No database or network is needed here.
"""

from __future__ import annotations

import pytest

from app.admin import AdminBootstrapRequest, _membership_authority, _requested_authority
from app.models import Membership


def _request(**overrides) -> AdminBootstrapRequest:
    payload = dict(
        organizationID="org-r74",
        organizationName="R74 Authority Shape Org",
        userID="user-r74",
        displayName="R74 Operator",
        membershipID="membership-r74",
        active=True,
        allCustomers=False,
        allProjects=False,
        # Deliberately unsorted and duplicated: a client may send lists in any order.
        customerIDs=["c2", "c1", "c1"],
        projectIDs=["p2", "p1"],
        roles=[
            {"id": "operator", "displayName": "Operator"},
            {"id": "viewer", "displayName": "Viewer"},
        ],
        capabilities=["sync", "item.edit", "sync"],
        sessionTTLSeconds=3600,
    )
    payload.update(overrides)
    return AdminBootstrapRequest(**payload)


def _stored_membership(request: AdminBootstrapRequest) -> Membership:
    """Mirror exactly how `bootstrap_identity` writes a membership before comparing."""
    return Membership(
        active=request.active,
        all_customers=request.allCustomers,
        all_projects=request.allProjects,
        customer_ids=sorted(set(request.customerIDs)),
        project_ids=sorted(set(request.projectIDs)),
        roles=[role.model_dump() for role in request.roles],
        capabilities=sorted(set(request.capabilities)),
    )


def test_noop_rebootstrap_matches_stored_authority_without_revocation():
    """A request normalized the way bootstrap writes it must compare equal.

    Otherwise a client that merely re-sends the same authority in a different order
    would bump `authorization_revision` and revoke every live session.
    """
    request = _request()
    assert _membership_authority(_stored_membership(request)) == _requested_authority(request)


def test_request_authority_is_order_and_duplicate_insensitive():
    reordered = _request(
        customerIDs=["c1", "c2", "c2"],
        projectIDs=["p1", "p2"],
        roles=[
            {"id": "viewer", "displayName": "Viewer"},
            {"id": "operator", "displayName": "Operator"},
        ],
        capabilities=["item.edit", "sync"],
    )
    assert _requested_authority(reordered) == _requested_authority(_request())


@pytest.mark.parametrize(
    "overrides",
    [
        {"active": False},
        {"allCustomers": True},
        {"allProjects": True},
        {"customerIDs": ["c2", "c1", "c1", "c3"]},
        {"projectIDs": ["p2", "p1", "p3"]},
        {"capabilities": ["sync", "item.edit", "item.create"]},
        {"roles": [{"id": "operator", "displayName": "Operator"}]},
    ],
)
def test_real_authority_changes_are_visible_to_the_gate(overrides):
    """A genuine authority change must still be detected so sessions are revoked."""
    changed = _request(**overrides)
    baseline = _stored_membership(_request())
    assert _membership_authority(baseline) != _requested_authority(changed)
