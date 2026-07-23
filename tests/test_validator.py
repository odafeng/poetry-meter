"""格律驗證。

正例取合律唐詩，反例逐條人工構造——每則只破壞一項規則，
確認驗證器抓到的正是那一項，而不是碰巧報錯。
"""

from __future__ import annotations

import pytest

from src.validator import (
    check_acrostic,
    check_dui,
    check_gu_ping,
    check_nian,
    check_parallelism,
    check_three_level_ending,
    resolve_variants,
    validate,
)

登鸛雀樓 = ["白日依山盡", "黃河入海流", "欲窮千里目", "更上一層樓"]
早發白帝城 = ["朝辭白帝彩雲間", "千里江陵一日還", "兩岸猿聲啼不住", "輕舟已過萬重山"]
相思 = ["紅豆生南國", "春來發幾枝", "願君多采擷", "此物最相思"]
山行 = ["遠上寒山石徑斜", "白雲生處有人家", "停車坐愛楓林晚", "霜葉紅於二月花"]
春望 = ["國破山河在", "城春草木深", "感時花濺淚", "恨別鳥驚心",
        "烽火連三月", "家書抵萬金", "白頭搔更短", "渾欲不勝簪"]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "lines", "template", "rhyme"),
    [
        ("登鸛雀樓", 登鸛雀樓, "五絕・仄起首句不入韻", "下平十一尤"),
        ("早發白帝城", 早發白帝城, "七絕・平起首句入韻", "上平十五刪"),
        ("相思", 相思, "五絕・仄起首句不入韻", "上平四支"),
        ("山行", 山行, "七絕・仄起首句入韻", "下平六麻"),
        ("春望", 春望, "五律・仄起首句不入韻", "下平十二侵"),
    ],
)
def test_合律唐詩全數通過(name, lines, template, rhyme):
    result = validate(lines)
    assert result.passed, f"{name} 誤判：{[v.detail for v in result.errors]}"
    assert result.matched_template is not None
    assert result.matched_template.name == template
    assert result.rhyme_group == rhyme


def test_鹿柴押仄韻應判為不合近體():
    """王維〈鹿柴〉韻腳響、上皆上聲，屬古絕。近體詩押平韻，判不通過才是對的。"""
    result = validate(["空山不見人", "但聞人語響", "返景入深林", "復照青苔上"])
    assert not result.passed
    assert any(v.rule == "韻腳非平聲" for v in result.errors)


def test_三平尾為error():
    # 「更上一層樓」→「更上雲層樓」：末三字雲層樓全平
    lines = [*登鸛雀樓[:3], "更上雲層樓"]
    result = validate(lines)
    assert not result.passed
    assert [v.rule for v in result.errors] == ["三平尾"]


def test_三仄尾為warning而非error():
    violations = check_three_level_ending(["江流石不轉"])  # 石不轉：仄仄仄
    assert [(v.rule, v.severity) for v in violations] == [("三仄尾", "warning")]


def test_平收句不得誤報三仄尾():
    """韻腳依定義必為平聲，平收句不可能三仄尾。

    「鮮」平仄兩讀，若只看實際讀音不看模板，「柳色鮮」會被誤判成三仄尾。
    """
    from src.templates import by_name

    template = by_name("七絕・仄起首句入韻")
    assert template is not None
    lines = ["好雨初晴柳色鮮", "喜隨新月到窗前", "歡如春草侵階綠", "你我今生共結緣"]
    assert check_three_level_ending(lines, template) == []
    assert [v.rule for v in check_three_level_ending(lines)] == ["三仄尾", "三仄尾"]
    assert validate(lines).passed


def test_孤平為error():
    # 「春來發兩枝」：平收句中除韻腳外僅「來」一平聲
    lines = [相思[0], "日來發兩枝", *相思[2:]]
    result = validate(lines)
    assert any(v.rule == "孤平" and v.severity == "error" for v in result.errors)


def test_孤平不誤傷仄仄仄平平():
    """「仄仄仄平平」末二字皆平，不在孤平之列。"""
    from src.templates import by_name

    template = by_name("五絕・仄起首句不入韻")
    assert template is not None
    assert check_gu_ping(登鸛雀樓, template) == []


def test_失粘():
    # 第3句二四位應與第2句相同（平／仄），此處改為仄／平
    broken = [登鸛雀樓[0], 登鸛雀樓[1], "望盡山川遠", 登鸛雀樓[3]]
    assert [v.rule for v in check_nian(broken)] == ["失粘", "失粘"]
    assert not validate(broken).passed


def test_失對():
    # 第2句二四位應與第1句相反，此處刻意同為仄／平
    broken = ["白日依山盡", "遠望青山盡", *登鸛雀樓[2:]]
    assert all(v.rule == "失對" for v in check_dui(broken))
    assert check_dui(broken)


def test_特拗句應通過():
    """楊炯〈從軍行〉第七句「寧為百夫長」＝平平仄平仄，是近體詩正規變格。"""
    從軍行 = ["烽火照西京", "心中自不平", "牙璋辭鳳闕", "鐵騎繞龍城",
             "雪暗凋旗畫", "風多雜鼓聲", "寧為百夫長", "勝作一書生"]  # fmt: skip
    assert validate(從軍行).passed


