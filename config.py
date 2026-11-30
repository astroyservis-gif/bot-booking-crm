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
    hub_bot_token: SecretStr = SecretStr("")
    hub_admin_id: int | None = None
    database_path: Path = Path("data/bookings.sqlite3")
    log_level: str = "INFO"

    @field_validator("hub_admin_id", mode="before")
    @classmethod
    def empty_admin_id(cls, value):
        return None if value == "" or value == 0 or value == "0" else value

    @field_validator("bot_token", "hub_bot_token")
    @classmethod
    def validate_token(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        token = value.get_secret_value()
        if not token and info.field_name == "hub_bot_token":
            return value
        prefix, separator, suffix = token.partition(":")
        if not separator or not prefix.isascii() or not prefix.isdigit() or not suffix or any(
            character.isspace() for character in token
        ):
            raise ValueError(f"Set {info.field_name.upper()} using a token from @BotFather")
        return value

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        value = value.upper()
        if value not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("Unsupported LOG_LEVEL")
        return value
