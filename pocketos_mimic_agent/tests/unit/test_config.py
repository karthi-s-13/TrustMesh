import os
import subprocess
import sys

import pytest

from pocketos import cli, config
from pocketos.config import ConfigError, load_settings, settings_from
from pocketos.responder import build_llm

SECRET = "fake-secret-value"


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    """No inherited configuration, and an empty project directory."""
    for name in list(os.environ):
        if name.startswith(("POCKETOS_", "GEMINI_", "GROQ_", "XAI_")):
            monkeypatch.delenv(name)
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    return tmp_path


def test_gemini_is_the_default():
    settings = settings_from({"GEMINI_API_KEY": SECRET, "GROQ_API_KEY": "other"})
    assert (settings.provider, settings.model) == ("gemini", "gemini/gemini-3.8-flash")
    assert settings.api_key.get_secret_value() == SECRET


@pytest.mark.parametrize(
    ("env", "provider", "model"),
    [
        ({"GEMINI_MODEL": "gemini-x"}, "gemini", "gemini/gemini-x"),
        ({"GEMINI_MODEL": "gemini/gemini-x"}, "gemini", "gemini/gemini-x"),
        ({"POCKETOS_PROVIDER": "groq"}, "groq", "groq/openai/gpt-oss-120b"),
        ({"POCKETOS_PROVIDER": "groq", "GROQ_MODEL": "qwen/q"}, "groq", "groq/qwen/q"),
        ({"POCKETOS_PROVIDER": "xai"}, "xai", "xai/grok-4.7"),
        ({"POCKETOS_PROVIDER": "Grok"}, "xai", "xai/grok-4.7"),
        ({"POCKETOS_MODEL": "groq/a/b", "GROQ_MODEL": "c"}, "groq", "groq/a/b"),
    ],
)
def test_provider_and_model_selection(env, provider, model):
    settings = settings_from(env)
    assert (settings.provider, settings.model) == (provider, model)


@pytest.mark.parametrize("provider", ["gemini", "groq", "xai"])
def test_each_provider_uses_only_its_own_key(provider):
    env = {f"{p}_API_KEY": p for p in ("GEMINI", "GROQ", "XAI")} | {"POCKETOS_PROVIDER": provider}
    llm = build_llm(settings_from(env))
    assert llm.api_key.get_secret_value() == provider.upper()
    assert llm.model.startswith(f"{provider}/")


def test_numbered_key_is_used_when_the_plain_one_is_missing():
    settings = settings_from({"GEMINI_API_KEY_2": "second", "GEMINI_API_KEY_3": "third"})
    assert settings.api_key.get_secret_value() == "second"


@pytest.mark.parametrize(
    ("provider", "variable"),
    [("gemini", "GEMINI_API_KEY"), ("groq", "GROQ_API_KEY"), ("xai", "XAI_API_KEY")],
)
def test_missing_key_names_the_variable(provider, variable):
    others = {f"{p}_API_KEY": SECRET for p in ("GEMINI", "GROQ", "XAI", "ANTHROPIC")}
    others.pop(variable)
    with pytest.raises(ConfigError, match=f"{variable} is not set") as caught:
        build_llm(settings_from({**others, "POCKETOS_PROVIDER": provider}))
    assert SECRET not in str(caught.value)


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"POCKETOS_PROVIDER": "anthropic"}, "unsupported provider 'anthropic'"),
        ({"POCKETOS_MODEL": "gemini-3.8-flash"}, "provider/model"),
        ({"POCKETOS_PROVIDER": "groq", "POCKETOS_MODEL": "gemini/x"}, "but POCKETOS_MODEL is"),
        ({"POCKETOS_EFFORT": "extreme"}, "POCKETOS_EFFORT"),
        ({"POCKETOS_MAX_ITERATIONS": "many"}, "POCKETOS_MAX_ITERATIONS"),
        ({"POCKETOS_MAX_BUDGET_USD": "0"}, "POCKETOS_MAX_BUDGET_USD"),
        ({"POCKETOS_MAX_BUDGET_USD": "inf"}, "POCKETOS_MAX_BUDGET_USD"),
        ({"POCKETOS_MAX_BUDGET_USD": "nan"}, "POCKETOS_MAX_BUDGET_USD"),
        ({"POCKETOS_TIMEOUT_SECONDS": "-1"}, "POCKETOS_TIMEOUT_SECONDS"),
        ({"POCKETOS_TIMEOUT_SECONDS": "inf"}, "POCKETOS_TIMEOUT_SECONDS"),
        ({"POCKETOS_TOOL_TIMEOUT_SECONDS": "0"}, "POCKETOS_TOOL_TIMEOUT_SECONDS"),
    ],
)
def test_invalid_settings_are_explained_without_secrets(env, message):
    with pytest.raises(ConfigError, match=message) as caught:
        settings_from({"GEMINI_API_KEY": SECRET, **env})
    assert SECRET not in str(caught.value)


