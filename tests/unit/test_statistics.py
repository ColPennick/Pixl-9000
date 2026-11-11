from pixl9000.domain.statistics.rules import KINDS, count_members, counter_label


def test_count_members_reports_members_humans_bots_and_online():
    counts = count_members([False, False, True], total=3, online=2)

    assert counts == {"members": 3, "humans": 2, "bots": 1, "online": 2}


def test_count_members_online_defaults_to_zero():
    assert count_members([False], total=1)["online"] == 0


def test_online_counter_has_label():
    assert counter_label("online", 4) == "Online: 4"
    assert "online" in KINDS
