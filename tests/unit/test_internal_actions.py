from pixl9000.infrastructure.discord.internal_actions import InternalActionTracker


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_recent_action_is_reported_once():
    tracker = InternalActionTracker(clock=_Clock())

    tracker.remember("ban", 5)

    assert tracker.was_recent("ban", 5)
    assert not tracker.was_recent("ban", 5)


def test_old_action_is_not_reported():
    clock = _Clock()
    tracker = InternalActionTracker(clock=clock)

    tracker.remember("ban", 5)
    clock.now = 11

    assert not tracker.was_recent("ban", 5)


def test_actions_are_separated_by_type_and_target():
    tracker = InternalActionTracker(clock=_Clock())

    tracker.remember("ban", 5)

    assert not tracker.was_recent("kick", 5)
    assert not tracker.was_recent("ban", 6)
