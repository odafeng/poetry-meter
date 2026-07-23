"""近體詩格律檢查 CLI。

    python scripts/check_meter.py --form 七絕 --acrostic 生日快樂 "詩句一
    詩句二
    詩句三
    詩句四"

未給位置參數時從 stdin 讀取。有 error 回 exit code 1，僅 warning 或全通過回 0。
輸出為純文字違規清單，供 agent 直接讀取。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# ruff 認為此檢查多餘（target 已是 py311），但本檔會被任意 python3 呼叫：
# 這支 skill 不走虛擬環境，macOS 內建的 3.9 會在 zip(strict=) 噴難懂的 TypeError。
if sys.version_info < (3, 11):  # noqa: UP036
    raise SystemExit(f"需要 Python 3.11 以上，目前 {sys.version.split()[0]}（{sys.executable}）")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models import ValidationResult  # noqa: E402
from src.templates import FORMS  # noqa: E402
from src.validator import validate  # noqa: E402

PUNCTUATION = re.compile(r"[，。！？；、,.!?;:\s]+")


def parse_poem(text: str) -> list[str]:
    """把整首詩切成句。換行與標點都算句讀。"""
    return [line for line in PUNCTUATION.split(text.strip()) if line]


def render(result: ValidationResult, acrostic: str | None) -> str:
    out = []
    if result.matched_template:
        out.append(f"格式：{result.matched_template.name}")
    out.append(f"韻部：{result.rhyme_group or '無法判定'}")
    if acrostic:
        ok = not any(v.rule == "藏頭不符" for v in result.violations)
        out.append(f"藏頭：{acrostic} {'✓' if ok else '✗'}")
    out.append("")

    if not result.violations:
        out.append("全部通過")
        return "\n".join(out)

    for v in result.violations:
        where = f"第{v.line_no}句" + (f" 第{v.char_pos}字" if v.char_pos else "")
        out.append(f"[{v.severity.upper()}] {where}：{v.detail}")
    out.append("")
    out.append(f"總計：{len(result.errors)} error, {len(result.warnings)} warning")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="近體詩格律檢查")
    parser.add_argument("poem", nargs="?", help="詩句，換行或標點分隔；省略則從 stdin 讀取")
    parser.add_argument("--form", choices=FORMS, help="體裁；未指定時由句數字數推斷")
    parser.add_argument("--template", help="指定格式全名，例：七絕・仄起首句入韻")
    parser.add_argument("--acrostic", help="藏頭字")
    parser.add_argument("--allow-neighbor-rhyme", action="store_true", help="允許鄰韻通押")
    args = parser.parse_args()

    lines = parse_poem(args.poem if args.poem is not None else sys.stdin.read())
    if not lines:
        print("沒有讀到任何詩句", file=sys.stderr)
        return 2

    result = validate(
        lines,
        form=args.form,
        template_name=args.template,
        acrostic=args.acrostic,
        allow_neighbor_rhyme=args.allow_neighbor_rhyme,
    )
    print(render(result, args.acrostic))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
