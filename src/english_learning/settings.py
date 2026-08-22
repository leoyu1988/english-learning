import json
import os
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr


class Settings(BaseModel):
    data_dir: Path = Path("data")
    frontend_dist: Path = Path("web/dist")
    model_base_url: str = ""
    model_name: str = ""
    model_api_key: SecretStr = Field(default_factory=lambda: SecretStr(""))
    model_timeout_seconds: float = 60.0

    @property
    def model_configured(self) -> bool:
        return bool(
            self.model_base_url.strip()
            and self.model_name.strip()
            and self.model_api_key.get_secret_value().strip()
        )

    @classmethod
    def load(cls, data_dir: Path | None = None) -> "Settings":
        resolved = data_dir or Path(os.getenv("ENGLISH_LEARNING_DATA_DIR", "data"))
        config_path = resolved / "config.json"
        values = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
        values["data_dir"] = resolved
        values["model_api_key"] = os.getenv("LLM_API_KEY", values.get("model_api_key", ""))
        return cls.model_validate(values)
