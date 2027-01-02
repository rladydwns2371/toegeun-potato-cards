"""승인 기록과 Muse 전달 패키지 (D-34). API·토큰은 쓰지 않는다.
    python render/approve.py approve <id> [--tag 태그] [--note 메모] [--rule]
        → approvals.md에 승인 기록 + muse/<id>/ 폴더에 카드 이미지, 캡션, MUSE.md
    python render/approve.py reject <id> --tag 태그 [--note 메모] [--rule]
    python render/approve.py feedback <id> 내용... [--tag 태그] [--rule]
게시는 Muse가 한다. 사람은 muse/<id>/ 폴더를 휴대폰으로 옮겨 MUSE.md를 Muse에게 준다."""
from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
MUSE = ROOT / "muse"
APPROVALS = ROOT / "approvals.md"


def report_status(post_id: str) -> str:
    rep = OUT / post_id / "report.md"
    if not rep.exists():
        return "렌더 안 됨"
    return "통과" if "**통과**" in rep.read_text(encoding="utf-8") else "확인 필요"


def draft_meta(post_id: str) -> dict:
    text = (ROOT / "drafts" / f"{post_id}.md").read_text(encoding="utf-8")
    meta = {}
    for line in text.split("---")[1].splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta


def approval_of(post_id: str):
    if not APPROVALS.exists():
        return None
    last = None
    for line in APPROVALS.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) >= 3 and cells[1] == post_id:
            last = cells[2]
    return last


def log_approval(post_id: str, verdict: str, tag: str, note: str, rule: bool):
    if not APPROVALS.exists():
        APPROVALS.write_text(
            "# 승인 기록 (D-09)\n\n| 시각 | id | 판정 | 이유 태그 | 메모 | 규칙화 |\n|---|---|---|---|---|---|\n",
            encoding="utf-8")
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with APPROVALS.open("a", encoding="utf-8") as f:
        f.write(f"| {now} | {post_id} | {verdict} | {tag} | {note} | {'예' if rule else '아니오'} |\n")


def build_package(post_id: str) -> Path:
    """muse/<id>/: 카드 jpg 순서대로 + caption.txt + alt.txt + MUSE.md(Muse에게 그대로 주는 지시서)."""
    src, dst = OUT / post_id, MUSE / post_id
    dst.mkdir(parents=True, exist_ok=True)
    cards = sorted(src.glob("card_*.jpg"))
    for f in cards:
        shutil.copy2(f, dst / f.name)
    caption = (src / "caption.txt").read_text(encoding="utf-8").strip()
    alt = (src / "alt.txt").read_text(encoding="utf-8").strip() if (src / "alt.txt").exists() else ""
    for name, text in (("caption.txt", caption), ("alt.txt", alt)):
        (dst / name).write_text(text + "\n", encoding="utf-8")
    when = draft_meta(post_id).get("publish_at", "")
    (dst / "MUSE.md").write_text(f"""# 퇴근감자 게시 요청: {post_id}

Muse, @toegeun.potato 계정에 아래 그대로 캐러셀 게시물 1개를 올려 줘.

- 이미지 {len(cards)}장, 이 순서 그대로: {', '.join(f.name for f in cards)}
- 게시 시각: {when or '바로'} (KST). 시각이 지났으면 바로 올려 줘.
- 캡션은 아래 전문을 한 글자도 바꾸지 말고 그대로. 해시태그 추가·삭제, 이모지 추가 금지.
- 대체 텍스트(1번 이미지): {alt or '없음'}
- 위치, 음악, 공동 작업자, 제품 태그는 넣지 않아.
- 올린 뒤 게시물 링크를 알려 줘. 올리지 못했으면 이유를 그대로 알려 줘.

## 캡션
{caption}
""", encoding="utf-8")
    return dst


def cmd_approve(a):
    status = report_status(a.id)
    if status != "통과":
        sys.exit(f"{a.id}: 렌더 상태가 '{status}'입니다. 원고를 고치고 다시 렌더한 뒤 승인하세요.")
    log_approval(a.id, "승인", a.tag or "-", a.note or "", a.rule)
    dst = build_package(a.id)
    print(f"승인 기록 완료. Muse 전달 폴더: {dst}")
    print("  이 폴더를 휴대폰으로 옮기고 MUSE.md 내용과 이미지를 Muse에게 주세요.")
    if hasattr(os, "startfile"):
        os.startfile(dst)


def cmd_reject(a):
    log_approval(a.id, "반려", a.tag, a.note or "", a.rule)
    print("반려 기록 완료. 다음 원고에 반영됩니다.")


def cmd_feedback(a):
    note = " ".join(a.note).replace("|", "/").replace("\n", " ").strip()
    if not note:
        sys.exit("피드백 내용을 적어 주세요.")
    log_approval(a.id, "피드백", a.tag or "-", note, a.rule)
    print(f"피드백 기록 완료{' (규칙으로 반영 요청)' if a.rule else ''}.")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("approve"); p.add_argument("id"); p.add_argument("--tag"); p.add_argument("--note"); p.add_argument("--rule", action="store_true"); p.set_defaults(fn=cmd_approve)
    p = sub.add_parser("reject"); p.add_argument("id"); p.add_argument("--tag", required=True); p.add_argument("--note"); p.add_argument("--rule", action="store_true"); p.set_defaults(fn=cmd_reject)
    p = sub.add_parser("feedback"); p.add_argument("id"); p.add_argument("note", nargs="+"); p.add_argument("--tag"); p.add_argument("--rule", action="store_true"); p.set_defaults(fn=cmd_feedback)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
