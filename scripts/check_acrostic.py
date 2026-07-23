"""藏頭詩可行性預檢 CLI。

    python scripts/check_acrostic.py --form 七絕 生日快樂

未指定 --form 時，檢查全部四種體裁並列出所有相容格式。
可行回 exit code 0，不可行回 1。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# ruff 認為此檢查多餘（target 已是 py311），但本檔會被任意 python3 呼叫：
# 這支 skill 不走虛擬環境，macOS 內建的 3.9 會在 zip(strict=) 噴難懂的 TypeError。
if sys.version_info < (3, 11):  # noqa: UP036
    raise SystemExit(f"需要 Python 3.11 以上，目前 {sys.version.split()[0]}（{sys.executable}）")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.acrostic import (  # noqa: E402
    check_acrostic_feasibility,
    describe_chars,
    incompatibility_report,
)
from src.templates import FORM_SHAPE, FORMS  # noqa: E402


def render(acrostic: str, forms: tuple[str, ...]) -> tuple[str, bool]:
    out = [f"藏頭：{acrostic}"]
    sized = [f for f in forms if FORM_SHAPE[f][0] == len(acrostic)]
    need = "／".join(str(FORM_SHAPE[f][0]) for f in forms)
    out.append(f"字數：{len(acrostic)} / 需求：{need} {'✓' if sized else '✗'}")
    out.append("")
    out += describe_chars(acrostic)
    out.append("")

    results = [check_acrostic_feasibility(acrostic, f) for f in forms]
    feasible = [r for r in results if r.is_feasible]

    out.append("相容格式：")
    for form in forms:
        entries = incompatibility_report(acrostic, form)
        if len(acrostic) != FORM_SHAPE[form][0]:
            out.append(f"  ✗ {form}四式（{entries[0][1]}）")
            continue
        for name, reason in entries:
            out.append(f"  ✓ {name}" if not reason else f"  ✗ {name}（{reason}）")

    out.append("")
    if feasible:
        best = min(feasible, key=lambda r: FORMS.index(r.form))
        out.append(
            f"建議：使用{best.form}，共 {len(best.compatible_templates)} 式可用；首字位置寬鬆。"
        )
    else:
        blocked = next(r for r in results if r.suggestion)
        out.append(f"建議：{blocked.suggestion}")
    return "\n".join(out), bool(feasible)


def main() -> int:
    parser = argparse.ArgumentParser(description="藏頭詩可行性預檢")
    parser.add_argument("acrostic", help="藏頭字")
    parser.add_argument("--form", choices=FORMS, help="體裁；未指定時檢查全部四種")
    args = parser.parse_args()

    forms = (args.form,) if args.form else FORMS
    text, feasible = render(args.acrostic, forms)
    print(text)
    return 0 if feasible else 1


if __name__ == "__main__":
    raise SystemExit(main())
