from careerdemon.config import Settings


def test_default_settings_are_local_first():
    settings = Settings(_env_file=None)
    assert settings.ollama_model == "qwen3:8b"
    assert settings.require_human_approval is True
    assert settings.max_jobs_per_run == 80


def test_timezone_and_schedule_are_validated():
    settings = Settings(_env_file=None, app_timezone="Asia/Kathmandu")
    assert settings.app_timezone == "Asia/Kathmandu"


def test_invalid_schedule_is_rejected():
    try:
        Settings(_env_file=None, morning_search_time="25:61")
    except ValueError:
        return
    raise AssertionError("Invalid schedule should fail validation")
