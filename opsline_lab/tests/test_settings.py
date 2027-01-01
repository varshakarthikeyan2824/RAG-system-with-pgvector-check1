import pytest
from opsline.settings import SettingsError, load_settings


def test_defaults_when_environment_is_empty():
    settings = load_settings({})
    assert settings.max_retries == 3
    assert settings.request_timeout_s == 2.0
    assert settings.user_budget_usd == 5.0


def test_numbers_are_read_as_numbers():
    settings = load_settings(
        {"OPSLINE_USER_BUDGET_USD": "12.5", "OPSLINE_MAX_RETRIES": "5"}
    )
    assert settings.user_budget_usd == 12.5
    assert settings.max_retries == 5


def test_text_is_stripped():
    settings = load_settings({"OPSLINE_ACTIVE_VERSION": " v7 "})
    assert settings.active_version == "v7"


def test_bad_number_is_refused():
    with pytest.raises(SettingsError):
        load_settings({"OPSLINE_MAX_RETRIES": "many"})


def test_negative_number_is_refused():
    with pytest.raises(SettingsError):
        load_settings({"OPSLINE_BACKOFF_BASE_S": "-1"})


@pytest.mark.parametrize("raw", ["nan", "inf"])
def test_non_finite_budget_is_refused(raw):
    with pytest.raises(SettingsError):
        load_settings({"OPSLINE_USER_BUDGET_USD": raw})
