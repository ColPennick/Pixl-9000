from pixl9000.domain.chat.ai_status import AiState, classify, model_loaded, models_url

MODELS = {
    "models": [
        {
            "key": "publisher/geladen-modell",
            "loaded_instances": [{"id": "geladen-modell", "config": {}}],
        },
        {
            "key": "publisher/ruhend-modell",
            "loaded_instances": [],
        },
    ]
}


def test_models_url_replaces_chat_path():
    assert models_url("http://127.0.0.1:1234/v1/chat/completions") == "http://127.0.0.1:1234/api/v1/models"


def test_loaded_model_is_found_by_key_suffix_or_instance_id():
    assert model_loaded(MODELS, "geladen-modell") is True
    assert model_loaded(MODELS, "publisher/geladen-modell") is True


def test_unloaded_model_is_not_loaded():
    assert model_loaded(MODELS, "ruhend-modell") is False


def test_unknown_model_is_not_loaded():
    assert model_loaded(MODELS, "unbekannt") is False
    assert model_loaded({}, "geladen-modell") is False


def test_unreachable_server_is_offline_even_when_busy():
    assert classify(reachable=False, loaded=False, busy=True) is AiState.OFFLINE


def test_loaded_model_is_ready():
    assert classify(reachable=True, loaded=True, busy=False) is AiState.READY


def test_busy_unloaded_model_is_loading():
    assert classify(reachable=True, loaded=False, busy=True) is AiState.LOADING


def test_idle_unloaded_model_is_standby():
    assert classify(reachable=True, loaded=False, busy=False) is AiState.STANDBY
