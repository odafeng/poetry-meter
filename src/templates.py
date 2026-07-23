"""近體詩格律模板。

'P' 平、'Z' 仄、'*' 不論。十六式全部顯式寫出，不以推導邏輯生成——推導一旦出錯，
除錯時分不清是模板錯還是驗證器錯。正確性改由 tests/test_templates.py 以
對、粘、韻腳必平三條硬規則反向驗證。

「一三五不論」即七言第 1、3、5 字與五言第 1、3 字標為 '*'。但這只是概略說法，
下列三條凌駕於 '*'（見 validator.py）：三平尾、三仄尾、孤平。
"""

from __future__ import annotations

from dataclasses import dataclass

# 七言四種基本句式（括號內為未套用「一三五不論」的嚴式）
QI_A = "*P*Z*PP"  # 平平仄仄仄平平  平起平收
QI_B = "*Z*P*ZP"  # 仄仄平平仄仄平  仄起平收
QI_C = "*Z*P*ZZ"  # 仄仄平平平仄仄  仄起仄收
QI_D = "*P*Z*PZ"  # 平平仄仄平平仄  平起仄收

# 五言四種基本句式（即七言去其上二字，故平仄起式相反）
WU_A = "*Z*PP"  # 仄仄仄平平  仄起平收
WU_B = "*P*ZP"  # 平平仄仄平  平起平收
WU_C = "*P*ZZ"  # 平平平仄仄  平起仄收
WU_D = "*Z*PZ"  # 仄仄平平仄  仄起仄收


@dataclass(frozen=True)
class Template:
    name: str  # 例："七絕・仄起首句入韻"
    form: str  # 七絕 / 五絕 / 七律 / 五律
    lines: tuple[str, ...]  # 每句一個 pattern 字串
    rhyme_lines: tuple[int, ...]  # 需押韻的句序（1-indexed）


TEMPLATES: tuple[Template, ...] = (
    # ── 七絕 ──
    Template("七絕・平起首句入韻", "七絕", (QI_A, QI_B, QI_C, QI_A), (1, 2, 4)),
    Template("七絕・平起首句不入韻", "七絕", (QI_D, QI_B, QI_C, QI_A), (2, 4)),
    Template("七絕・仄起首句入韻", "七絕", (QI_B, QI_A, QI_D, QI_B), (1, 2, 4)),
    Template("七絕・仄起首句不入韻", "七絕", (QI_C, QI_A, QI_D, QI_B), (2, 4)),
    # ── 五絕 ──
    Template("五絕・平起首句入韻", "五絕", (WU_B, WU_A, WU_D, WU_B), (1, 2, 4)),
    Template("五絕・平起首句不入韻", "五絕", (WU_C, WU_A, WU_D, WU_B), (2, 4)),
    Template("五絕・仄起首句入韻", "五絕", (WU_A, WU_B, WU_C, WU_A), (1, 2, 4)),
    Template("五絕・仄起首句不入韻", "五絕", (WU_D, WU_B, WU_C, WU_A), (2, 4)),
    # ── 七律 ──
    Template(
        "七律・平起首句入韻",
        "七律",
        (QI_A, QI_B, QI_C, QI_A, QI_D, QI_B, QI_C, QI_A),
        (1, 2, 4, 6, 8),
    ),
    Template(
        "七律・平起首句不入韻",
        "七律",
        (QI_D, QI_B, QI_C, QI_A, QI_D, QI_B, QI_C, QI_A),
        (2, 4, 6, 8),
    ),
    Template(
        "七律・仄起首句入韻",
        "七律",
        (QI_B, QI_A, QI_D, QI_B, QI_C, QI_A, QI_D, QI_B),
        (1, 2, 4, 6, 8),
    ),
    Template(
        "七律・仄起首句不入韻",
        "七律",
        (QI_C, QI_A, QI_D, QI_B, QI_C, QI_A, QI_D, QI_B),
        (2, 4, 6, 8),
    ),
    # ── 五律 ──
    Template(
        "五律・平起首句入韻",
        "五律",
        (WU_B, WU_A, WU_D, WU_B, WU_C, WU_A, WU_D, WU_B),
        (1, 2, 4, 6, 8),
    ),
    Template(
        "五律・平起首句不入韻",
        "五律",
        (WU_C, WU_A, WU_D, WU_B, WU_C, WU_A, WU_D, WU_B),
        (2, 4, 6, 8),
    ),
    Template(
        "五律・仄起首句入韻",
        "五律",
        (WU_A, WU_B, WU_C, WU_A, WU_D, WU_B, WU_C, WU_A),
        (1, 2, 4, 6, 8),
    ),
    Template(
        "五律・仄起首句不入韻",
        "五律",
        (WU_D, WU_B, WU_C, WU_A, WU_D, WU_B, WU_C, WU_A),
        (2, 4, 6, 8),
    ),
)

FORMS = ("七絕", "五絕", "七律", "五律")
FORM_SHAPE = {"七絕": (4, 7), "五絕": (4, 5), "七律": (8, 7), "五律": (8, 5)}

# 特拗（鯉魚翻波）：仄收句「平平平仄仄」可作「平平仄平仄」，七言同理。
# 這不是出律，是近體詩的正規變格，唐人律詩第七句尤其常見——
# 杜甫「正是江南好風景」、楊炯「寧為百夫長」皆是。
TE_AO_VARIANT = {WU_C: "*P*PZ", QI_C: "*Z*P*PZ"}


def te_ao_variant(pattern: str) -> str | None:
    return TE_AO_VARIANT.get(pattern)


def templates_for(form: str) -> tuple[Template, ...]:
    return tuple(t for t in TEMPLATES if t.form == form)


def by_name(name: str) -> Template | None:
    return next((t for t in TEMPLATES if t.name == name), None)


def infer_form(lines: list[str]) -> str | None:
    """由句數與字數推斷體裁；不合任何一式回傳 None。"""
    if len({len(line) for line in lines}) != 1:
        return None
    shape = (len(lines), len(lines[0]))
    return next((form for form, s in FORM_SHAPE.items() if s == shape), None)
