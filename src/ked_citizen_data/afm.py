"""Validation of the Greek tax identification number (ΑΦΜ / AFM)."""

from __future__ import annotations

from .exceptions import InvalidAfmError


def is_valid_afm(afm: str) -> bool:
    """Return ``True`` if ``afm`` is a syntactically valid Greek AFM.

    An AFM is 9 digits. The last digit is a check digit: the first 8 digits,
    weighted by descending powers of two (2^8 ... 2^1), are summed; the sum
    modulo 11, then modulo 10, must equal the check digit. ``000000000`` is
    rejected.
    """
    if not isinstance(afm, str) or len(afm) != 9 or not afm.isascii() or not afm.isdigit():
        return False
    if afm == "000000000":
        return False
    total = sum(int(digit) << (8 - i) for i, digit in enumerate(afm[:8]))
    return (total % 11) % 10 == int(afm[8])


def validate_afm(afm: str) -> str:
    """Return ``afm`` stripped of surrounding whitespace, or raise.

    :raises InvalidAfmError: if the value is not a valid AFM. The message never
        contains the value itself, so it is safe to log.
    """
    candidate = afm.strip() if isinstance(afm, str) else afm
    if not is_valid_afm(candidate):
        raise InvalidAfmError("Invalid AFM: expected 9 digits with a valid check digit.")
    return candidate
