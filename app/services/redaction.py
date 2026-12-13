"""Best-effort removal of contact details from evidence excerpts.

Excerpts are copied from the user's CV and job text, so they can contain an
email address, phone number or profile link. redact() replaces the obvious
ones with [email], [phone] and [link] before an excerpt is shown, saved or sent
anywhere.

This is best-effort, as the design document says: unusual formats can slip
through, and some numbers that look like phone numbers (for example a date
written as 01.02.2020) are removed too.
"""

import re

# URLs with a scheme or "www.", plus the profile sites CVs link to most often.
# Other bare domains are left alone on purpose: "Node.js/Express" or
# "ASP.NET/C#" look like domains with a path, but are skills.
_URL = re.compile(
    r"(?:\bhttps?://|\bwww\.|\b(?:linkedin|github)\.com/)[^\s<>\"']*",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A phone-number candidate: an optional "+" or "(", then digits that may be
# separated by spaces, dots, dashes or brackets. _replace_phone decides.
_PHONE = re.compile(r"(?<!\w)[+(]?\d[\d\s().-]*\d(?!\w)")
_YEAR_RANGE = re.compile(r"(?:19|20)\d\d\s*-\s*(?:19|20)\d\d")

_MIN_PHONE_DIGITS = 7
_TRAILING_PUNCTUATION = ".,;:!?)"


def _replace_url(match: re.Match) -> str:
    # Keep sentence punctuation that follows a link: "see www.example.org." -> "see [link]."
    url = match.group()
    stripped = url.rstrip(_TRAILING_PUNCTUATION)
    return "[link]" + url[len(stripped):]


def _replace_phone(match: re.Match) -> str:
    candidate = match.group()
    digits = sum(char.isdigit() for char in candidate)
    if digits < _MIN_PHONE_DIGITS or _YEAR_RANGE.fullmatch(candidate):
        return candidate  # a version, a percentage, a year range...
    return "[phone]"


def redact(text: str) -> str:
    """Replace email addresses, phone numbers and links with placeholders."""
    text = _URL.sub(_replace_url, text)  # first, so an "@" inside a URL stays part of the link
    text = _EMAIL.sub("[email]", text)
    return _PHONE.sub(_replace_phone, text)
