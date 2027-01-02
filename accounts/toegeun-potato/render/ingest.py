"""ChatGPT가 만든 원고를 클립보드에서 받아 저장하고 바로 렌더한다.
    1) ChatGPT 예약 작업 결과(원고 Markdown)를 통째로 복사
    2) python render/ingest.py     (또는 ingest.bat 더블클릭)
→ drafts/<id>.md 저장 → 렌더 → preview.png 열기. 통과하면 바로 승인 화면(Enter=승인)."""
import os, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
text = subprocess.run(["powershell", "-NoProfile", "-Command",
                       "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"],
                      capture_output=True, text=True, encoding="utf-8").stdout
text = text.strip().strip("`").removeprefix("markdown").strip()   # ```markdown 감싸기 제거
m = re.search(r"^---\s*\n.*?^id:\s*(\S+)", text, re.S | re.M)
if not m:
    sys.exit("클립보드에 원고가 없습니다 (머리말 id를 찾지 못함). 'MD 형식 원고'를 통째로 복사했는지 확인하세요.")
pid = m.group(1)
dest = ROOT / "drafts" / f"{pid}.md"
if dest.exists() and "--force" not in sys.argv:
    sys.exit(f"{dest} 가 이미 있습니다. 덮어쓰려면 --force")
dest.write_text(text[text.index("---"):] + "\n", encoding="utf-8")
print("저장:", dest)
r = subprocess.run([sys.executable, str(ROOT / "render" / "render.py"), str(dest)])
if r.returncode == 0:   # 렌더 통과면 바로 승인 화면으로 (D-27)
    subprocess.run([sys.executable, str(ROOT / "render" / "review.py"), pid])
else:
    print(f"\n'확인 필요' 항목을 원고({dest})에서 고친 뒤 다시: python render/render.py {dest}")
