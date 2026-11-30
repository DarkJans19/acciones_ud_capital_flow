from acciones_ud.identity.application.login_throttle import LoginThrottle


def test_budget_expires_and_success_resets():
    throttle = LoginThrottle(max_attempts=2, window_seconds=10)

    assert throttle.allow("ip:user", now=0)
    throttle.record_failure("ip:user", now=0)
    throttle.record_failure("ip:user", now=1)
    assert not throttle.allow("ip:user", now=2)

    assert throttle.allow("ip:user", now=12)
    throttle.record_failure("ip:user", now=12)
    throttle.record_failure("ip:user", now=13)
    assert not throttle.allow("ip:user", now=14)

    throttle.reset("ip:user")
    assert throttle.allow("ip:user", now=14)
