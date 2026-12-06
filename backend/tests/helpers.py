"""Shared fixtures-as-functions for tests."""
from app.models import Depot

TEST_DEPOT_CODE = "TST"


def make_test_depot(db):
    """The depot test orders and stock live in (created on first use)."""
    depot = db.query(Depot).filter(Depot.code == TEST_DEPOT_CODE).first()
    if depot is None:
        depot = Depot(name="Test Depot", code=TEST_DEPOT_CODE)
        db.add(depot)
        db.flush()
    return depot
