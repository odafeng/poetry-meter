"""Build data/pingshui.json and data/polyphonic.json from public sources.

Build-time only. Runtime code under src/ reads the emitted JSON and never
imports this module or opencc.

Sources are layered so the traditional-Chinese Wikisource text stays
authoritative and the supplementary table can only fill gaps it cannot
possibly corrupt:

  tier 詩韻  Wikisource《平水韻》main character lists  (authoritative)
  tier 詞韻  Wikisource《平水韻》【詞】 lines           (詞林正韻 extras)
  tier 補    han_poem_utils simplified table, admitted only when the
             simplified form's traditional equivalence class is homogeneous
  tier 異體  variant inheritance inside the accumulated table

The simplified table is never trusted blindly: OpenCC collapses 干→幹 and
斗→鬥 at the character level, which would silently move 幹 into 上平十四寒.
Every fill is gated on the whole equivalence class agreeing.

Usage:  uv run python scripts/build_rhyme_table.py
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from opencc import OpenCC

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"

USER_AGENT = "poetry-meter/0.1 (rhyme table builder; https://github.com/)"
WIKISOURCE_URL = (
    "https://zh.wikisource.org/w/api.php?action=query&prop=extracts"
    "&explaintext=1&titles=" + urllib.parse.quote("平水韻") + "&format=json&variant=zh-hant"
)
HAN_URL = (
    "https://raw.githubusercontent.com/ohyuseong825/han_poem_utils/HEAD/"
    + urllib.parse.quote("平水韵2.txt")
)

# Wikisource writes 上平聲一東; the rest of the project writes 上平一東.
CATEGORY_TONE = {"上平聲": "平", "下平聲": "平", "上聲": "仄", "去聲": "仄", "入聲": "仄"}
CATEGORY_SHORT = {
    "上平聲": "上平",
    "下平聲": "下平",
    "上聲": "上聲",
    "去聲": "去聲",
    "入聲": "入聲",
}
# han_poem_utils abbreviates the tone category differently.
HAN_CATEGORY = {"上平": "上平聲", "下平": "下平聲", "上": "上聲", "去": "去聲", "入": "入聲"}
EXPECTED_GROUP_COUNT = {"上平聲": 15, "下平聲": 15, "上聲": 29, "去聲": 30, "入聲": 17}
# Minimum share of an authoritative group's characters the supplement must also list.
MIN_GROUP_OVERLAP = 0.6

GROUP_HEADER = re.compile(r"^(上平聲|下平聲|上聲|去聲|入聲)([一二三四五六七八九十]+)(.)$")
ANNOTATION = re.compile(r"^【(.+?)】")
# 詞＝詞林正韻擴充字，辭＝辭賦用字。出現其他標記時建表會中止，以免又被靜默誤讀。
KNOWN_ANNOTATIONS = {"詞", "辭"}
HAN_LINE = re.compile(r"^(.)(上平|下平|上|去|入)(\d+)[\s　]+(.+)$")
CJK = re.compile(r"[一-鿿]")

# Hand-checked senses for high-frequency heteronyms whose 平/仄 split changes
# the meaning. Keyed by character then tone; validated against the built table
# so a wrong entry fails the build instead of shipping bad data.
CURATED_SENSES: dict[str, dict[str, str]] = {
    "中": {"平": "中間、之中", "仄": "射中、命中"},
    "重": {"平": "重複、再", "仄": "重量、沉重"},
    "從": {"平": "跟隨", "仄": "隨從、侍從"},
    "為": {"平": "做、作為", "仄": "因為、為了"},
    "思": {"平": "思念（動詞）", "仄": "情思（名詞）"},
    "騎": {"平": "騎乘（動詞）", "仄": "坐騎、騎兵（名詞）"},
    "治": {"平": "治理（動詞）", "仄": "太平、治世（名詞）"},
    "長": {"平": "長短、長久", "仄": "生長、年長、首領"},
    "行": {"平": "行走；行列（音 háng）", "仄": "德行、品行"},
    "過": {"平": "經過（動詞）", "仄": "過失、過度"},
    "應": {"平": "應該", "仄": "回應、應答"},
    "當": {"平": "應當、面對", "仄": "適當、抵當"},
    "教": {"平": "使、令", "仄": "教導、教化"},
    "令": {"平": "使、讓", "仄": "命令、縣令"},
    "論": {"平": "討論（動詞）", "仄": "議論、論語（名詞）"},
    "分": {"平": "分開（動詞）", "仄": "本分、名分（名詞）"},
    "冠": {"平": "帽子（名詞）", "仄": "戴帽、冠軍（動詞）"},
    "相": {"平": "互相", "仄": "宰相、相貌"},
    "望": {"平": "遠望", "仄": "希望、名望"},
    "難": {"平": "困難", "仄": "災難、患難"},
    "觀": {"平": "觀看（動詞）", "仄": "道觀、樓觀（名詞）"},
    "傳": {"平": "傳遞（動詞）", "仄": "傳記、驛傳（名詞）"},
    "王": {"平": "君王（名詞）", "仄": "稱王（動詞）"},
    "衣": {"平": "衣服（名詞）", "仄": "穿衣（動詞）"},
    "聞": {"平": "聽見", "仄": "名聲、聲聞"},
    "任": {"平": "擔任、任憑", "仄": "責任、任命"},
    "興": {"平": "興起（動詞）", "仄": "興致（名詞）"},
    "藏": {"平": "收藏（動詞）", "仄": "寶藏（名詞）"},
    "調": {"平": "調和", "仄": "調子、聲調"},
    "供": {"平": "供給", "仄": "供養、口供"},
    "更": {"平": "更改、經歷", "仄": "更加、五更"},
    "勝": {"平": "承受、禁得起", "仄": "勝利、優美"},
    "醒": {"平": "酒醒", "仄": "醒悟"},
    "燕": {"平": "燕國（地名）", "仄": "燕子；宴飲"},
    "華": {"平": "華美、光華", "仄": "華山（山名）"},
    "和": {"平": "和平、和諧", "仄": "唱和、應和"},
    "看": {"平": "看（詩中多讀平）", "仄": "看視"},
    "禁": {"平": "禁受、承受", "仄": "禁止、宮禁"},
    "扇": {"平": "搧動（動詞）", "仄": "扇子（名詞）"},
    "妻": {"平": "妻子（名詞）", "仄": "嫁女（動詞）"},
}


@dataclass(frozen=True)
class Group:
    """One of the 106 平水韻 rhyme groups."""

    name: str  # 上平一東
    category: str  # 上平聲
    ordinal: int  # 1-indexed within its category
    eye: str  # 韻目字, e.g. 東
    tone: str  # 平 / 仄
    index: int  # 0-105, canonical ordering


def fetch(url: str, cache: Path) -> str:
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    cache.parent.mkdir(parents=True, exist_ok=True)
    # Wikimedia rejects the stdlib default User-Agent.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as resp:  # noqa: S310
        text = resp.read().decode("utf-8")
    cache.write_text(text, encoding="utf-8")
    return text


def parse_wikisource(
    raw: str,
) -> tuple[list[Group], dict[str, set[str]], dict[str, dict[str, set[str]]]]:
    """Return (groups, 詩韻 char->groups, {marker: char->groups}).

    The page carries two kinds of annotated line, 【詞】 (105 of them) and
    【辭】 (6). Both are parsed generically by their marker: reading only the
    one you know about silently injects the *marker character itself* into
    every group it labels — that is how 辭 ended up claiming seven rhyme
    groups including 入聲二沃.
    """
    page = json.loads(raw)["query"]["pages"]
    extract = next(iter(page.values()))["extract"]

    groups: list[Group] = []
    shi: dict[str, set[str]] = defaultdict(set)
    annotated: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    seen_per_category: dict[str, int] = defaultdict(int)
    current: Group | None = None

    for line in (ln.strip() for ln in extract.splitlines()):
        if not line or line.startswith("=="):
            continue
        header = GROUP_HEADER.match(line)
        if header:
            category, _, eye = header.groups()
            seen_per_category[category] += 1
            current = Group(
                name=CATEGORY_SHORT[category] + header.group(2) + eye,
                category=category,
                ordinal=seen_per_category[category],
                eye=eye,
                tone=CATEGORY_TONE[category],
                index=len(groups),
            )
            groups.append(current)
        elif current is None:
            continue  # page title before the first header
        elif marker := ANNOTATION.match(line):
            for char in CJK.findall(line[marker.end() :]):
                annotated[marker.group(1)][char].add(current.name)
        else:
            for char in CJK.findall(line):
                shi[char].add(current.name)

    for category, expected in EXPECTED_GROUP_COUNT.items():
        got = seen_per_category[category]
        if got != expected:
            raise SystemExit(f"{category} 應有 {expected} 韻部，實得 {got}——來源格式已變動")
    unexpected = set(annotated) - KNOWN_ANNOTATIONS
    if unexpected:
        raise SystemExit(f"出現未知的標記 {unexpected}——請確認其含義後再決定是否收錄")
    return groups, dict(shi), {k: dict(v) for k, v in annotated.items()}


def parse_han(
    raw: str, groups: list[Group], shi: dict[str, set[str]], to_simplified: OpenCC
) -> dict[str, set[str]]:
    """Parse the simplified supplementary table, keyed to canonical group names.

    Groups are matched by (category, ordinal), not by name: the source spells
    韻目 in simplified form and uses variant 韻目 for two groups (筱 for 篠,
    儉 for 琰). Alignment is instead verified against the authoritative table's
    own character lists, which a reordering upstream could not survive —
    matching groups overlap 81-99%, mismatched ones would overlap near zero.
    """
    by_position = {(g.category, g.ordinal): g for g in groups}
    table: dict[str, set[str]] = defaultdict(set)
    per_group: dict[str, set[str]] = defaultdict(set)

    for line in (ln.strip() for ln in raw.splitlines()):
        matched = HAN_LINE.match(line)
        if not matched:
            continue  # 其它僻字 trailer lines carry no rhyme group
        eye, category, ordinal, chars = matched.groups()
        group = by_position.get((HAN_CATEGORY[category], int(ordinal)))
        if group is None:
            raise SystemExit(f"補充表出現未知韻部：{category}{ordinal}{eye}")
        for char in CJK.findall(chars):
            table[char].add(group.name)
            per_group[group.name].add(char)

    authoritative: dict[str, set[str]] = defaultdict(set)
    for char, names in shi.items():
        for name in names:
            authoritative[name].add(to_simplified.convert(char))
    for name, expected in authoritative.items():
        overlap = len(expected & per_group[name]) / len(expected)
        if overlap < MIN_GROUP_OVERLAP:
            raise SystemExit(f"{name} 與補充表重疊僅 {overlap:.0%}——兩表已錯位，請檢查來源")
    return dict(table)


def variant_classes(to_simplified: OpenCC) -> dict[str, set[str]]:
    """Group traditional characters that share one simplified form.

    t2s(T1) == t2s(T2) is a usable variant detector: it puts 發/髮 and 乾/幹
    in one bucket, which is exactly the ambiguity the fill rules must refuse.
    """
    classes: dict[str, set[str]] = defaultdict(set)
    for codepoint in range(0x4E00, 0xA000):
        trad = chr(codepoint)
        simp = to_simplified.convert(trad)
        if len(simp) == 1:
            classes[simp].add(trad)
    return classes


def fill_from_supplement(
    table: dict[str, set[str]],
    supplement: dict[str, set[str]],
    classes: dict[str, set[str]],
    to_simplified: OpenCC,
) -> dict[str, set[str]]:
    """Admit supplementary readings only where the equivalence class agrees.

    Accepted when no member of the class is in the table yet — nothing can be
    contradicted, and 爐/炉 or 跡/蹟/迹 all genuinely share one group — or when
    every member already present carries exactly the groups the supplement
    claims, making the rest plain variants of a character we already trust.

    Rejected when known members disagree: 干 sits in 上平十四寒 while 幹 sits in
    去聲十五翰, so the merged 簡體「干」may not seed either.

    Being slightly generous is the safe direction. An over-broad reading makes
    the validator report 多音字 (warning); a missing character makes it report
    韻表查無此字 (also warning). Same severity, but the first still yields a
    usable 平仄 and 韻部.
    """
    added: dict[str, set[str]] = defaultdict(set)
    for simp, claimed in supplement.items():
        candidates = classes.get(to_simplified.convert(simp), {simp})
        known = {char: table[char] for char in candidates if char in table}
        if not known:
            for char in candidates:
                added[char] |= claimed
            continue
        distinct = {frozenset(groups) for groups in known.values()}
        if len(distinct) == 1 and set(next(iter(distinct))) == claimed:
            for char in candidates - set(known):
                added[char] |= claimed
            continue
        # Known members disagree, but what they all agree on is still safe.
        # 采: 採 sits in 上聲十賄+去聲十一隊, 寀 only in 上聲十賄 — the shared
        # 上聲十賄 is sound. 干: 干 in 上平十四寒 vs 幹 in 去聲十五翰 share
        # nothing, so the class stays rejected.
        agreed = set.intersection(*(set(g) for g in known.values()))
        if agreed and agreed <= claimed:
            for char in candidates - set(known):
                added[char] |= agreed
    return dict(added)


def inherit_variants(
    table: dict[str, set[str]], classes: dict[str, set[str]]
) -> dict[str, set[str]]:
    """Give an unlisted character the groups of its variants, when unanimous."""
    added: dict[str, set[str]] = {}
    for peers in classes.values():
        missing = [char for char in peers if char not in table]
        if not missing:
            continue
        distinct = {frozenset(table[char]) for char in peers if char in table}
        if len(distinct) == 1:
            for char in missing:
                added[char] = set(next(iter(distinct)))
    return added


def build() -> None:
    to_simplified = OpenCC("t2s")

    groups, shi, annotated = parse_wikisource(
        fetch(WIKISOURCE_URL, RAW / "wikisource_pingshui.json")
    )
    han = parse_han(fetch(HAN_URL, RAW / "han_poem_utils_pingshui.txt"), groups, shi, to_simplified)
    classes = variant_classes(to_simplified)

    by_name = {g.name: g for g in groups}
    source_of: dict[tuple[str, str], str] = {}
    table: dict[str, set[str]] = defaultdict(set)

    def absorb(contribution: dict[str, set[str]], label: str) -> None:
        for char, names in contribution.items():
            for name in names:
                source_of.setdefault((char, name), label)
                table[char].add(name)

    absorb(shi, "詩韻")
    for marker in sorted(annotated):
        absorb(annotated[marker], f"{marker}韻")
    # 韻目字依定義即該韻部的代表字，不是推測。維基文庫的下平一先字表從
    # 「前千阡箋」起，漏掉了「先」本身，害得「先」在表中只剩去聲十七霰。
    absorb({g.eye: {g.name} for g in groups}, "韻目")
    absorb(fill_from_supplement(dict(table), han, classes, to_simplified), "補")
    absorb(inherit_variants(dict(table), classes), "異體")

    single: dict[str, dict[str, object]] = {}
    poly: dict[str, list[dict[str, object]]] = {}
    for char, names in table.items():
        readings = []
        for name in sorted(names, key=lambda n: by_name[n].index):
            group = by_name[name]
            reading: dict[str, object] = {"tone": group.tone, "rhyme_group": name}
            if group.category == "入聲":
                reading["is_entering"] = True
            reading["source"] = source_of[(char, name)]
            readings.append(reading)
        tones = {r["tone"] for r in readings}
        for reading in readings:
            sense = CURATED_SENSES.get(char, {}).get(str(reading["tone"]))
            if sense and len(tones) > 1:
                reading["sense"] = sense
        if len(readings) == 1:
            single[char] = readings[0]
        else:
            poly[char] = readings

    for char, senses in CURATED_SENSES.items():
        readings = poly.get(char)
        if readings is None:
            raise SystemExit(f"CURATED_SENSES 的「{char}」在表中不是多音字，請修正")
        actual = {str(r["tone"]) for r in readings}
        if set(senses) != actual:
            raise SystemExit(f"CURATED_SENSES 的「{char}」標了 {set(senses)}，表中實為 {actual}")

    DATA.mkdir(exist_ok=True)
    for path, payload in ((DATA / "pingshui.json", single), (DATA / "polyphonic.json", poly)):
        # One character per line: small enough to read, and a rebuild produces a
        # reviewable diff instead of one enormous changed line.
        body = ",\n".join(
            f"{json.dumps(char, ensure_ascii=False)}:"
            f"{json.dumps(value, ensure_ascii=False, separators=(',', ':'))}"
            for char, value in sorted(payload.items())
        )
        path.write_text("{\n" + body + "\n}\n", encoding="utf-8")

    to_traditional = OpenCC("s2t")
    authoritative = set(shi).union(*annotated.values())
    # Filling by equivalence class also pulls in the simplified member of each
    # class (東 is known, so 东 rides along). Harmless for a traditional-only
    # workflow, but counted separately so the totals are not read as 詩韻 coverage.
    simplified_side = sum(
        1 for c in table if c not in authoritative and to_traditional.convert(c) != c
    )
    cross_tone = sum(1 for r in poly.values() if len({x["tone"] for x in r}) > 1)
    counts = defaultdict(int)
    for label in source_of.values():
        counts[label] += 1
    print(f"韻部 {len(groups)}  收字 {len(table)}  單音 {len(single)}  多音 {len(poly)}")
    print(f"其中維基文庫繁體底表 {len(authoritative)}，簡體形附帶收入 {simplified_side}")
    print(f"其中跨平仄的多音字 {cross_tone}")
    print("讀音來源：" + "  ".join(f"{k} {v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    build()
