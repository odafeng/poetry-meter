"""平水韻查表。

判平仄一律查此表，不得改用 pypinyin 或任何基於現代普通話的方法：普通話沒有
入聲，入聲字已散入四聲，用聲調反推平仄會造成系統性錯判（「石」「白」「竹」
今讀陽平，在近體詩中卻是仄聲）。

表由 scripts/build_rhyme_table.py 產生，此處只讀 JSON，無第三方相依。
"""

from __future__ import annotations

import json
from pathlib import Path

from src.models import CharReading, Tone

DATA = Path(__file__).resolve().parent.parent / "data"


def _load() -> dict[str, list[CharReading]]:
    table: dict[str, list[CharReading]] = {}
    for name, is_poly in (("pingshui.json", False), ("polyphonic.json", True)):
        raw = json.loads((DATA / name).read_text(encoding="utf-8"))
        for char, entry in raw.items():
            readings = entry if is_poly else [entry]
            table[char] = [
                CharReading(
                    char=char,
                    tone=r["tone"],
                    rhyme_group=r["rhyme_group"],
                    is_entering=r.get("is_entering", False),
                    sense=r.get("sense"),
                    source=r.get("source", "詩韻"),
                )
                for r in readings
            ]
    return table


_TABLE = _load()


def lookup(char: str) -> list[CharReading]:
    """回傳該字的所有讀音；查無此字回傳空 list，呼叫端須自行處理。"""
    return _TABLE.get(char, [])


def is_ambiguous(char: str) -> bool:
    """是否為多音字（讀音多於一個，含同平仄而異韻部者）。

    只關心平仄是否兩可時，請改用 ``len(possible_tones(char)) > 1``：
    「行」跨平仄，「樂」三讀卻恆仄，兩者在格律上意義不同。
    """
    return len(lookup(char)) > 1


def possible_tones(char: str) -> set[Tone]:
    """該字在格律上可能的平仄；查無此字回傳空 set。"""
    return {reading.tone for reading in lookup(char)}


def rhyme_groups(char: str) -> set[str]:
    """該字可能的韻部；查無此字回傳空 set。"""
    return {reading.rhyme_group for reading in lookup(char)}
