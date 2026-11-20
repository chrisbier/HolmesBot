import pytest

from holmesbot.models import mentions


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("hey Holmes", True),
        ("HOLMES, are you there?", True),
        ("holmes", True),
        ("Holmes's hat", True),
        ("sherlockholmes", False),
        ("holmesian", False),
        ("nothing here", False),
    ],
)
def test_mentions_whole_word_case_insensitive(body: str, expected: bool) -> None:
    assert mentions("Holmes", body) is expected


def test_mentions_escapes_regex_characters() -> None:
    assert mentions("bot.", "hello bot.") is True
    assert mentions("a+b", "aab") is False
