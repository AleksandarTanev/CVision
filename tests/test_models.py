from datetime import UTC
from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.models import Analysis


def save(db, row):
    db.session.add(row)
    db.session.commit()
    db.session.expire_all()  # force the next read to come from the database
    return db.session.get(Analysis, row.id)


def test_result_survives_a_round_trip(database, make_result):
    result = make_result()
    loaded = save(database, Analysis.from_result(result))

    restored = loaded.to_result()
    assert restored.id == loaded.id
    assert restored.model_dump(exclude={"id"}) == result.model_dump(exclude={"id"})


def test_score_columns_are_copied_from_the_result(database, make_result):
    loaded = save(database, Analysis.from_result(make_result()))
    assert loaded.job_title == "Junior Python Developer"
    assert loaded.coverage == Decimal("75.0")
    assert loaded.similarity == Decimal("42.1")
    assert loaded.mode == "rules"


def test_created_at_is_utc(database, make_result):
    loaded = save(database, Analysis.from_result(make_result()))
    assert loaded.created_at.tzinfo == UTC


@pytest.mark.parametrize(
    "changes",
    [{"coverage": 100.1}, {"similarity": -1}, {"mode": "magic"}],
    ids=["coverage-over-100", "negative-similarity", "unknown-mode"],
)
def test_database_constraints_reject_bad_rows(database, changes):
    row = Analysis(result_json={}, mode="rules", **{key: value for key, value in changes.items()})
    database.session.add(row)
    with pytest.raises(IntegrityError):
        database.session.commit()
    database.session.rollback()


def test_corrupt_stored_result_is_detected(database):
    loaded = save(database, Analysis(result_json={"not": "a result"}, mode="rules"))
    with pytest.raises(ValidationError):
        loaded.to_result()