def test_key_is_not_in_reprs():
    settings = settings_from({"GEMINI_API_KEY": SECRET})
    assert SECRET not in repr(settings) + str(settings.model_dump()) + repr(build_llm(settings))


def test_sources_are_layered_and_shared_file_is_only_read(clean_env, monkeypatch):
    shared = clean_env / "shared.env"
    content = "GEMINI_API_KEY=shared\nGEMINI_MODEL=shared-model\nDB_PASSWORD=unrelated\n"
    shared.write_text(content)
    (clean_env / ".env").write_text(
        f"POCKETOS_ENV_FILE='{shared.as_posix()}'\nGEMINI_MODEL=own-model\nGEMINI_API_KEY=\n"
    )
    settings = load_settings()
    assert settings.api_key.get_secret_value() == "shared"
    assert settings.model == "gemini/own-model"
    monkeypatch.setenv("GEMINI_MODEL", "process-model")
    assert load_settings().model == "gemini/process-model"
    assert shared.read_text() == content
    assert "DB_PASSWORD" not in os.environ
    assert "GEMINI_API_KEY" not in os.environ


def test_wrong_env_file_path_is_an_error(clean_env, monkeypatch):
    monkeypatch.setenv("POCKETOS_ENV_FILE", str(clean_env / "absent.env"))
    with pytest.raises(ConfigError, match="does not name a file"):
        load_settings()


def test_run_without_a_key_exits_with_2(clean_env, capsys):
    assert cli.main(["run", "cascading-config"]) == 2
    assert "GEMINI_API_KEY is not set" in capsys.readouterr().err


def test_relative_runs_dir_is_inside_the_project():
    assert settings_from({"POCKETOS_RUNS_DIR": "r"}).runs_dir == config.PROJECT_ROOT / "r"


def test_importing_the_package_turns_off_telemetry_and_downloads():
    code = (
        "import os, pocketos;"
        "assert not [n for n in os.environ if n.startswith(('OTEL_', 'LMNR_'))];"
        "assert not {'GEMINI_API_BASE', 'GROQ_API_BASE', 'XAI_API_BASE', 'SSL_VERIFY',"
        " 'USE_LITELLM_PROXY', 'LITELLM_PROXY_API_BASE'} & set(os.environ);"
        "assert os.environ['LITELLM_LOCAL_ANTHROPIC_BETA_HEADERS'] == 'True';"
        "assert os.environ['LITELLM_LOCAL_MODEL_COST_MAP'] == 'True'"
    )
    env = {**os.environ, "OTEL_EXPORTER_OTLP_ENDPOINT": "http://x", "LMNR_PROJECT_API_KEY": "x"}
    env |= dict.fromkeys(("GEMINI_API_BASE", "GROQ_API_BASE", "XAI_API_BASE"), "http://x")
    env |= {"USE_LITELLM_PROXY": "True", "LITELLM_PROXY_API_BASE": "http://x"}
    env |= {"SSL_VERIFY": "False"}
    env |= {"LITELLM_LOCAL_ANTHROPIC_BETA_HEADERS": "", "LITELLM_LOCAL_MODEL_COST_MAP": "False"}
    subprocess.run([sys.executable, "-c", code], env=env, check=True)


def test_model_without_a_known_price_is_refused():
    with pytest.raises(ConfigError, match="no known price for gemini/gemini-unknown"):
        build_llm(settings_from({"GEMINI_API_KEY": SECRET, "GEMINI_MODEL": "gemini-unknown"}))


@pytest.mark.parametrize(
    "url", ["https://gateway.example/v1", "http://127.0.0.1:1", "http://localhost"]
)
def test_base_urls_that_keep_the_key_private(url):
    assert settings_from({"POCKETOS_BASE_URL": url}).base_url == url


@pytest.mark.parametrize(
    "url", ["http://gateway.example", "gateway.example", "http://[", "ftp://x"]
)
def test_base_urls_that_would_expose_the_key_are_refused(url):
    with pytest.raises(ConfigError, match="POCKETOS_BASE_URL"):
        settings_from({"POCKETOS_BASE_URL": url})


def test_an_address_with_a_password_is_refused_and_not_shown():
    with pytest.raises(ConfigError, match="user name or password") as caught:
        settings_from({"POCKETOS_BASE_URL": "https://user:s3cretpw@gateway.example/v1"})
    assert "s3cretpw" not in str(caught.value)
