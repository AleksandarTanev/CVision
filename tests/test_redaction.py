import pytest

from app.services.redaction import redact


@pytest.mark.parametrize(
    "text, expected",
    [
        ("jane.example@mail.com", "[email]"),
        ("+359 88 123 4567", "[phone]"),
        ("(02) 123-4567", "[phone]"),
        ("0888.123.456", "[phone]"),
        ("https://janeexample.dev/cv", "[link]"),
        ("http://example.org", "[link]"),
        ("www.example.org", "[link]"),
        ("linkedin.com/in/jane-example", "[link]"),
        ("github.com/jane-example", "[link]"),
    ],
)
def test_contact_details_are_redacted(text, expected):
    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Python 3.12",
        "2019 - 2023",
        "2019–2023",
        "5 years",
        "C#/.NET",
        "Node.js/Express",
        "ASP.NET Core",
        "ISO 27001",
        "CI/CD",
        "Scored 98.5% on tests",
    ],
)
def test_ordinary_text_is_kept(text):
    assert redact(text) == text


def test_surrounding_text_is_preserved():
    assert redact("Email jane@x.com for Python work") == "Email [email] for Python work"


def test_several_details_in_one_text():
    text = "Jane Example, +44 20 7946 0958, jane@example.com, github.com/jane - Python developer"
    assert redact(text) == "Jane Example, [phone], [email], [link] - Python developer"


def test_url_with_email_like_part_becomes_one_link():
    assert redact("See https://example.org/u/jane@example.org now") == "See [link] now"
