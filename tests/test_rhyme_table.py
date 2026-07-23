"""韻表查詢與資料完整性。"""

from __future__ import annotations

import pytest

from src.rhyme_table import _TABLE, is_ambiguous, lookup, possible_tones, rhyme_groups

_GROUPS = {r.rhyme_group for readings in _TABLE.values() for r in readings}


def test_單音字_東():
    (reading,) = lookup("東")
    assert (reading.tone, reading.rhyme_group) == ("平", "上平一東")
    assert not reading.is_entering


def test_入聲字_石_今讀陽平仍須判仄():
    (reading,) = lookup("石")
    assert (reading.tone, reading.rhyme_group) == ("仄", "入聲十一陌")
    assert reading.is_entering


def test_多音字_重_跨平仄():
    assert is_ambiguous("重")
    assert possible_tones("重") == {"平", "仄"}
    assert rhyme_groups("重") == {"上平二冬", "上聲二腫", "去聲二宋"}


def test_多音字_樂_三讀恆仄():
    """多讀不等於平仄兩可，格律上「樂」只能當仄聲用。"""
    assert is_ambiguous("樂")
    assert possible_tones("樂") == {"仄"}


def test_查無此字回傳空list而非拋錯():
    assert lookup("Ω") == []
    assert possible_tones("Ω") == set()
    assert not is_ambiguous("Ω")


def test_高頻多音字有義項標註():
    senses = {r.tone: r.sense for r in lookup("為")}
    assert senses["平"] and senses["仄"]
    assert senses["平"] != senses["仄"]


@pytest.mark.parametrize("char", "溪啼沉遍堤簷猿爐岩雲月風花".strip())
def test_常用詩字皆在表中(char: str):
    assert lookup(char), f"{char} 查無此字"


def test_韻部恰為一百零六且平仄一致():
    groups = {r.rhyme_group for readings in _TABLE.values() for r in readings}
    assert len(groups) == 106
    tone_of_group: dict[str, str] = {}
    for readings in _TABLE.values():
        for r in readings:
            assert tone_of_group.setdefault(r.rhyme_group, r.tone) == r.tone
            assert r.is_entering == r.rhyme_group.startswith("入聲")
            assert (r.tone == "平") == r.rhyme_group.startswith(("上平", "下平"))


def test_每個韻目字都屬於自己的韻部():
    """韻目即該韻部的代表字。維基文庫的下平一先漏收「先」，靠此不變量補回。"""
    eyes = {g: g[2:] if g.startswith(("上平", "下平")) else g[2:] for g in _GROUPS}
    for group, eye in eyes.items():
        char = eye.lstrip("一二三四五六七八九十")
        assert group in rhyme_groups(char), f"{group} 的韻目「{char}」不在該韻部"


def test_每字至少一讀且無重複韻部():
    for char, readings in _TABLE.items():
        assert readings, char
        groups = [r.rhyme_group for r in readings]
        assert len(groups) == len(set(groups)), char
