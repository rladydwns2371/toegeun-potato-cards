"""글꼴 조합 비교 이미지. python render/font_compare.py drafts/<id>.md"""
import subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
draft = Path(sys.argv[1])
out = ROOT / "output" / "font_compare"
LABEL_FONT = ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf", 30)


def render(title, body):
    d = out / f"{title}+{body}"
    subprocess.run([sys.executable, str(ROOT / "render" / "render.py"), str(draft), "--out", str(d),
                    "--title-font", title, "--body-font", body], check=False, capture_output=True)
    return next(d.iterdir())


def sheet(rows, cards, name, tw=400):
    th = tw * 5 // 4
    gap, label_w = 20, 300
    img = Image.new("RGB", (label_w + len(cards) * (tw + gap) + gap, len(rows) * (th + gap) + gap), (225, 225, 225))
    dr = ImageDraw.Draw(img)
    for r, (label, folder) in enumerate(rows):
        y = gap + r * (th + gap)
        dr.multiline_text((gap, y + th // 2 - 40), label, font=LABEL_FONT, fill=(30, 30, 30), spacing=8)
        for c, no in enumerate(cards):
            im = Image.open(folder / f"card_{no:02d}.png").convert("RGB").resize((tw, th), Image.LANCZOS)
            img.paste(im, (label_w + c * (tw + gap), y))
    img.save(out / name)
    print(out / name)


titles = [("0. 지금 (Noto)", "noto", "noto"), ("1. 주아 제목", "jua", "pretendard"),
          ("2. 도현 제목", "dohyeon", "pretendard"), ("3. 검은고딕 제목", "blackhansans", "pretendard")]
sheet([(f"{l}\n+ 본문 {'Noto' if b == 'noto' else 'Pretendard'}", render(t, b)) for l, t, b in titles], [1, 3, 6], "A_title_fonts.png")
bodies = [("본문 Noto", "noto"), ("본문 Pretendard", "pretendard"), ("본문 SUIT", "suit")]
sheet([(f"{l}\n(제목 주아)", render("jua", b)) for l, b in bodies], [2, 4], "B_body_fonts.png", tw=540)
