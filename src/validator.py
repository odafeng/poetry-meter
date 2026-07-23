"""格律驗證。每項規則一個獨立函式，回傳 list[Violation]。

平仄一律來自 src.rhyme_table 的查表結果，此處不做任何讀音推導。

多音字策略（規格）：某字若有平仄不同的讀音，而其中一種讀音可通過檢查，
記為 warning「多音字，請人工判斷」，不算 error；所有讀音皆違規才是 error。
韻表查無此字同樣只記 warning——沒有依據就不下斷語。
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Set as AbstractSet
from dataclasses import replace

from src.models import Tone, ValidationResult, Violation
from src.rhyme_table import lookup, possible_tones
from src.templates import Template, infer_form, te_ao_variant, templates_for

PATTERN_TONE: dict[str, Tone] = {"P": "平", "Z": "仄"}

# 平聲三十韻部，依韻書次序；近體詩押平韻，韻腳只在此範圍內。
LEVEL_GROUPS: tuple[str, ...] = (
    "上平一東", "上平二冬", "上平三江", "上平四支", "上平五微",
    "上平六魚", "上平七虞", "上平八齊", "上平九佳", "上平十灰",
    "上平十一真", "上平十二文", "上平十三元", "上平十四寒", "上平十五刪",
    "下平一先", "下平二蕭", "下平三肴", "下平四豪", "下平五歌",
    "下平六麻", "下平七陽", "下平八庚", "下平九青", "下平十蒸",
    "下平十一尤", "下平十二侵", "下平十三覃", "下平十四鹽", "下平十五咸",
)  # fmt: skip

# 鄰韻組。韻書中「十灰」「九佳」「十三元」本是各分半部與不同鄰韻相通，
# 此處無法半分，改以整個韻部相鄰處理——僅在 allow_neighbor_rhyme 時放行，
# 故偏寬鬆的方向是安全的。
NEIGHBOR_SETS: tuple[tuple[str, ...], ...] = (
    ("上平一東", "上平二冬"),
    ("上平三江", "下平七陽"),
    ("上平四支", "上平五微", "上平八齊", "上平十灰"),
    ("上平六魚", "上平七虞"),
    ("上平九佳", "上平十灰"),
    ("上平十一真", "上平十二文", "上平十三元"),
    ("上平十三元", "上平十四寒", "上平十五刪", "下平一先"),
    ("下平二蕭", "下平三肴", "下平四豪"),
    ("下平八庚", "下平九青", "下平十蒸"),
    ("下平十三覃", "下平十四鹽", "下平十五咸"),
)


def _build_neighbors() -> dict[str, frozenset[str]]:
    table: dict[str, set[str]] = {g: {g} for g in LEVEL_GROUPS}
    for group in NEIGHBOR_SETS:
        for name in group:
            table[name].update(group)
    return {k: frozenset(v) for k, v in table.items()}


NEIGHBORS = _build_neighbors()


def _even_indices(width: int) -> range:
    """二四六位的 0-indexed 位置。"""
    return range(1, width, 2)


def _definite_tone(char: str) -> Tone | None:
    """只有一種平仄時回傳該平仄，否則 None（多音或查無此字）。"""
    tones = possible_tones(char)
    return next(iter(tones)) if len(tones) == 1 else None


def _judge(line_no: int, pos: int, char: str, required: Tone, rule: str) -> Violation | None:
    """單一位置的平仄裁決，含多音字與查無此字的處理。"""
    tones = possible_tones(char)
    if not tones:
        return Violation(
            line_no, pos, "查無此字", f"「{char}」韻表查無此字，無法判定平仄", "warning"
        )
    if required not in tones:
        actual = "／".join(sorted(tones))
        return Violation(line_no, pos, rule, f"「{char}」應為{required}聲，實為{actual}聲", "error")
    if len(tones) > 1:
        groups = "／".join(f"{r.tone}{r.rhyme_group}" for r in lookup(char))
        return Violation(line_no, pos, rule, f"「{char}」多音字（{groups}），請人工判斷", "warning")
    return None


def check_line_pattern(lines: list[str], template: Template) -> list[Violation]:
    """逐字對照模板，'*' 位置跳過。

    偶數位交由 check_even_positions 負責，以免同一個字被回報兩次；模板已把
    一三五標為 '*'，故此處實際檢查的是句腳的平仄——它決定該句押韻或白腳。
    """
    violations = []
    for line_no, (line, pattern) in enumerate(zip(lines, template.lines, strict=True), 1):
        for index, (char, mark) in enumerate(zip(line, pattern, strict=True)):
            if mark == "*" or index % 2 == 1:
                continue
            found = _judge(line_no, index + 1, char, PATTERN_TONE[mark], "句腳平仄")
            if found:
                violations.append(found)
    return violations


def check_even_positions(lines: list[str], template: Template) -> list[Violation]:
    """二四六分明：偶數位必須與模板相符。"""
    violations = []
    for line_no, (line, pattern) in enumerate(zip(lines, template.lines, strict=True), 1):
        for index in _even_indices(len(pattern)):
            found = _judge(
                line_no, index + 1, line[index], PATTERN_TONE[pattern[index]], "二四六分明"
            )
            if found:
                violations.append(found)
    return violations


def resolve_variants(lines: list[str], template: Template) -> tuple[Template, set[tuple[int, int]]]:
    """把採用特拗句式的句子換成其變格模板。

    回傳 (替換後的模板, 豁免位置)。豁免是必要的：特拗把五言第四字／七言第六字
    由仄改平，那正是判對粘的位置，只換模板會留下兩個假錯誤。
    """
    patterns = list(template.lines)
    exempt: set[tuple[int, int]] = set()
    for i, (line, pattern) in enumerate(zip(lines, patterns, strict=True)):
        variant = te_ao_variant(pattern)
        if variant is None:
            continue
        swap = len(line) - 2  # 特拗所在位置（0-indexed）
        if "平" in possible_tones(line[swap]) and "仄" in possible_tones(line[swap - 1]):
            patterns[i] = variant
            exempt.add((i, swap))
    return replace(template, lines=tuple(patterns)), exempt


def check_dui(
    lines: list[str], exempt: AbstractSet[tuple[int, int]] = frozenset()
) -> list[Violation]:
    """對：同聯出句與對句的二四六位平仄相反。特拗位置豁免。"""
    violations = []
    for i in range(0, len(lines) - 1, 2):
        for index in _even_indices(len(lines[i])):
            if (i, index) in exempt or (i + 1, index) in exempt:
                continue
            out, pair = _definite_tone(lines[i][index]), _definite_tone(lines[i + 1][index])
            if out is None or pair is None:
                continue  # 多音字兩可，無從斷定失對
            if out == pair:
                violations.append(
                    Violation(
                        i + 2,
                        index + 1,
                        "失對",
                        f"與第{i + 1}句第{index + 1}字同為{out}聲，同聯出對句此位應相反",
                        "error",
                    )
                )
    return violations


def check_nian(
    lines: list[str], exempt: AbstractSet[tuple[int, int]] = frozenset()
) -> list[Violation]:
    """粘：下聯出句與上聯對句的二四六位平仄相同。特拗位置豁免。"""
    violations = []
    for i in range(2, len(lines), 2):
        for index in _even_indices(len(lines[i])):
            if (i, index) in exempt or (i - 1, index) in exempt:
                continue
            prev, cur = _definite_tone(lines[i - 1][index]), _definite_tone(lines[i][index])
            if prev is None or cur is None:
                continue
            if prev != cur:
                violations.append(
                    Violation(
                        i + 1,
                        index + 1,
                        "失粘",
                        f"應與第{i}句第{index + 1}字同為{prev}聲，實為{cur}聲",
                        "error",
                    )
                )
    return violations


def resolve_rhyme_group(
    lines: list[str], template: Template, allow_neighbor_rhyme: bool = False
) -> str | None:
    """求所有韻腳共通的平聲韻部；求不出回傳 None。"""
    candidates = [
        {r.rhyme_group for r in lookup(lines[n - 1][-1]) if r.tone == "平"}
        for n in template.rhyme_lines
    ]
    if not all(candidates):
        return None
    if allow_neighbor_rhyme:
        candidates = [{g for c in s for g in NEIGHBORS.get(c, {c})} for s in candidates]
    common = set.intersection(*candidates)
    return min(common, key=LEVEL_GROUPS.index) if common else None


def check_rhyme(
    lines: list[str], template: Template, allow_neighbor_rhyme: bool = False
) -> list[Violation]:
    """韻腳須為平聲且同韻部；鄰韻通押由 allow_neighbor_rhyme 控制。"""
    violations = []
    feet = [(n, lines[n - 1][-1]) for n in template.rhyme_lines]
    for line_no, char in feet:
        if not lookup(char):
            violations.append(
                Violation(
                    line_no, len(lines[line_no - 1]), "韻腳", f"「{char}」韻表查無此字", "warning"
                )
            )
        elif not any(r.tone == "平" for r in lookup(char)):
            groups = "／".join(r.rhyme_group for r in lookup(char))
            violations.append(
                Violation(
                    line_no,
                    len(lines[line_no - 1]),
                    "韻腳非平聲",
                    f"「{char}」為仄聲（{groups}），近體詩押平聲韻",
                    "error",
                )
            )
    if violations:
        return violations

    if resolve_rhyme_group(lines, template, allow_neighbor_rhyme):
        if allow_neighbor_rhyme and not resolve_rhyme_group(lines, template, False):
            violations.append(
                Violation(
                    feet[-1][0], None, "鄰韻通押", "韻腳非同一韻部，已依設定放寬為鄰韻", "warning"
                )
            )
        return violations

    # 找不出共通韻部：以多數決指出出韻的是哪幾句
    per_line = {n: {r.rhyme_group for r in lookup(c) if r.tone == "平"} for n, c in feet}
    tally = Counter(g for groups in per_line.values() for g in groups)
    main = min((g for g, n in tally.items() if n == max(tally.values())), key=LEVEL_GROUPS.index)
    for line_no, char in feet:
        if main not in per_line[line_no]:
            actual = "／".join(sorted(per_line[line_no], key=LEVEL_GROUPS.index))
            violations.append(
                Violation(
                    line_no,
                    len(lines[line_no - 1]),
                    "出韻",
                    f"「{char}」屬{actual}，與其餘韻腳的{main}不同韻部",
                    "error",
                )
            )
    return violations


def check_gu_ping(lines: list[str], template: Template) -> list[Violation]:
    """孤平：平收句中除韻腳外僅一平聲。

    只適用於模板倒數第二字為仄的平收句（五言「平平仄仄平」、七言
    「仄仄平平仄仄平」）。「仄仄仄平平」一類末二字皆平，不在此列。
    """
    violations = []
    for line_no, (line, pattern) in enumerate(zip(lines, template.lines, strict=True), 1):
        if not pattern.endswith("ZP"):
            continue
        body = line[:-1]
        must = sum(1 for c in body if possible_tones(c) == {"平"})
        may = sum(1 for c in body if "平" in possible_tones(c))
        if may <= 1:
            violations.append(
                Violation(
                    line_no, None, "孤平", f"平收句中除韻腳外僅「{line[:-1]}」一平聲", "error"
                )
            )
        elif must <= 1:
            violations.append(
                Violation(line_no, None, "孤平", "扣除多音字後可能犯孤平，請人工判斷", "warning")
            )
    return violations


def check_three_level_ending(lines: list[str], template: Template | None = None) -> list[Violation]:
    """三平尾（error）與三仄尾（warning）。給了模板才能排除句腳不可能的那一種。"""
    violations = []
    endings = [p[-1] for p in template.lines] if template else [None] * len(lines)
    for line_no, (line, ending) in enumerate(zip(lines, endings, strict=True), 1):
        tail = line[-3:]
        tones = [possible_tones(c) for c in tail]
        if not all(tones):
            continue  # 有字查不到，不臆測
        # 平收句的末字必為平，不可能三仄尾；仄收句反之。不先排除，
        # 多音的韻腳（如「鮮」平／仄兩讀）會被誤報成三仄尾。
        if ending == "P":
            tones[-1] = {"平"}
        elif ending == "Z":
            tones[-1] = {"仄"}
        if all(t == {"平"} for t in tones):
            violations.append(
                Violation(line_no, None, "三平尾", f"末三字「{tail}」全為平聲", "error")
            )
        elif all("平" in t for t in tones):
            violations.append(
                Violation(
                    line_no, None, "三平尾", f"末三字「{tail}」含多音字，可能構成三平尾", "warning"
                )
            )
        elif all(t == {"仄"} for t in tones):
            violations.append(
                Violation(line_no, None, "三仄尾", f"末三字「{tail}」全為仄聲", "warning")
            )
        elif all("仄" in t for t in tones):
            # 三仄尾本就只是警告，多音字造成的不確定性同樣以警告表達
            violations.append(
                Violation(
                    line_no, None, "三仄尾", f"末三字「{tail}」含多音字，可能構成三仄尾", "warning"
                )
            )
    return violations


# 對仗用的封閉語義類。刻意取窄：只收身分明確的字。
# 「一」（一行白鷺／一至於此）、「上」（上聯／更上一層樓）、「中」、「金」、「烏」
# 等多義字一律不收——靜態表分不出它此處是數目、方位還是動詞，寧可不表態。
SEMANTIC_CLASSES: dict[str, str] = {
    **dict.fromkeys("三四五六七八九十百千萬雙", "數目"),
    **dict.fromkeys("紅綠青黃紫朱丹碧翠緋赭黛", "顏色"),
    **dict.fromkeys("東西南北", "方位"),
}


def check_parallelism(lines: list[str], template: Template) -> list[Violation]:
    """對仗：律詩的頷聯、頸聯須對仗。只查同字相對與封閉語義類。

    刻意不查詞性與語義類別是否相同。「感時花濺淚／恨別鳥驚心」中，花屬草木、
    鳥屬鳥獸，類別不同卻是千古名對——傳統本就分工對與寬對，鄰類相對亦可。
    詞性才是硬約束，但文言詞性流動（「春風又綠江南岸」的綠是動詞），
    靜態字典查不準。詳見 ADR 0004。
    """
    if not template.form.endswith("律"):
        return []  # 絕句不要求對仗
    violations = []
    for first, name in ((2, "頷聯"), (4, "頸聯")):
        out, pair = lines[first], lines[first + 1]
        for index, (a, b) in enumerate(zip(out, pair, strict=True)):
            if a == b:
                violations.append(
                    Violation(
                        first + 2,
                        index + 1,
                        "對仗",
                        f"{name}第{index + 1}字同為「{a}」，對仗忌同字相對",
                        "error",
                    )
                )
                continue
            ca, cb = SEMANTIC_CLASSES.get(a), SEMANTIC_CLASSES.get(b)
            if ca and cb and ca != cb:
                violations.append(
                    Violation(
                        first + 2,
                        index + 1,
                        "對仗",
                        f"{name}第{index + 1}字「{a}」屬{ca}、「{b}」屬{cb}，兩類相對不工",
                        "warning",
                    )
                )
    return violations


def check_repeated_chars(lines: list[str]) -> list[Violation]:
    """重複用字（warning）。近體詩篇幅短，同字複出通常宜避。"""
    positions: dict[str, list[tuple[int, int]]] = {}
    for line_no, line in enumerate(lines, 1):
        for index, char in enumerate(line, 1):
            positions.setdefault(char, []).append((line_no, index))
    violations = []
    for char, where in positions.items():
        if len(where) > 1:
            spots = "、".join(f"第{n}句第{p}字" for n, p in where)
            violations.append(
                Violation(
                    where[1][0], where[1][1], "重複用字", f"「{char}」出現於{spots}", "warning"
                )
            )
    return violations


def check_acrostic(lines: list[str], expected: str) -> list[Violation]:
    """藏頭：逐句比對首字。藏頭不符是硬錯誤，格律全對也不算通過。"""
    if len(expected) != len(lines):
        return [
            Violation(
                1,
                1,
                "藏頭不符",
                f"藏頭字數 {len(expected)} 與句數 {len(lines)} 不符",
                "error",
            )
        ]
    return [
        Violation(n, 1, "藏頭不符", f"首字應為「{want}」，實為「{line[0]}」", "error")
        for n, (line, want) in enumerate(zip(lines, expected, strict=True), 1)
        if line[0] != want
    ]


# 同一個字位可能同時觸發數條規則：韻腳為仄，則「句腳平仄」與「韻腳非平聲」都成立；
# 某位不合模板，則「失對」必然跟著成立。只保留資訊量最高的一條，其餘為衍生結果。
_RULE_PRIORITY = ("韻腳非平聲", "出韻", "韻腳", "二四六分明", "句腳平仄", "失對", "失粘")


def _dedupe(violations: list[Violation]) -> list[Violation]:
    """同一字位只留資訊量最高的一條，但失對／失粘的診斷併入其 detail。

    失粘是結構性的病名，「應為平聲」才說得出要改什麼——兩者都留著會重複刷屏，
    只留其一又各自缺一半，所以合併。
    """
    best: dict[tuple[int, int], Violation] = {}
    kept: list[Violation] = []
    merged: dict[tuple[int, int], list[str]] = {}
    for v in violations:
        if v.rule not in _RULE_PRIORITY or v.char_pos is None:
            kept.append(v)
            continue
        key = (v.line_no, v.char_pos)
        if v.rule in ("失對", "失粘"):
            merged.setdefault(key, []).append(v.rule)
        current = best.get(key)
        if current is None or _RULE_PRIORITY.index(v.rule) < _RULE_PRIORITY.index(current.rule):
            best[key] = v
    for key, names in merged.items():
        chosen = best[key]
        if chosen.rule not in names:
            chosen.detail += "；同時" + "、".join(dict.fromkeys(names))
    return kept + list(best.values())


def validate_against(
    lines: list[str],
    template: Template,
    *,
    acrostic: str | None = None,
    allow_neighbor_rhyme: bool = False,
) -> ValidationResult:
    effective, exempt = resolve_variants(lines, template)
    violations = [
        *check_line_pattern(lines, effective),
        *check_even_positions(lines, effective),
        *check_dui(lines, exempt),
        *check_nian(lines, exempt),
        *check_rhyme(lines, effective, allow_neighbor_rhyme),
        *check_gu_ping(lines, effective),
        *check_three_level_ending(lines, effective),
        *check_parallelism(lines, effective),
        *check_repeated_chars(lines),
    ]
    if acrostic:
        violations += check_acrostic(lines, acrostic)
    violations = _dedupe(violations)
    violations.sort(key=lambda v: (v.line_no, v.char_pos or 0))
    return ValidationResult(
        matched_template=template,
        rhyme_group=resolve_rhyme_group(lines, template, allow_neighbor_rhyme),
        violations=violations,
    )


def validate(
    lines: list[str],
    *,
    form: str | None = None,
    template_name: str | None = None,
    acrostic: str | None = None,
    allow_neighbor_rhyme: bool = False,
) -> ValidationResult:
    """驗證一首詩。未指定模板時，逐一試該體裁所有模板，取違規最少者。"""
    form = form or infer_form(lines)
    if form is None:
        detail = f"共 {len(lines)} 句，字數 {sorted({len(x) for x in lines})}，不合五七言絕句律詩"
        return ValidationResult(None, None, [Violation(1, None, "體裁不明", detail, "error")])

    candidates = templates_for(form)
    if template_name:
        candidates = tuple(t for t in candidates if t.name == template_name)
        if not candidates:
            return ValidationResult(
                None, None, [Violation(1, None, "模板不存在", f"查無「{template_name}」", "error")]
            )

    # 押韻位置是結構事實而非風格選擇：某句末字若無平聲讀音，該句就不可能是韻腳，
    # 要求它押韻的模板應先排除。否則「首句入韻」式會被硬套上，把白腳誤報成韻腳非平聲，
    # 掩蓋掉真正的出韻。全數被排除時（如整首押仄韻）維持原候選，讓錯誤照實浮現。
    plausible = tuple(
        t
        for t in candidates
        if all(any(r.tone == "平" for r in lookup(lines[n - 1][-1])) for n in t.rhyme_lines)
    )
    candidates = plausible or candidates

    results = [
        validate_against(lines, t, acrostic=acrostic, allow_neighbor_rhyme=allow_neighbor_rhyme)
        for t in candidates
    ]
    return min(results, key=lambda r: (len(r.errors), len(r.violations)))
