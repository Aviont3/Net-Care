"""Rules every new password must meet. Existing passwords keep working."""

import re

MIN_LENGTH = 10
MAX_BYTES = 72  # bcrypt ignores anything after this

_COMMON = {
    "password", "password1", "password12", "password123", "password1234", "passw0rd", "passw0rd123",
    "1234567890", "12345678910", "123456789012", "0123456789", "0987654321", "qwertyuiop", "qwerty12345",
    "qwerty1234", "1q2w3e4r5t", "abcdefghij", "abcd123456", "iloveyou123", "letmein1234", "welcome1234",
    "welcome123", "admin12345", "administrator", "changeme123", "daycare123", "daycare1234", "childcare1",
    "childcare123", "netcare123", "netcare1234", "sunshine123", "princess123", "football123", "baseball123",
}


def check_new_password(password: str, email: str = "") -> None:
    """Raise ValueError, with a message to show the person, if the password is too weak."""
    if len(password) < MIN_LENGTH:
        raise ValueError(f"Use at least {MIN_LENGTH} characters.")
    if len(password.encode("utf-8")) > MAX_BYTES:
        raise ValueError("That password is too long. Use 72 characters or fewer.")
    lowered = password.lower()
    if lowered in _COMMON or len(set(lowered)) < 4:
        raise ValueError("That password is too easy to guess. Try a few words together.")
    name = email.split("@")[0].lower()
    if len(name) >= 4 and re.sub(r"[\W\d_]+", "", lowered.replace(name, "")) == "":
        raise ValueError("Don't build your password from your email address.")
