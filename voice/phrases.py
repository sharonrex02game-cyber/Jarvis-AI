"""Text helpers for voice: what to say, how to split it, and how to read yes/no answers."""
from __future__ import annotations

import re

_YES = re.compile(r"\b(yes|yeah|yep|yup|sure|okay|ok|proceed|confirm|confirmed|affirmative|go ahead|do it|please do|go on)\b")
_NO = re.compile(r"\b(no|nope|nah|don't|dont|do not|not|stop|cancel|never|deny|negative|abort|wait)\b")
_END = {"stop", "cancel", "never mind", "nevermind", "that's all", "thats all", "that will be all",
        "that is all", "goodbye", "good bye", "bye", "thank you", "thanks"}


def speakable(text: str, limit: int = 450) -> str:
    """Strip markdown, code and links, and cut long text at a sentence end."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"[`*#>_|]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1] if end > 40 else cut.rsplit(" ", 1)[0]


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def parse_yes_no(text: str) -> bool:
    """True only for a clear yes. Anything unclear counts as no."""
    clean = text.lower().replace("\u2019", "'")
    if _NO.search(clean):
        return False
    return bool(_YES.search(clean))


def is_end_phrase(text: str) -> bool:
    clean = re.sub(r"[^a-z' ]", "", text.lower().replace("\u2019", "'"))
    clean = re.sub(r"\s+", " ", clean).strip().removesuffix(" jarvis")
    return clean in _END or clean.startswith(("never mind", "that's all", "that will be all"))