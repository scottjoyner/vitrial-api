from __future__ import annotations

from sqlalchemy.exc import DBAPIError

from app.transient_retry import (
    DEADLOCK_DETECTED,
    LOCK_NOT_AVAILABLE,
    SERIALIZATION_FAILURE,
    STATEMENT_TIMEOUT,
    is_transient,
    sqlstate_of,
)


class _Orig:
    def __init__(self, sqlstate=None, pgcode=None):
        if sqlstate is not None:
            self.sqlstate = sqlstate
        if pgcode is not None:
            self.pgcode = pgcode


def _dbapi(orig=None):
    return DBAPIError("stmt", {}, orig if orig is not None else Exception("db"))


def test_sqlstate_none_for_non_dbapi():
    assert sqlstate_of(RuntimeError("x")) is None


def test_sqlstate_none_when_no_code():
    assert sqlstate_of(_dbapi(_Orig())) is None


def test_sqlstate_from_sqlstate_attr():
    assert sqlstate_of(_dbapi(_Orig(sqlstate=SERIALIZATION_FAILURE))) == SERIALIZATION_FAILURE


def test_sqlstate_falls_back_to_pgcode():
    assert sqlstate_of(_dbapi(_Orig(pgcode=DEADLOCK_DETECTED))) == DEADLOCK_DETECTED


def test_sqlstate_prefers_sqlstate_over_pgcode():
    assert sqlstate_of(_dbapi(_Orig(sqlstate=LOCK_NOT_AVAILABLE, pgcode=DEADLOCK_DETECTED))) == LOCK_NOT_AVAILABLE


def test_is_transient_false_for_non_dbapi():
    assert is_transient(RuntimeError("x")) is False


def test_is_transient_true_for_known_sqlstates():
    for code in (SERIALIZATION_FAILURE, DEADLOCK_DETECTED, LOCK_NOT_AVAILABLE):
        assert is_transient(_dbapi(_Orig(sqlstate=code))) is True


def test_is_transient_false_for_unknown_sqlstate():
    assert is_transient(_dbapi(_Orig(sqlstate="23505"))) is False


def test_statement_timeout_excluded_by_default():
    assert is_transient(_dbapi(_Orig(sqlstate=STATEMENT_TIMEOUT))) is False


def test_statement_timeout_included_when_requested():
    assert is_transient(_dbapi(_Orig(sqlstate=STATEMENT_TIMEOUT)), include_timeout=True) is True
