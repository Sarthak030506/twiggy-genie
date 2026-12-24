"""The limit on how often one IP address may ask for an Eval Token."""

import math
import time
from collections import Counter

from fastapi import HTTPException, Request

CALLS_PER_HOUR = 200
HOUR = 3600  # in seconds


class RateLimit:
    """Counts calls per IP address. All counts start again when the hour ends."""

    def __init__(self) -> None:
        self.calls: Counter[str] = Counter()
        self.hour_ends = 0.0  # already past, so the first call starts an hour

    def seconds_to_wait(self, ip: str, now: float) -> int | None:
        """None if the call is allowed. Otherwise, how long until the hour ends."""
        if now >= self.hour_ends:
            self.calls.clear()
            self.hour_ends = now + HOUR
        if self.calls[ip] >= CALLS_PER_HOUR:
            return math.ceil(self.hour_ends - now)
        self.calls[ip] += 1
        return None


# Kept in this process's memory: a restart clears it, and a second process would count separately.
eval_token_limit = RateLimit()


# async, so calls are counted one at a time. FastAPI runs a plain def in several threads at once.
async def limit_eval_tokens(request: Request) -> None:
    # Behind a proxy, this is the caller's own IP only if FORWARDED_ALLOW_IPS names that proxy.
    ip = request.client.host
    # monotonic only ever goes forward, even if the computer's clock is changed.
    wait = eval_token_limit.seconds_to_wait(ip, time.monotonic())
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail=f"Too many Eval Tokens. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )
