from pathlib import Path

from pydantic import SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).with_name(".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    bot_token: SecretStr
    admin_ids: str | list[int] = ""
    admin_id: int = 0  # Legacy .env files
    manager_chat_id: int = 0
    hub_bot_token: SecretStr = SecretStr("")
    dev_admin_id: int = 7598090407
    database_path: Path = Path("data/bot.sqlite3")
    log_level: str = "INFO"

    @field_validator("admin_ids", mode="before")
    @classmethod
    def parse_admin_ids(cls, value: str | list[int]) -> list[int]:
        if isinstance(value, str):
            value = [int(part.strip()) for part in value.split(",") if part.strip()]
        if any(user_id <= 0 for user_id in value):
            raise ValueError("ADMIN_IDS must contain positive Telegram user IDs")
        return list(dict.fromkeys(value))

    @property
    def admins(self) -> list[int]:
        if isinstance(self.admin_ids, list) and self.admin_ids:
            return self.admin_ids
        if "admin_ids" not in self.model_fields_set and self.admin_id > 0:
            return [self.admin_id]
        return []

    @field_validator("bot_token", "hub_bot_token")
    @classmethod
    def validate_token(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        token = value.get_secret_value()
        if not token and info.field_name == "hub_bot_token":
            return value
        prefix, separator, suffix = token.partition(":")
        if not separator or not prefix.isdigit() or not suffix or any(c.isspace() for c in token):
            raise ValueError(f"Set {info.field_name.upper()} using a token from @BotFather")
        return value

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        value = value.upper()
        if value not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("Unsupported LOG_LEVEL")
        return value
