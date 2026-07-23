"""Shared data types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Tone = Literal["平", "仄"]


@dataclass(frozen=True)
class CharReading:
    """One 平水韻 reading of a character.

    A character with several readings yields several of these; 平仄 and 韻部
    both come from the rhyme table, never from modern pronunciation.
    """

    char: str
    tone: Tone
    rhyme_group: str  # 例：上平一東
    is_entering: bool = False  # 入聲
    sense: str | None = None  # 多音字的義項，僅高頻字有人工標註
    source: str = "詩韻"  # 詩韻 / 詞韻 / 補 / 異體，見 README 資料來源
