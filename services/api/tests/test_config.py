import os

import config


def test_service_environment_loads_explicit_file_independent_of_cwd(
    tmp_path, monkeypatch
):
    env_file = tmp_path / "services" / "api" / ".env"
    env_file.parent.mkdir(parents=True)
    env_file.write_text(
        "RESEND_API_KEY=dotenv-test-key\n"
        "RESEND_FROM_EMAIL=dotenv@example.test\n"
        "PASSWORD_RESET_FRONTEND_URL=https://frontend.example.test\n",
        encoding="utf-8",
    )
    other_directory = tmp_path / "elsewhere"
    other_directory.mkdir()
    monkeypatch.chdir(other_directory)
    monkeypatch.setattr(config, "SERVICE_ENV_FILE", env_file)
    for name in (
        "RESEND_API_KEY",
        "RESEND_FROM_EMAIL",
        "PASSWORD_RESET_FRONTEND_URL",
    ):
        monkeypatch.delenv(name, raising=False)

    config.load_service_environment()

    assert os.environ["RESEND_API_KEY"] == "dotenv-test-key"
    assert os.environ["RESEND_FROM_EMAIL"] == "dotenv@example.test"
    assert (
        os.environ["PASSWORD_RESET_FRONTEND_URL"]
        == "https://frontend.example.test"
    )


def test_empty_process_variables_are_filled_but_external_values_are_preserved(
    tmp_path, monkeypatch
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DOTENV_FILL=from-file\nEXTERNAL_SETTING=from-file\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DOTENV_FILL", "   ")
    monkeypatch.setenv("EXTERNAL_SETTING", "deployment-value")

    config.load_service_environment(env_file)

    assert os.environ["DOTENV_FILL"] == "from-file"
    assert os.environ["EXTERNAL_SETTING"] == "deployment-value"