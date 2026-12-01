from __future__ import annotations

from app.rejection_codes import rejection_code


class InvalidMutation(Exception):
    pass


class AuthorizationRejected(Exception):
    pass


class LifecycleRejected(Exception):
    pass


class DeliveryExecutionRejected(Exception):
    pass


class DeliveryInstallationRejected(Exception):
    pass


class DeliveryProductionRejected(Exception):
    pass


class UnknownThing(Exception):
    pass


def test_explicit_attribute_wins():
    e = UnknownThing()
    e.rejection_code = "stale_revision"
    assert rejection_code(e) == "stale_revision"


def test_explicit_empty_string_falls_back():
    e = InvalidMutation()
    e.rejection_code = ""
    assert rejection_code(e) == "invalid_mutation"


def test_default_by_class():
    assert rejection_code(InvalidMutation()) == "invalid_mutation"
    assert rejection_code(AuthorizationRejected()) == "authorization_rejected"
    assert rejection_code(LifecycleRejected()) == "lifecycle_rejected"
    assert rejection_code(DeliveryExecutionRejected()) == "delivery_rejected"
    assert rejection_code(DeliveryInstallationRejected()) == "delivery_rejected"
    assert rejection_code(DeliveryProductionRejected()) == "delivery_rejected"


def test_unmapped_falls_back_to_internal_error():
    assert rejection_code(UnknownThing()) == "internal_error"
