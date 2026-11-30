"""Number linter (SPEC R5): hard gate on LLM prose. Any digit outside an {{ev:NNNN}} placeholder
fails unless the token is in the run allowlist built from categorical tool outputs."""

from __future__ import annotations

import re
from collections.abc import Iterable

from pydantic import BaseModel

from kf.ledger.renderer import PLACEHOLDER

TOKEN = re.compile(r"[A-Za-z0-9_./:+\-]*\d[A-Za-z0-9_./:+\-]*")
NUMBER_WORDS = (
    r"zero|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
    r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand|million|billion|dozen|half|halved|halving|thirds?|"
    r"quarters?|double|doubled|doubling|triple|tripled|twice|thrice|percent|percentage|"
    r"fold|tenfold|pp|bps|basis points?"
)
WORDS = re.compile(rf"\b({NUMBER_WORDS})\b", re.IGNORECASE)
SYMBOLS = re.compile(r"[%‰½⅓¼¾]|~\s*\{\{")


class Violation(BaseModel):
    kind: str
    token: str
    position: int


def lint(text: str, allowlist: Iterable[str]) -> list[Violation]:
    allowed = {a.strip() for a in allowlist}
    stripped = PLACEHOLDER.sub(lambda m: "§" * len(m.group(0)), text)
    out: list[Violation] = []
    for m in TOKEN.finditer(stripped):
        tok = m.group(0).strip(".:-/")
        if tok in allowed or tok.rstrip("s") in allowed:
            continue
        out.append(Violation(kind="digit", token=tok, position=m.start()))
    for m in WORDS.finditer(stripped):
        out.append(Violation(kind="number_word", token=m.group(0), position=m.start()))
    for m in SYMBOLS.finditer(stripped):
        out.append(Violation(kind="symbol", token=m.group(0), position=m.start()))
    return out
