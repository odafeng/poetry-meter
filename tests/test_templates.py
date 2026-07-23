"""以格律硬規則反向驗證十六式模板資料。

模板是手寫的，這裡不重寫一份推導邏輯來比對，而是拿對、粘、韻腳必平等
獨立於模板來源的規則去檢查——手寫打錯字必被抓出。
"""

from __future__ import annotations

import pytest

from src.templates import FORM_SHAPE, TEMPLATES, infer_form, templates_for

ALL = pytest.mark.parametrize("tpl", TEMPLATES, ids=lambda t: t.name)


def even_positions(pattern: str) -> str:
    """二四六位（0-indexed 的 1,3,5）——決定對與粘的關鍵位置。"""
    return pattern[1::2]


def test_十六式且每體裁四式():
    assert len(TEMPLATES) == 16
    assert len({t.name for t in TEMPLATES}) == 16
    for form in FORM_SHAPE:
        assert len(templates_for(form)) == 4


@ALL
def test_句數字數與體裁相符(tpl):
    line_count, char_count = FORM_SHAPE[tpl.form]
    assert len(tpl.lines) == line_count
    assert all(len(line) == char_count for line in tpl.lines)


@ALL
def test_偶數位不得標為不論(tpl):
    """一三五不論、二四六分明：偶數位必須是確定的平仄。"""
    for line in tpl.lines:
        assert "*" not in even_positions(line)


@ALL
def test_不論位恰為一三五(tpl):
    expected = {0, 2, 4} if tpl.form.startswith("七") else {0, 2}
    for line in tpl.lines:
        assert {i for i, c in enumerate(line) if c == "*"} == expected


@ALL
def test_對_同聯出句對句二四六相反(tpl):
    for i in range(0, len(tpl.lines), 2):
        out, pair = even_positions(tpl.lines[i]), even_positions(tpl.lines[i + 1])
        assert all(a != b for a, b in zip(out, pair, strict=True)), f"第{i + 1}、{i + 2}句失對"


@ALL
def test_粘_下聯出句與上聯對句二四六相同(tpl):
    for i in range(2, len(tpl.lines), 2):
        prev, cur = even_positions(tpl.lines[i - 1]), even_positions(tpl.lines[i])
        assert prev == cur, f"第{i}、{i + 1}句失粘"


@ALL
def test_韻腳句必平收_非韻腳句必仄收(tpl):
    for n, line in enumerate(tpl.lines, 1):
        expected = "P" if n in tpl.rhyme_lines else "Z"
        assert line[-1] == expected, f"第{n}句收字應為{expected}"


@ALL
def test_韻腳落在偶數句_首句可入韻(tpl):
    even = set(range(2, len(tpl.lines) + 1, 2))
    assert set(tpl.rhyme_lines) - {1} == even


@ALL
def test_模板自身不得三平尾或三仄尾(tpl):
    for n, line in enumerate(tpl.lines, 1):
        assert line[-3:] not in ("PPP", "ZZZ"), f"第{n}句模板本身即三連"


@ALL
def test_起式與名稱相符(tpl):
    """「平起」指首句第二字為平。"""
    assert tpl.lines[0][1] == ("P" if "平起" in tpl.name else "Z")
    assert (1 in tpl.rhyme_lines) == ("首句入韻" in tpl.name)


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (["白日依山盡", "黃河入海流", "欲窮千里目", "更上一層樓"], "五絕"),
        (["朝辭白帝彩雲間", "千里江陵一日還", "兩岸猿聲啼不住", "輕舟已過萬重山"], "七絕"),
        (["一" * 5] * 8, "五律"),
        (["一" * 7] * 8, "七律"),
        (["一" * 6] * 4, None),
        (["一" * 5, "一" * 7], None),
    ],
)
def test_由句數字數推斷體裁(lines, expected):
    assert infer_form(lines) == expected
