"""승인 대기 원고를 하나씩 보여 주고 키 하나로 승인·반려한다 (승인.bat 더블클릭).
    Enter = 승인 (Muse 전달 폴더 생성)   n = 반려 (이유 입력)   s = 건너뛰기
    python render/review.py [id ...]   id를 주면 그 원고만."""
from __future__ import annotations

import argparse
import os
import sys

from approve import OUT, ROOT, approval_of, cmd_approve, log_approval, report_status

HUMAN_CHECKS = [
    "[R-01] 표지가 실제 업무 장면인가",
    "[R-02] 로고·화면이 공식 로고, 실제 사용 화면인가 (도구 글)",
    "[R-06] 감자가 설명자가 아니라 짜증 내는 직장인인가",
    "[R-13] 표지가 궁금하고, 숫자·장면으로 구체적이고, 두 번째 장을 넘기게 하는가",
    "[R-14] 무료 한도를 실제 사용량으로 썼고 환산 근거가 공식 자료인가 (도구·혜택 글)",
    "[R-09] 실명, 실제 회사 자료, 지어낸 실제 수치가 없는가",
]

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")


def pending() -> list[str]:
    ids = []
    for d in sorted((ROOT / "drafts").glob("*.md")):
        pid = d.stem
        if approval_of(pid) is None and not (OUT / pid / "posted.json").exists():
            ids.append(pid)
    return ids


def main():
    ids = sys.argv[1:] or pending()
    if not ids:
        print("승인 대기 원고가 없습니다.")
        return
    for pid in ids:
        status = report_status(pid)
        print(f"\n=== {pid}  (렌더: {status})")
        if status != "통과":
            print("  검사를 통과하지 못해 건너뜁니다. 원고를 고친 뒤 다시 렌더하세요.")
            continue
        prev = OUT / pid / "preview.png"
        if prev.exists():
            os.startfile(prev)
        print("  사람 체크 (R-10, 하나라도 아니면 n):")
        for q in HUMAN_CHECKS:
            print("   -", q)
        ans = input("  Enter=모두 예, 승인 / n=반려 / s=건너뛰기 > ").strip().lower()
        if ans in ("", "y"):
            note = input("  메모 (없으면 Enter) > ").strip()
            cmd_approve(argparse.Namespace(id=pid, tag="-", note=note, rule=False))
        elif ans == "n":
            reason = input("  반려 이유 (규칙 번호가 있으면 R-xx 포함) > ").strip() or "-"
            rule = input("  앞으로도 지킬 규칙인가요? (y/Enter) > ").strip().lower() == "y"
            log_approval(pid, "반려", "-", reason, rule)
            print("  반려 기록 완료. 다음 원고에 반영됩니다.")
        else:
            print("  건너뜀.")


if __name__ == "__main__":
    main()
