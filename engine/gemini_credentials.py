"""Bounded header-safe Gemini key syntax, not remote credential verification."""
import re


MAX_KEY_LENGTH = 4096


def valid_gemini_key(value, minimum=1):
    return (isinstance(value, str) and minimum <= len(value) <= MAX_KEY_LENGTH
            and re.fullmatch(r'[A-Za-z0-9._~+/=-]+', value) is not None)


def normalize_key_input(value):
    if not isinstance(value, str):
        return value
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        value = value[1:-1].strip()
    return value
