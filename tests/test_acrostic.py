"""藏頭詩預檢與驗證。"""

from __future__ import annotations

import pytest

from src.acrostic import check_acrostic_feasibility, first_char_constraint
from src.rhyme_table import possible_tones
from src.templates import by_name, templates_for
from src.validator import validate


def test_春夏秋冬七絕可行():
    result = check_acrostic_feasibility("春夏秋冬", "七絕")
    assert result.is_feasible
    assert len(result.compatible_templates) == 4  # 七言首字皆不論位
    assert result.blocking_chars == []
    assert result.suggestion is None


def test_七言首字全為不論位():
    """七言藏頭遠比五言容易的根據：首字之後尚有第三、五字可調節。"""
    for form in ("七絕", "七律"):
        for template in templates_for(form):
            assert all(
                first_char_constraint(template, i)[0] is None for i in range(len(template.lines))
            )


def test_五絕每式皆有首字必平之句():
    """孤平凌駕於一三五不論：五言「平平仄仄平」首字用仄即犯孤平。"""
    for template in templates_for("五絕"):
        constraints = [first_char_constraint(template, i)[0] for i in range(4)]
        assert "平" in constraints


def test_四字全仄配五絕不可行且給建議():
    for char in "石竹國日":
        assert possible_tones(char) == {"仄"}
    result = check_acrostic_feasibility("石竹國日", "五絕")
    assert not result.is_feasible
    assert result.compatible_templates == []
    assert result.blocking_chars
    assert result.suggestion is not None
    assert "七絕" in result.suggestion


def test_同一組藏頭改七絕即可行():
    assert check_acrostic_feasibility("石竹國日", "七絕").is_feasible


def test_五絕相容條件為第二或第四字可平():
    """四式五絕分別要求第2或第4句首字為平，故只要其一可平即有格式可用。"""
    assert check_acrostic_feasibility("日快樂生", "五絕").is_feasible  # 第4字生為平
    assert check_acrostic_feasibility("日生樂快", "五絕").is_feasible  # 第2字生為平
    assert not check_acrostic_feasibility("生石竹日", "五絕").is_feasible  # 平聲落在第1字


def test_建議同時給出換體裁與調整順序兩條路():
    result = check_acrostic_feasibility("生石竹日", "五絕")
    assert not result.is_feasible
    assert result.suggestion is not None
    assert "七絕" in result.suggestion
    assert "順序" in result.suggestion


def test_藏頭字數與句數不符直接回報不可行():
    result = check_acrostic_feasibility("生日快樂", "五律")
    assert not result.is_feasible
    assert result.compatible_templates == []
    assert result.suggestion is not None
    assert "8" in result.suggestion and "4" in result.suggestion


@pytest.mark.parametrize("form", ["七絕", "五絕", "七律", "五律"])
def test_字數相符才可能可行(form):
    lines = 4 if form.endswith("絕") else 8
    assert not check_acrostic_feasibility("春" * (lines + 1), form).is_feasible
    assert not check_acrostic_feasibility("春" * (lines - 1), form).is_feasible


def test_未知體裁應拋錯():
    with pytest.raises(ValueError, match="未知體裁"):
        check_acrostic_feasibility("春夏秋冬", "詞牌")


def test_首字不符的生成結果產生error():
    生成 = ["白日依山盡", "黃河入海流", "欲窮千里目", "更上一層樓"]
    result = validate(生成, acrostic="白黃欲更")
    assert result.passed  # 藏頭相符，格律亦合
    偏離 = validate(生成, acrostic="白黃欲登")
    assert not 偏離.passed
    error = next(v for v in 偏離.errors if v.rule == "藏頭不符")
    assert error.line_no == 4
    assert "「登」" in error.detail and "「更」" in error.detail


def test_相容模板確實可用於實際驗證():
    """預檢說相容，就不該在該格式上因首字平仄而失敗。"""
    result = check_acrostic_feasibility("春夏秋冬", "五絕")
    assert result.is_feasible
    for name in result.compatible_templates:
        template = by_name(name)
        assert template is not None
        for index, char in enumerate("春夏秋冬"):
            required, _ = first_char_constraint(template, index)
            assert required is None or required in possible_tones(char)
