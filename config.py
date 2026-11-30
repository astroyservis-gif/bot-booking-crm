import re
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
    dev_admin_id: int | None = None
    developer_username: str = ""
    database_path: Path = Path("data/bookings.sqlite3")
    log_level: str = "INFO"

    @field_validator("hub_admin_id", "dev_admin_id", mode="before")
    @classmethod
    def empty_admin_id(cls, value):
        return None if value == "" or value == 0 or value == "0" else value

    @property
    def hub_recipient_id(self) -> int | None:
        return self.hub_admin_id or self.dev_admin_id

    @property
    def developer_link(self) -> str | None:
        if self.developer_username:
            return f"https://t.me/{self.developer_username}"
        developer_id = self.dev_admin_id or self.hub_admin_id
        if developer_id is not None and developer_id > 0:
            return f"tg://user?id={developer_id}"
        return None

    @field_validator("developer_username")
    @classmethod
    def validate_developer_username(cls, value: str) -> str:
        username = value.strip().removeprefix("@")
        if username and not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
            raise ValueError("Set DEVELOPER_USERNAME to the developer's Telegram username")
        return username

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
