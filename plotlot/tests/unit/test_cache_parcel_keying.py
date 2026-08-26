"""The report cache must key on the parcel, not on how the address was typed.

Companion to ``test_parcel_identity.py``, which pins the pure key derivation.
This file pins the WIRING: that the derived key actually reaches the SQL, that a
second spelling UPDATES the parcel's one row instead of inserting a divergent
twin beside it, and that a parcel without a number still works exactly as before.

**Scope of these tests.** They inspect the compiled statement rather than round-
tripping through a database: the async driver in this environment is
``asyncpg``, and no in-memory async engine is installed, so a true end-to-end
test would need either a live Postgres (as ``tests/jobs`` does, skipped by
default) or a new dev dependency. The compiled WHERE clause is the thing the
change actually alters, so it is what is asserted here.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from plotlot.api.cache import cache_report, get_cached_report

PARCEL = "ca:sandiego:1461216100"

#: Two spellings of one parcel. Before this change they were two cache rows.
SPELLING_A = "1233 Hueneme Street, San Diego, CA 92101"
SPELLING_B = "1233 hueneme st, san diego, ca 92101"


def _select_result(row=None):
    result = MagicMock()
    scalars = MagicMock()
    scalars.first.return_value = row
    result.scalars.return_value = scalars
    return result


def _report(folio: str = "146-121-61-00") -> dict:
    """A report that passes the quality gate, so it reaches the write path."""
    return {
        "state": "CA",
        "county": "San Diego",
        "zoning_district": "RS-1-7",
        "confidence": "high",
        "numeric_params": {"max_far": 0.5},
        "property_record": {"folio": folio},
    }


@pytest.fixture
def db(monkeypatch):
    session = AsyncMock()
    session.close = AsyncMock()
    session.commit = AsyncMock()
    session.add = MagicMock()
    monkeypatch.setattr("plotlot.api.cache.get_session", AsyncMock(return_value=session))
    return session


@pytest.fixture
def alias(monkeypatch):
    """Controllable alias table: `alias.resolve` decides what a spelling maps to."""
    resolve = AsyncMock(return_value=None)
    record = AsyncMock(return_value=None)
    monkeypatch.setattr("plotlot.api.cache.resolve_alias", resolve)
    monkeypatch.setattr("plotlot.api.cache.record_alias", record)
    return MagicMock(resolve=resolve, record=record)


def _compiled(session) -> str:
    stmt = session.execute.call_args[0][0]
    return str(stmt.compile(compile_kwargs={"literal_binds": True}))


def _where(session) -> str:
    """Just the predicate.

    `address_normalized` appears in every SELECT's column list, so asserting its
    absence against the whole statement can never pass. The question these tests
    ask is what the row was MATCHED on, which is the WHERE clause alone.
    """
    compiled = _compiled(session)
    _, _, predicate = compiled.partition("WHERE")
    assert predicate, f"statement has no WHERE clause: {compiled}"
    return predicate


# --------------------------------------------------------------------------
# Read path
# --------------------------------------------------------------------------


class TestReadPath:
    @pytest.mark.asyncio
    async def test_a_known_spelling_reads_by_parcel(self, db, alias):
        """The whole point: any spelling already resolved reads the one report."""
        alias.resolve.return_value = PARCEL
        db.execute = AsyncMock(return_value=_select_result(None))

        await get_cached_report(SPELLING_B)

        where = _where(db)
        assert PARCEL in where
        assert "address_normalized" not in where

    @pytest.mark.asyncio
    async def test_an_unknown_spelling_falls_back_to_the_address(self, db, alias):
        """First sighting of a spelling is a miss, not a failure — and a parcel
        that never resolves a number must keep working exactly as before."""
        alias.resolve.return_value = None
        db.execute = AsyncMock(return_value=_select_result(None))

        await get_cached_report(SPELLING_A)

        where = _where(db)
        assert "address_normalized" in where
        assert "1233 hueneme st san diego ca 92101" in where
        assert PARCEL not in where

    @pytest.mark.asyncio
    async def test_analysis_type_still_scopes_the_read(self, db, alias):
        """Regression guard: residential and datacenter share a parcel but must
        not share a row. Keying on the parcel must not undo that separation."""
        alias.resolve.return_value = PARCEL
        db.execute = AsyncMock(return_value=_select_result(None))

        await get_cached_report(SPELLING_B, analysis_type="datacenter")

        assert "datacenter" in _where(db)

    @pytest.mark.asyncio
    async def test_expiry_still_scopes_the_read(self, db, alias):
        alias.resolve.return_value = PARCEL
        db.execute = AsyncMock(return_value=_select_result(None))

        await get_cached_report(SPELLING_B)

        assert "expires_at" in _where(db)


# --------------------------------------------------------------------------
# Write path
# --------------------------------------------------------------------------


class TestWritePath:
    @pytest.mark.asyncio
    async def test_a_new_row_carries_the_parcel_key(self, db, alias):
        db.execute = AsyncMock(return_value=_select_result(None))

        await cache_report(SPELLING_A, _report())

        assert db.add.called
        assert db.add.call_args[0][0].parcel_key == PARCEL

    @pytest.mark.asyncio
    async def test_the_spelling_is_recorded_as_an_alias(self, db, alias):
        """Without this the next spelling of the same parcel never finds it."""
        db.execute = AsyncMock(return_value=_select_result(None))

        await cache_report(SPELLING_A, _report())

        alias.record.assert_awaited_once_with(SPELLING_A, PARCEL)

    @pytest.mark.asyncio
    async def test_a_second_spelling_updates_rather_than_forking(self, db, alias):
        """THE regression. Two spellings previously produced two rows, two TTLs,
        and — comps and extraction not being perfectly deterministic — two
        answers for one piece of ground, with nothing saying which was current."""
        existing = MagicMock()
        existing.parcel_key = PARCEL
        db.execute = AsyncMock(return_value=_select_result(existing))

        await cache_report(SPELLING_B, _report())

        db.add.assert_not_called()
        assert existing.parcel_key == PARCEL
        where = _where(db)
        assert PARCEL in where, "the row was matched on the parcel, not the address"
        assert "address_normalized" not in where

    @pytest.mark.asyncio
    async def test_a_report_without_a_parcel_number_keeps_the_old_behaviour(self, db, alias):
        """Not every provider returns one. Degrading to the address key is
        correct; failing, or writing a partial key, is not."""
        db.execute = AsyncMock(return_value=_select_result(None))

        await cache_report(SPELLING_A, _report(folio=""))

        assert db.add.call_args[0][0].parcel_key is None
        assert "address_normalized" in _where(db)
        alias.record.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_an_existing_row_is_not_stripped_of_its_key(self, db, alias):
        """A later run that fails to resolve a parcel number must not erase the
        identity an earlier successful run established."""
        existing = MagicMock()
        existing.parcel_key = PARCEL
        db.execute = AsyncMock(return_value=_select_result(existing))

        await cache_report(SPELLING_A, _report(folio=""))

        assert existing.parcel_key == PARCEL

    @pytest.mark.asyncio
    async def test_the_quality_gate_still_runs_first(self, db, alias):
        """A low-confidence report must not be cached, aliased, or identified."""
        db.execute = AsyncMock(return_value=_select_result(None))
        bad = _report()
        bad["confidence"] = "low"

        await cache_report(SPELLING_A, bad)

        db.add.assert_not_called()
        alias.record.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_the_alias_is_recorded_only_after_the_report_commits(self, db, alias):
        """An alias pointing at a parcel with no cached report sends the next
        caller to a miss — costing the very pipeline run it exists to save."""
        db.execute = AsyncMock(return_value=_select_result(None))
        order: list[str] = []
        db.commit = AsyncMock(side_effect=lambda: order.append("commit"))
        alias.record.side_effect = lambda *a, **k: order.append("alias")

        await cache_report(SPELLING_A, _report())

        assert order == ["commit", "alias"]
