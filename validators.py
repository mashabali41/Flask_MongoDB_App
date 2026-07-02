import re

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
MIN_PASSWORD_LEN = 6
HOUSE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-\/]{1,19}$")

UTILITY_TYPES = ("electricity", "water", "gas", "maintenance", "sewerage")
BILL_STATUSES = ("pending", "paid", "overdue", "partial")


def validate_email(email: str) -> str | None:
    if not email or not EMAIL_RE.match(email):
        return "A valid email address is required"
    return None


def validate_password(password: str, min_len: int = MIN_PASSWORD_LEN) -> str | None:
    if not password or len(password) < min_len:
        return f"Password must be at least {min_len} characters"
    return None


def validate_name(name: str) -> str | None:
    if not name or len(name.strip()) < 2:
        return "Name must be at least 2 characters"
    return None


def validate_house_number(house: str) -> str | None:
    house = (house or "").strip().upper()
    if not house or not HOUSE_RE.match(house):
        return "House number must be 2–20 characters (letters, numbers, - or /)"
    return None


def normalize_house(house: str) -> str:
    return house.strip().upper()


def validate_phone(phone: str) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 10 or len(digits) > 15:
        return "Phone number must be 10–15 digits"
    return None
