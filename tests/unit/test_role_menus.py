import pytest

from pixl9000.core.errors import NotFoundError, ValidationError
from pixl9000.domain.role_menus.rules import (
    MAX_OPTIONS,
    create_menu,
    delete_menu,
    find_menu,
    remove_menu_role,
    require_roles_for_publish,
    selection_changes,
    set_menu_role,
)


def _data():
    return {"next_id": 1, "menus": []}


def _menu(data=None, mode="multi"):
    return create_menu(
        data if data is not None else _data(),
        title="Farben",
        description="Wähle deine Farbe",
        channel_id=5,
        mode=mode,
    )


def test_create_assigns_increasing_ids():
    data = _data()

    first = _menu(data)
    second = _menu(data)

    assert (first["id"], second["id"]) == (1, 2)
    assert data["next_id"] == 3


def test_create_rejects_unknown_mode():
    with pytest.raises(ValidationError):
        _menu(mode="other")


def test_set_role_adds_then_updates_without_duplicates():
    menu = _menu()

    assert set_menu_role(menu, role_id=10, label="Rot", description=None, emoji=None) is True
    assert set_menu_role(menu, role_id=10, label="Dunkelrot", description="x", emoji="🔴") is False

    assert len(menu["roles"]) == 1
    assert menu["roles"][0]["label"] == "Dunkelrot"


def test_set_role_respects_discord_option_limit():
    menu = _menu()

    for index in range(MAX_OPTIONS):
        set_menu_role(menu, role_id=index + 1, label=f"R{index}", description=None, emoji=None)

    with pytest.raises(ValidationError):
        set_menu_role(menu, role_id=999, label="Zu viel", description=None, emoji=None)


def test_empty_label_is_rejected():
    with pytest.raises(ValidationError):
        set_menu_role(_menu(), role_id=1, label="   ", description=None, emoji=None)


def test_remove_missing_role_raises():
    menu = _menu()

    with pytest.raises(NotFoundError):
        remove_menu_role(menu, 1)


def test_publish_requires_at_least_one_role():
    with pytest.raises(ValidationError):
        require_roles_for_publish(_menu())


def test_multi_selection_adds_and_removes_only_menu_roles():
    menu = _menu(mode="multi")
    for role_id in (1, 2, 3):
        set_menu_role(menu, role_id=role_id, label=f"R{role_id}", description=None, emoji=None)

    to_add, to_remove = selection_changes(
        menu,
        selected_role_ids={2, 3},
        current_role_ids={1, 50},
    )

    assert to_add == {2, 3}
    assert to_remove == {1}


def test_single_mode_rejects_two_roles():
    menu = _menu(mode="single")
    for role_id in (1, 2):
        set_menu_role(menu, role_id=role_id, label=f"R{role_id}", description=None, emoji=None)

    with pytest.raises(ValidationError):
        selection_changes(menu, selected_role_ids={1, 2}, current_role_ids=set())


def test_selection_ignores_roles_outside_menu():
    menu = _menu()
    set_menu_role(menu, role_id=1, label="R1", description=None, emoji=None)

    to_add, to_remove = selection_changes(menu, selected_role_ids={99}, current_role_ids={1})

    assert to_add == set()
    assert to_remove == {1}


def test_delete_and_find_menu():
    data = _data()
    menu = _menu(data)

    assert find_menu(data, menu["id"]) is menu
    assert delete_menu(data, menu["id"]) is menu
    with pytest.raises(NotFoundError):
        find_menu(data, menu["id"])
