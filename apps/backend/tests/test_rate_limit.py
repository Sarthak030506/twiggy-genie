from app.core.rate_limit import CALLS_PER_HOUR, HOUR, RateLimit

START = 5000.0  # a made-up time in seconds, so no test waits


def used_up_limit(ip: str) -> RateLimit:
    limit = RateLimit()
    for _ in range(CALLS_PER_HOUR):
        assert limit.seconds_to_wait(ip, START) is None
    return limit


def test_the_limit_is_200_calls_an_hour() -> None:
    assert (CALLS_PER_HOUR, HOUR) == (200, 60 * 60)


def test_call_201_is_told_how_long_is_left_in_the_hour() -> None:
    limit = used_up_limit("1.1.1.1")

    assert limit.seconds_to_wait("1.1.1.1", START) == HOUR
    assert limit.seconds_to_wait("1.1.1.1", START + 600) == HOUR - 600
    assert limit.seconds_to_wait("1.1.1.1", START + HOUR - 0.5) == 1  # never 0 while refused


def test_another_ip_is_still_allowed() -> None:
    limit = used_up_limit("1.1.1.1")

    assert limit.seconds_to_wait("2.2.2.2", START) is None


def test_calls_are_allowed_again_when_the_hour_ends() -> None:
    limit = used_up_limit("1.1.1.1")

    assert limit.seconds_to_wait("1.1.1.1", START + HOUR) is None


def test_old_ips_are_forgotten_when_the_hour_ends() -> None:
    limit = used_up_limit("1.1.1.1")

    limit.seconds_to_wait("2.2.2.2", START + HOUR)

    assert limit.calls == {"2.2.2.2": 1}
