from pantheon_cursor.acp.session_state import apply_mode_id, merge_session_state


def test_merge_does_not_wipe_config_options_with_empty_list() -> None:
    state = {
        "sessionId": "s1",
        "configOptions": [
            {
                "id": "mode",
                "category": "mode",
                "currentValue": "agent",
                "options": [{"value": "agent"}, {"value": "plan"}],
            }
        ],
        "modes": {"currentModeId": "agent", "availableModes": [{"id": "agent"}, {"id": "plan"}]},
    }
    merge_session_state(state, {"configOptions": [], "sessionId": "s1"})
    assert len(state["configOptions"]) == 1
    assert state["configOptions"][0]["id"] == "mode"


def test_merge_applies_mode_id_and_patches_options() -> None:
    state = {
        "configOptions": [
            {
                "id": "mode",
                "category": "mode",
                "currentValue": "agent",
                "options": [{"value": "agent"}, {"value": "ask"}],
            }
        ],
        "modes": {"currentModeId": "agent", "availableModes": [{"id": "agent"}, {"id": "ask"}]},
    }
    merge_session_state(state, {"modeId": "ask"})
    assert state["modes"]["currentModeId"] == "ask"
    assert state["configOptions"][0]["currentValue"] == "ask"


def test_merge_keeps_available_modes_when_incoming_empty() -> None:
    state = {
        "modes": {
            "currentModeId": "agent",
            "availableModes": [{"id": "agent"}, {"id": "plan"}],
        }
    }
    merge_session_state(state, {"modes": {"currentModeId": "plan", "availableModes": []}})
    assert state["modes"]["currentModeId"] == "plan"
    assert len(state["modes"]["availableModes"]) == 2


def test_apply_mode_id() -> None:
    state: dict = {"modes": {}, "configOptions": [{"id": "mode", "currentValue": "agent"}]}
    apply_mode_id(state, "plan")
    assert state["modes"]["currentModeId"] == "plan"
    assert state["configOptions"][0]["currentValue"] == "plan"
