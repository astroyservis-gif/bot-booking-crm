import re


def normalize_phone(value: str) -> str | None:
    if len(value) > 40 or not re.fullmatch(r"\+?[0-9() .-]+", value):
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) == 11 and digits.startswith("8") and not value.startswith("+"):
        return "+7" + digits[1:]
    if len(digits) == 10 and not value.startswith("+"):
        return "+7" + digits
    if 10 <= len(digits) <= 15:
        return "+" + digits
    return None


def valid_contact(value: str) -> str | None:
    if len(value) > 160:
        return None
    phone = normalize_phone(value)
    if phone:
        return phone
    if re.fullmatch(r"@[A-Za-z0-9_]{5,32}|[^\s@]+@[^\s@]+\.[^\s@]+", value):
        return value
    return None
