"""공개 전 민감정보 검사기. 표준 라이브러리만 쓴다.

    python scripts/public_guard.py                  스테이징 영역을 포함한 추적 파일 전체
    python scripts/public_guard.py --staged         이번 커밋에 들어갈 변경만 (pre-commit)
    python scripts/public_guard.py --range A..B     커밋별 파일·메시지·작성자 이메일 (PR)
    python scripts/public_guard.py --pre-push       git이 표준 입력으로 주는 push 대상 (pre-push)

--range는 중간 커밋에 넣었다가 지운 비밀도 찾는다. 공개 이력에는 그대로 남기 때문이다.
찾은 값은 출력하지 않고 위치와 종류만 알린다. 문제가 있으면 종료 코드 1.

이름·회사명처럼 패턴으로 못 잡는 단어는 `.private-terms`(git 제외, 한 줄에 하나)나
환경 변수 GUARD_PRIVATE_TERMS에 적는다. 이미지 속 글자는 검사하지 못하므로 사람이 본다.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

RULES = [
    ("비밀 키 블록", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")),
    ("GitHub 토큰", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("OpenAI·Anthropic 키", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("AWS 키", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API 키", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("Meta·Instagram 토큰", re.compile(r"\b(?:EAA|IGAA|IGQ)[A-Za-z0-9_-]{30,}")),
    ("Slack 토큰", re.compile(r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.")),
    ("주민등록번호 형식", re.compile(r"(?<!\d)\d{6}-[1-8]\d{6}(?!\d)")),
    ("휴대폰 번호", re.compile(r"(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)")),
    ("카드 번호 형식", re.compile(r"(?<!\d)\d{4}([- ])\d{4}\1\d{4}\1\d{4}(?!\d)")),
    ("개인 PC 경로", re.compile(r"(?:\b[A-Za-z]:[\\/]+Users[\\/]+|(?<![\w.])/(?:Users|home)/)[^\s<\\/]")),
]
ASSIGN = re.compile(
    r"(?i)(?:api[_-]?key|secret|token|passwd|password|비밀번호|토큰)[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9_\-/+.=]{16,})")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
EMAIL_OK = re.compile(r"(?i)^(?:no-?reply@.+|.+@users\.noreply\.github\.com|.+@example\.(?:com|org))$")

# 공개하지 않기로 한 운영 자료. 폴더 이름은 경로 어느 깊이에서든 막는다.
PRIVATE_DIRS = {"reports", "log", "logs", "muse", "_archive", "agentpeerchat"}
PRIVATE_FILES = [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
                 "approvals.md", "decisions.md", ".private-terms", ".orca-task-folder.json"]
PRIVATE_PATHS = ["research/results/", "assets/shots/", "assets/logos/", "assets/fonts/"]


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-c", "core.quotepath=off", *args],
                          input=data, stdout=subprocess.PIPE, check=True).stdout


def private_terms() -> list[str]:
    text = os.environ.get("GUARD_PRIVATE_TERMS", "")
    f = Path(git("rev-parse", "--show-toplevel").decode().strip()) / ".private-terms"
    if f.exists():
        text += "\n" + f.read_text(encoding="utf-8-sig")
    return [t.strip().casefold() for t in text.splitlines() if t.strip() and not t.startswith("#")]


def check_path(path: str) -> str | None:
    p = path.casefold()
    parts = p.split("/")
    if parts[-1] == ".env.example":
        return None
    if (PRIVATE_DIRS & set(parts[:-1]) or any(fnmatch.fnmatch(parts[-1], g) for g in PRIVATE_FILES)
            or any(d in "/" + p for d in ("/" + x for x in PRIVATE_PATHS))):
        return "비공개 자료 경로"
    return None


def check_text(text: str, terms: list[str]) -> list[tuple[int, str]]:
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        found += [(n, name) for name, rx in RULES if rx.search(line)]
        if any(re.search(r"\d", v) and re.search(r"[A-Za-z]", v) for v in ASSIGN.findall(line)):
            found.append((n, "비밀값 대입 의심"))
        if any(not EMAIL_OK.match(m) for m in EMAIL.findall(line)):
            found.append((n, "이메일 주소"))
        if any(t in line.casefold() for t in terms):
            found.append((n, "비공개 단어"))
    return found


def check_image(data: bytes) -> str | None:
    """JPEG·PNG의 메타데이터(촬영 위치, 작성자, 생성 프롬프트 등)를 찾는다."""
    if data.startswith(b"\xff\xd8"):
        i = 2
        while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] != 0xDA:
            size = int.from_bytes(data[i + 2:i + 4], "big")
            body = data[i + 4:i + 2 + size]
            if data[i + 1] == 0xFE or (data[i + 1] == 0xE1 and body.startswith((b"Exif", b"http"))):
                return "이미지 메타데이터"
            i += 2 + size
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        i = 8
        while i + 8 <= len(data):
            if data[i + 4:i + 8] in (b"eXIf", b"tEXt", b"zTXt", b"iTXt"):
                return "이미지 메타데이터"
            i += 12 + int.from_bytes(data[i:i + 4], "big")
        return None
    return "검사할 수 없는 바이너리 (JPG·PNG만 허용)"


def check_blob(path: str, data: bytes, terms: list[str]) -> list[tuple[int, str]]:
    found = [(0, r) for r in [check_path(path)] if r]
    if any(t in path.casefold() for t in terms):
        found.append((0, "비공개 단어 (파일 이름)"))
    if b"\0" in data or path.lower().endswith((".jpg", ".jpeg", ".png")):
        return found + [(0, r) for r in [check_image(data)] if r]
    return found + check_text(data.decode("utf-8", "replace"), terms)


def read_blobs(shas: list[str]) -> dict[str, bytes]:
    if not shas:
        return {}
    out, blobs, i = git("cat-file", "--batch", data="\n".join(shas).encode() + b"\n"), {}, 0
    while i < len(out):
        end = out.index(b"\n", i)
        sha, _, size = out[i:end].decode().split()
        blobs[sha] = out[end + 1:end + 1 + int(size)]
        i = end + 2 + int(size)
    return blobs


def raw_entries(out: bytes) -> list[tuple[str, str]]:
    """`git diff --raw -z` 결과에서 (blob, 경로). 삭제와 서브모듈은 뺀다."""
    t, entries = out.decode("utf-8", "surrogateescape").split("\0"), []
    for meta, path in zip(t[0::2], t[1::2]):
        _, mode, _, sha, _ = meta.split()
        if mode not in ("000000", "160000"):
            entries.append((sha, path))
    return entries


def from_index(staged: bool) -> list[tuple[str, str]]:
    if staged:
        return raw_entries(git("diff", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames"))
    rows = git("ls-files", "-s", "-z").decode("utf-8", "surrogateescape").split("\0")
    return [(r.split()[1], r.split("\t", 1)[1]) for r in rows if r and not r.startswith("160000")]


def from_commits(revs: list[str], terms: list[str]):
    entries, found = [], []
    for c in git("rev-list", *revs).decode().split():
        entries += raw_entries(git("diff-tree", "--root", "-r", "-m", "--raw", "-z", "--no-abbrev",
                                   "--no-renames", "--no-commit-id", c))
        info = git("show", "-s", "--format=%an%n%ae%n%cn%n%ce%n%B", c).decode("utf-8", "replace")
        found += [(f"커밋 {c[:7]} 정보", 0, r) for _, r in check_text(info, terms)]
    return entries, found


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--staged", action="store_true")
    g.add_argument("--range")
    g.add_argument("--pre-push", action="store_true")
    a = ap.parse_args()

    terms, found = private_terms(), []
    if a.range:
        entries, found = from_commits([a.range], terms)
    elif a.pre_push:
        heads = [l.split()[1] for l in sys.stdin if l.strip()]
        heads = [h for h in heads if h.strip("0")]   # 0만 있으면 브랜치 삭제
        entries, found = from_commits([*heads, "--not", "--remotes"], terms) if heads else ([], [])
    else:
        entries = from_index(a.staged)

    entries = list(dict.fromkeys(entries))
    blobs = read_blobs(list(dict.fromkeys(sha for sha, _ in entries)))
    for sha, path in entries:
        found += [(path, n, r) for n, r in check_blob(path, blobs[sha], terms)]

    for where, n, reason in dict.fromkeys(found):
        print(f"[차단] {where}{f':{n}' if n else ''}  {reason}")
    print(f"공개 가드: 파일 {len(entries)}개 검사, 문제 {len(set(found))}건")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
