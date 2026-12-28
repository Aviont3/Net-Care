"""Rules for new passwords, shared by setup, staff accounts, parent
activation and password reset. Existing passwords keep working."""

MIN_LENGTH = 10
MAX_BYTES = 72  # bcrypt ignores (or refuses) anything longer

# Published in this repository's old docs and scripts, so everyone knows them.
# Accounts that still use one can't sign in on a production server.
PUBLISHED_PASSWORDS = frozenset({
    "admin123", "staff123", "parent123", "Admin123!", "password123",
    "E2eAdmin!234", "E2eStaff!234", "E2eParent!234",
})

# Common choices that are long enough to pass the length rule (compared
# lowercase, with trailing digits and punctuation removed).
_COMMON_WORDS = frozenset({
    "password", "passw0rd", "p@ssword", "p@ssw0rd", "qwerty", "qwertyuiop", "letmein", "welcome", "iloveyou",
    "admin", "administrator", "daycare", "childcare", "netcare", "nettas", "parent", "staff", "teacher",
    "abc", "abcdefghij", "changeme", "sunshine", "princess", "football", "baseball", "monkey", "dragon",
})


def check_new_password(password: str, email: str = "") -> None:
    """Raise ValueError, with a message fit to show the person, if the password is too weak."""
    if len(password) < MIN_LENGTH:
        raise ValueError(f"Use at least {MIN_LENGTH} characters.")
    if len(password.encode("utf-8")) > MAX_BYTES:
        raise ValueError(f"Use at most {MAX_BYTES} characters.")
    lowered = password.lower()
    core = lowered.rstrip("0123456789!@#$%^&*().,?-_ ")
    if len(set(lowered)) < 5 or not core or core in _COMMON_WORDS or lowered in {p.lower() for p in PUBLISHED_PASSWORDS}:
        raise ValueError("That password is too easy to guess. Try a few unrelated words.")
    name = (email or "").split("@")[0].lower()
    if len(name) >= 4 and name in lowered:
        raise ValueError("Don't use your email address in your password.")
