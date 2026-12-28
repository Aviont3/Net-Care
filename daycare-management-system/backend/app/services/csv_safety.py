"""Keep exported text from running as a spreadsheet formula.

Names, notes and inquiry messages come from the public. Excel and Sheets run
any cell that starts with = + - or @, so such text gets a leading apostrophe.
Plain numbers and phone numbers are left alone.
"""
import re

_NUMBER_OR_PHONE = re.compile(r"^[+-][\d\s().-]*\d$")


def csv_safe(value):
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r") and not _NUMBER_OR_PHONE.match(value):
        return "'" + value
    return value
