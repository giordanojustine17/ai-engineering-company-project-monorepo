"""Load service configuration from its local dotenv file deterministically."""

import os
from pathlib import Path

from dotenv import dotenv_values


SERVICE_ENV_FILE = Path(__file__).resolve().parent / ".env"


def load_service_environment(env_file: str | Path | None = None) -> None:
    """Load non-empty dotenv values without replacing supplied settings.

    A process variable that is absent or blank is treated as unconfigured, so a
    value from the service-local dotenv file can fill it. Existing non-empty
    process values win, keeping deployment-provided settings authoritative.
    The default path is anchored to this module, never to the current directory.
    """
    dotenv_path = Path(env_file) if env_file is not None else SERVICE_ENV_FILE
    for key, raw_value in dotenv_values(dotenv_path).items():
        if raw_value is None:
            continue
        value = str(raw_value).strip()
        if value and not os.getenv(key, "").strip():
            os.environ[key] = value


load_service_environment()