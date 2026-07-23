"""藏頭詩可行性預檢。

藏頭字是不可變的錨點：先確認錨點與格律相容，再讓 Claude 生成，
才不會反覆改字仍然卡死。
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations

from src.models import Tone
from src.rhyme_table import lookup, possible_tones
from src.templates import FORM_SHAPE, FORMS, Template, templates_for

PATTERN_TONE: dict[str, Tone] = {"P": "平", "Z": "仄"}


@dataclass
class AcrosticFeasibility:
    acrostic: str
    form: str
    compatible_templates: list[str]
    blocking_chars: list[tuple[int, str, str]]  # (句序, 字, 原因)
    is_feasible: bool
    suggestion: str | None


def first_char_constraint(template: Template, line_index: int) -> tuple[Tone | None, str]:
    """該句首字的實際平仄要求。None 表示不論。

    模板把一三五標為不論，但孤平凌駕於不論之上：五言平收句（平平仄仄平）
    首字若用仄，全句成「仄平仄仄平」，除韻腳外僅一平聲，即犯孤平。
    七言首字之後尚有第三、五字可調節，故確實不論。
    """
    pattern = template.lines[line_index]
    if pattern[0] != "*":
        return PATTERN_TONE[pattern[0]], "模板固定"
    if len(pattern) == 5 and pattern.endswith("ZP"):
        return "平", "五言平收句首字用仄即犯孤平"
    return None, ""


def _conflicts(acrostic: str, template: Template) -> list[tuple[int, str, str]]:
    """該藏頭放進此模板時，首字平仄不相容的句子。"""
    found = []
    for index, char in enumerate(acrostic):
        required, reason = first_char_constraint(template, index)
        if required is None:
            continue
        tones = possible_tones(char)
        if not tones:
            found.append((index + 1, char, "韻表查無此字，無法判定"))
        elif required not in tones:
            # 多音字視為 wildcard：任一讀音合用即放行
            found.append(
                (
                    index + 1,
                    char,
                    f"需{required}聲，「{char}」為{'／'.join(sorted(tones))}聲；{reason}",
                )
            )
    return found


def _describe(char: str) -> str:
    readings = lookup(char)
    if not readings:
        return f"{char} 韻表查無此字"
    tones = {r.tone for r in readings}
    groups = "／".join(r.rhyme_group for r in readings)
    if len(readings) == 1:
        return f"{char} {readings[0].tone}聲（{groups}）"
    verdict = f"恆{next(iter(tones))}" if len(tones) == 1 else "平仄兩可"
    return f"{char} 多音字：{groups} → {verdict}"


def _reorder(acrostic: str, form: str) -> str | None:
    """找一個相容的排列。原順序通常有意義，故僅在不可行時提出。"""
    for order in permutations(range(len(acrostic))):
        if list(order) == sorted(order):
            continue
        shuffled = "".join(acrostic[i] for i in order)
        if any(not _conflicts(shuffled, t) for t in templates_for(form)):
            return shuffled
    return None


def _suggest(acrostic: str, form: str, blocking: list[tuple[int, str, str]]) -> str:
    """依序給出可行的補救方向。

    改體裁與改字序是不同代價的取捨——指定了五絕的使用者未必願意換成七絕，
    所以兩者都列出來，由使用者選，而不是替他決定。
    """
    options = []
    if form.startswith("五"):
        seven = form.replace("五", "七")
        if check_acrostic_feasibility(acrostic, seven).is_feasible:
            options.append(f"改用{seven}（七言首字為不論位，藏頭遠比五言寬鬆）")
    shuffled = _reorder(acrostic, form)
    if shuffled:
        options.append(f"維持{form}但調整藏頭字順序，例如「{shuffled}」")
    if not options:
        stuck = "、".join(f"第{n}句的「{c}」" for n, c, _ in blocking)
        options.append(f"替換同義字：{stuck} 需改為平聲字（如「樂」入聲仄 → 「歡」平聲）")
    return "；或".join(options) + "。"


def check_acrostic_feasibility(acrostic: str, form: str) -> AcrosticFeasibility:
    if form not in FORMS:
        raise ValueError(f"未知體裁「{form}」，應為 {'/'.join(FORMS)}")

    required_lines = FORM_SHAPE[form][0]
    if len(acrostic) != required_lines:
        return AcrosticFeasibility(
            acrostic=acrostic,
            form=form,
            compatible_templates=[],
            blocking_chars=[],
            is_feasible=False,
            suggestion=(
                f"{form}共{required_lines}句，藏頭需{required_lines}字，"
                f"目前{len(acrostic)}字。請增減藏頭字數，或改用"
                f"{'律詩' if len(acrostic) == 8 else '絕句'}。"
            ),
        )

    compatible, per_template = [], {}
    for template in templates_for(form):
        conflicts = _conflicts(acrostic, template)
        per_template[template.name] = conflicts
        if not conflicts:
            compatible.append(template.name)

    if compatible:
        return AcrosticFeasibility(acrostic, form, compatible, [], True, None)

    fewest = min(per_template.values(), key=len)
    return AcrosticFeasibility(
        acrostic=acrostic,
        form=form,
        compatible_templates=[],
        blocking_chars=fewest,
        is_feasible=False,
        suggestion=_suggest(acrostic, form, fewest),
    )


def incompatibility_report(acrostic: str, form: str) -> list[tuple[str, str]]:
    """每個模板的相容與否及理由，供 CLI 列出。空字串表示相容。"""
    required_lines = FORM_SHAPE[form][0]
    if len(acrostic) != required_lines:
        reason = f"{form}需{required_lines}字藏頭，實得{len(acrostic)}字"
        return [(t.name, reason) for t in templates_for(form)]
    report = []
    for template in templates_for(form):
        conflicts = _conflicts(acrostic, template)
        if conflicts:
            line_no, _, reason = conflicts[0]
            report.append((template.name, f"第{line_no}句首字{reason}"))
        else:
            report.append((template.name, ""))
    return report


def describe_chars(acrostic: str) -> list[str]:
    return [_describe(c) for c in acrostic]