def test_特拗豁免對粘而非全面放行():
    """特拗只在第四字（五言）豁免對粘，其餘位置照常檢查。"""
    from src.templates import by_name

    template = by_name("五律・仄起首句入韻")
    assert template is not None
    lines = ["烽火照西京", "心中自不平", "牙璋辭鳳闕", "鐵騎繞龍城",
             "雪暗凋旗畫", "風多雜鼓聲", "寧為百夫長", "勝作一書生"]  # fmt: skip
    _, exempt = resolve_variants(lines, template)
    assert exempt == {(6, 3)}  # 僅第7句第4字


def test_出韻():
    # 「更上一層樓」→「更上一層山」：山屬上平十五刪，與流的下平十一尤不同韻部
    lines = [*登鸛雀樓[:3], "更上一層山"]
    result = validate(lines)
    assert any(v.rule == "出韻" for v in result.errors)


def test_鄰韻通押由旗標控制():
    # 停（下平九青）與 流（下平十一尤）非鄰韻，放寬也不該通過
    lines = [*登鸛雀樓[:3], "更上一層亭"]  # 亭：下平九青
    assert any(v.rule == "出韻" for v in validate(lines).errors)
    relaxed = validate(lines, allow_neighbor_rhyme=True)
    assert any(v.rule == "出韻" for v in relaxed.errors)


def test_鄰韻通押放寬後可過():
    # 庚青為鄰韻：驚（下平八庚）配 青（下平九青）
    lines = ["感時花濺淚", "恨別鳥知驚", "烽火連三月", "家書抵萬青"]
    strict = validate(lines)
    relaxed = validate(lines, allow_neighbor_rhyme=True)
    assert any(v.rule == "出韻" for v in strict.errors)
    assert not any(v.rule == "出韻" for v in relaxed.errors)
    assert any(v.rule == "鄰韻通押" for v in relaxed.warnings)


def test_多音字產生warning而非error():
    """「不」平仄兩讀，在需仄的位置不該直接判錯。"""
    result = validate(早發白帝城)
    assert result.passed
    多音 = [v for v in result.warnings if "多音字" in v.detail]
    assert 多音 and all(v.severity == "warning" for v in 多音)
    assert any("不" in v.detail for v in 多音)


def test_韻表查無之字產生warning而非崩潰():
    lines = ["白日依山盡", "黃河入海流", "欲窮千里\U0002a6b2", "更上一層樓"]
    result = validate(lines)
    assert any(v.rule == "查無此字" and v.severity == "warning" for v in result.violations)


def test_重複用字為warning():
    result = validate(["秦時明月漢時關", "萬里長征人未還", "但使龍城飛將在", "不教胡馬度陰山"])
    assert result.passed
    assert any(v.rule == "重複用字" and "時" in v.detail for v in result.warnings)


def test_藏頭不符為error且格律全對也不算通過():
    assert validate(登鸛雀樓).passed
    result = validate(登鸛雀樓, acrostic="白黃欲春")
    assert not result.passed
    assert [v.line_no for v in result.errors] == [4]
    assert result.errors[0].rule == "藏頭不符"


def test_藏頭字數與句數不符():
    violations = check_acrostic(登鸛雀樓, "白黃欲")
    assert len(violations) == 1
    assert violations[0].severity == "error"
    assert "不符" in violations[0].detail


def test_對仗_律詩同字相對為error():
    from src.templates import by_name

    template = by_name("五律・仄起首句不入韻")
    assert template is not None
    broken = [*春望[:3], "恨時鳥驚心", *春望[4:]]  # 頷聯第2字同為「時」
    violations = check_parallelism(broken, template)
    assert [(v.rule, v.severity, v.line_no, v.char_pos) for v in violations] == [
        ("對仗", "error", 4, 2)
    ]


def test_對仗_封閉類相對不工為warning():
    from src.templates import by_name

    template = by_name("五律・仄起首句不入韻")
    assert template is not None
    broken = [*春望[:5], "家書抵碧金", *春望[6:]]  # 三（數目）對碧（顏色）
    violations = check_parallelism(broken, template)
    assert [(v.rule, v.severity) for v in violations] == [("對仗", "warning")]


def test_對仗_真跡不誤判():
    """〈春望〉頷聯「花濺淚／鳥驚心」草木對鳥獸，類別不同卻是名對，不得誤判。"""
    from src.templates import by_name

    template = by_name("五律・仄起首句不入韻")
    assert template is not None
    assert check_parallelism(春望, template) == []
    assert validate(春望).passed


def test_對仗_絕句不檢查():
    from src.templates import by_name

    template = by_name("五絕・仄起首句不入韻")
    assert template is not None
    assert check_parallelism(登鸛雀樓, template) == []


def test_對仗_封閉類刻意不收多義字():
    """「一」「上」「中」「金」身分流動，靜態表分不出，故不收。"""
    from src.validator import SEMANTIC_CLASSES

    for char in "一二上下中前後金烏白":
        assert char not in SEMANTIC_CLASSES, char
    assert SEMANTIC_CLASSES["三"] == "數目"
    assert SEMANTIC_CLASSES["東"] == "方位"
    assert SEMANTIC_CLASSES["碧"] == "顏色"


def test_體裁不明():
    result = validate(["一二三四五六", "七八九十一二"])
    assert not result.passed
    assert result.matched_template is None
    assert result.errors[0].rule == "體裁不明"


def test_指定體裁時不會挑到別種():
    result = validate(登鸛雀樓, form="五絕", template_name="五絕・平起首句入韻")
    assert result.matched_template is not None
    assert result.matched_template.name == "五絕・平起首句入韻"
    assert not result.passed  # 該首其實是仄起，指定錯格式就該報錯
