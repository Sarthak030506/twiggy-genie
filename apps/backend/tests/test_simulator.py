from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.settings import Settings
from app.services.simulator import order_status, status_times

PLACED_AT = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def status_after(seconds: float, speed: int = 5, cancelled_at: datetime | None = None) -> str:
    """The Order Status of an Order with a 35-minute ETA, this long after it was placed."""
    now = PLACED_AT + timedelta(seconds=seconds)
    return order_status(PLACED_AT, 35, cancelled_at, now, speed)


@pytest.mark.parametrize(
    ("seconds", "before", "status"),
    [
        (42, "PLACED", "ACCEPTED"),
        (126, "ACCEPTED", "PREPARING"),
        (252, "PREPARING", "OUT_FOR_DELIVERY"),
        (420, "OUT_FOR_DELIVERY", "DELIVERED"),
    ],
)
def test_each_status_starts_at_its_exact_moment(seconds: int, before: str, status: str) -> None:
    assert status_after(seconds - 1) == before
    assert status_after(seconds) == status


def test_a_new_order_is_placed() -> None:
    assert status_after(0) == "PLACED"


def test_speed_1_is_real_time() -> None:
    assert status_after(10 * 60 + 29, speed=1) == "ACCEPTED"
    assert status_after(10 * 60 + 30, speed=1) == "PREPARING"


def test_an_order_stays_delivered() -> None:
    assert status_after(30 * 24 * 3600) == "DELIVERED"


@pytest.mark.parametrize("seconds", [20, 30 * 24 * 3600])
def test_a_cancelled_order_stays_cancelled(seconds: int) -> None:
    cancelled_at = PLACED_AT + timedelta(seconds=10)
    assert status_after(seconds, cancelled_at=cancelled_at) == "CANCELLED"


def times_after(
    seconds: float, speed: int = 5, cancelled_after: float | None = None
) -> list[tuple[str, float]]:
    """What status_times gives for the same Order, with each time in seconds after it was placed."""
    cancelled_at = None
    if cancelled_after is not None:
        cancelled_at = PLACED_AT + timedelta(seconds=cancelled_after)
    now = PLACED_AT + timedelta(seconds=seconds)
    times = status_times(PLACED_AT, 35, cancelled_at, now, speed)
    return [(status, (at - PLACED_AT).total_seconds()) for status, at in times]


def test_a_new_order_has_no_past() -> None:
    assert times_after(41) == []


def test_only_the_statuses_that_have_started_have_a_time() -> None:
    assert times_after(42) == [("ACCEPTED", 42)]
    assert times_after(251) == [("ACCEPTED", 42), ("PREPARING", 126)]


@pytest.mark.parametrize("speed", [5, 10])
def test_a_delivered_order_has_all_four_times(speed: int) -> None:
    times = times_after(30 * 24 * 3600, speed)

    whole = 35 * 60 / speed
    assert times == [
        ("ACCEPTED", whole * 0.1),
        ("PREPARING", whole * 0.3),
        ("OUT_FOR_DELIVERY", whole * 0.6),
        ("DELIVERED", whole),
    ]
    # The two functions agree.
    assert [status_after(at, speed) for _, at in times] == [status for status, _ in times]


def test_a_cancelled_order_keeps_only_its_past_from_before_the_cancel() -> None:
    month = 30 * 24 * 3600
    assert times_after(month, cancelled_after=10) == [("CANCELLED", 10)]
    assert times_after(month, cancelled_after=60) == [("ACCEPTED", 42), ("CANCELLED", 60)]


def test_a_speed_of_0_is_refused() -> None:
    # _env_file=None stops Settings from reading the real .env.
    with pytest.raises(ValidationError, match="simulator_speed"):
        Settings(_env_file=None, simulator_speed=0)
