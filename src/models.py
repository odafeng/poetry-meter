"""Shared data types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from src.templates import Template

Tone = Literal["平", "仄"]
Severity = Literal["error", "warning"]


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


@dataclass
class Violation:
    line_no: int  # 1-indexed
    char_pos: int | None  # 1-indexed；整句層級的違規為 None
    rule: str
    detail: str
    severity: Severity


@dataclass
class ValidationResult:
    matched_template: Template | None
    rhyme_group: str | None
    violations: list[Violation] = field(default_factory=list)

    @property
    def errors(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "error"]

    @property
    def warnings(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "warning"]

    @property
    def passed(self) -> bool:
        return not self.errors
