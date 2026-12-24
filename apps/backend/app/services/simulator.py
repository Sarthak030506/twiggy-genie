"""Works out an Order's Order Status from the clock. Nothing is stored and no job runs."""

from datetime import datetime

# When each Order Status starts, as a percentage of the ETA. The latest one comes first.
STARTS_AT = (
    ("DELIVERED", 100),
    ("OUT_FOR_DELIVERY", 60),
    ("PREPARING", 30),
    ("ACCEPTED", 10),
)


def order_status(
    placed_at: datetime, eta_minutes: int, cancelled_at: datetime | None, now: datetime, speed: int
) -> str:
    """`speed` is how many times faster than real time the Order moves."""
    if cancelled_at is not None:
        return "CANCELLED"
    elapsed = (now - placed_at).total_seconds() * speed
    eta = eta_minutes * 60
    for status, percent in STARTS_AT:
        if elapsed * 100 >= eta * percent:  # whole percentages, so no fraction is rounded
            return status
    return "PLACED"
