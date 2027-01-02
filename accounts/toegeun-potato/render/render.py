"""퇴근감자 카드뉴스 렌더러.

사용법:
    python render/render.py drafts/<id>.md
    python render/render.py drafts/<id>.md --out output

원고 형식은 design/draft_format.md 참고.
출력: output/<id>/card_XX.png (검수용), card_XX.jpg (게시용), caption.txt, preview.png, report.md
글자가 영역을 넘치거나 형식 오류가 있으면 report.md에 실패로 적고 종료 코드 1을 돌려준다.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CHAR_DIR = ROOT / "design" / "character"
CUTOUT_DIR = CHAR_DIR / "cutout"

# ---------------------------------------------------------------- 디자인 상수
W, H = 1080, 1350
MARGIN = 80
FONT_DIR = ROOT / "assets" / "fonts"
# 글꼴 이름 → 파일. 모두 SIL OFL 1.1 (상업 이용 가능)
FONT_FILES = {
    "noto": Path("C:/Windows/Fonts/NotoSansKR-VF.ttf"),
    "pretendard": FONT_DIR / "PretendardVariable.ttf",
    "suit": FONT_DIR / "SUIT-Variable.ttf",
    "jua": FONT_DIR / "Jua-Regular.ttf",
    "dohyeon": FONT_DIR / "DoHyeon-Regular.ttf",
    "blackhansans": FONT_DIR / "BlackHanSans-Regular.ttf",
}
# 제목용(title)과 본문용(body) 글꼴. --title-font / --body-font 로 바꿀 수 있다
FONT_ROLE = {"title": "blackhansans", "body": "jua"}  # 2026-12-13 사용자 결정
# 글꼴마다 같은 크기에서 보이는 크기가 달라 맞춰주는 배율
FONT_SCALE = {"jua": 1.08, "dohyeon": 1.15, "blackhansans": 1.0}

BG = (255, 248, 236)          # 따뜻한 크림
TEXT = (45, 47, 46)           # 캐릭터 선 색 #2D2F2E
SUBTEXT = (107, 101, 92)
ACCENT = (214, 128, 40)       # 강조 글씨 (감자색보다 진하게, 대비 확보)
POTATO = (236, 181, 101)      # #ECB565
BOX_FILL = (255, 255, 255)
BOX_LINE = (234, 219, 192)
BRAND = "퇴근감자"
HANDLE = "@toegeun.potato"

AXIS_LABEL = {"A": "업무 실습", "E": "AI 문장 교정", "B": "혜택 알림", "D": "직장인 공감", "C": "AI 도구"}
POSES = [
    "00_base", "01_surprised_megaphone", "02_laptop", "03_tired_melting",
    "04_sign_blank", "05_thumbs_up", "06_thinking", "07_warning_x",
]
# 04_sign_blank 원본(1024px) 안의 팻말 안쪽 영역
SIGN_BOX_SRC = (215, 85, 810, 355)
CARD_KEYS = ("pose", "title", "sub", "body", "box", "sign", "chat", "table", "steps", "image", "logo", "credit", "layout")
HIGHLIGHT = (255, 213, 128)   # 형광펜
TRACK = (240, 226, 202)       # 진행 바 바탕
BLOB = (252, 234, 203)        # 표지 배경 원
USER_BUBBLE = (45, 47, 46)
ROW_ALT = (255, 250, 241)
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")


# ---------------------------------------------------------------- 원고 파싱
@dataclass
class Card:
    no: int
    fields: dict = field(default_factory=dict)


@dataclass
class Draft:
    meta: dict
    cards: list
    caption: str
    invisible_removed: int = 0


RULES = json.loads((Path(__file__).resolve().parent / "rules_ko.json").read_text(encoding="utf-8"))
# 폭 없는 공백, 방향 표시, BOM, 소프트 하이픈, 태그 문자 등 눈에 안 보이는 문자
INVISIBLE_RE = re.compile("[\u00AD\u180E\u200B-\u200F\u202A-\u202E\u2060-\u2064\u206A-\u206F\uFEFF\U000E0000-\U000E007F]")
ODD_SPACE_RE = re.compile("[\u00A0\u2000-\u200A\u202F\u205F\u3000]")


def parse_draft(path: Path) -> Draft:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    removed = len(INVISIBLE_RE.findall(text)) + len(ODD_SPACE_RE.findall(text))
    text = ODD_SPACE_RE.sub(" ", INVISIBLE_RE.sub("", text))
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)  # 메모(캡처 필요 등)는 카드·캡션에서 뺀다
    # 글꼴에 없는 흔한 문장부호를 바꾼다 (주아·검은고딕에는 둥근 따옴표·가운뎃점이 없다)
    for a, b in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"'), ("·", ", "), ("…", "..."), ("～", "~")):
        text = text.replace(a, b)
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        raise ValueError("머리말(--- ... ---)이 없습니다")
    meta: dict = {}
    current_list = None
    for line in m.group(1).split("\n"):
        if not line.strip():
            continue
        item = re.match(r"\s+-\s+(.*)", line)
        if item and current_list is not None:
            meta[current_list].append(item.group(1).strip())
            continue
        kv = re.match(r"(\w+):\s*(.*)", line)
        if kv:
            key, val = kv.group(1), kv.group(2).strip()
            if val == "":
                meta[key] = []
                current_list = key
            else:
                meta[key] = val
                current_list = None

    cards, caption = [], ""
    sections = re.split(r"^## +(.+)$", m.group(2), flags=re.M)
    for i in range(1, len(sections), 2):
        name, body = sections[i].strip(), sections[i + 1]
        if name.lower() == "caption":
            caption = body.strip()
            continue
        if not name.isdigit():
            raise ValueError(f"알 수 없는 섹션: ## {name}")
        card = Card(int(name))
        key = None
        for line in body.strip("\n").split("\n"):
            kv = re.match(rf"({'|'.join(CARD_KEYS)}):\s?(.*)$", line)
            if kv:
                key = kv.group(1)
                card.fields[key] = kv.group(2)
            elif key:
                card.fields[key] += "\n" + line
        card.fields = {k: v.strip() for k, v in card.fields.items()}
        cards.append(card)
    cards.sort(key=lambda c: c.no)
    return Draft(meta, cards, caption, removed)


def validate(d: Draft) -> list[str]:
    errs = []
    for key in ("id", "axis", "publish_at"):
        if not d.meta.get(key):
            errs.append(f"머리말에 `{key}`가 없습니다")
    if d.meta.get("axis") and d.meta["axis"] not in AXIS_LABEL:
        errs.append(f"axis `{d.meta['axis']}`는 A/E/B/D/C 중 하나여야 합니다")
    if d.meta.get("publish_at") and not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", d.meta["publish_at"]):
        errs.append("publish_at 형식은 `YYYY-MM-DD HH:MM`입니다")
    if d.meta.get("axis") == "B" and not d.meta.get("sources"):
        errs.append("혜택(B) 글에는 sources(공식 출처)가 필요합니다")
    if not 2 <= len(d.cards) <= 20:
        errs.append(f"카드는 2~20장이어야 합니다 (현재 {len(d.cards)}장)")
    if [c.no for c in d.cards] != list(range(1, len(d.cards) + 1)):
        errs.append("카드 번호는 1부터 빠짐없이 이어져야 합니다")
    if not d.caption:
        errs.append("`## caption`이 없습니다")
    for c in d.cards:
        pose = c.fields.get("pose")
        if pose and pose not in POSES:
            errs.append(f"카드 {c.no}: 알 수 없는 포즈 `{pose}`")
        for k in ("title", "sub", "body", "box", "sign", "chat", "table", "steps", "credit"):
            if EMOJI_RE.search(c.fields.get(k, "")):
                errs.append(f"카드 {c.no}: `{k}`에 이모지가 있습니다 (카드 안에는 쓰지 않음)")
    hook = d.meta.get("hook")
    if not hook:
        errs.append("머리말에 `hook`(표지 훅 공식 ID)이 없습니다")
    elif hook not in RULES["hooks"]:
        errs.append(f"hook `{hook}`은 목록에 없습니다 ({', '.join(RULES['hooks'])})")
    elif hook == "H19" and d.meta.get("axis") != "B":
        errs.append("H19(마감일) 훅은 혜택(B) 글에서만 씁니다")
    return errs


def missing_glyphs(text: str, role: str) -> set:
    """글꼴이 그리지 못하는 글자(빈 네모로 나오는 글자)를 찾는다."""
    f = font(40, "Regular", role)

    def shape(ch):
        im = Image.new("L", (90, 90))
        ImageDraw.Draw(im).text((20, 10), ch, font=f, fill=255)
        return im.tobytes()

    notdef = shape("\uE000")
    return {ch for ch in set(text) if not ch.isspace() and ch not in "*|" and shape(ch) == notdef}


def check_copy(d: Draft) -> tuple[list[str], list[str]]:
    """카드 문구와 캡션 검사 (rules_ko.json). 실패 목록과 경고 목록을 돌려준다."""
    errs, warns = [], []
    texts = [(f"카드 {c.no}", v) for c in d.cards for k, v in c.fields.items() if k not in ("pose", "image", "logo")]
    texts.append(("캡션", d.caption))
    texts.append(("대체 텍스트", d.meta.get("alt", "") if isinstance(d.meta.get("alt"), str) else ""))
    for where, t in texts:
        if re.search(r"\{\{.*?\}\}", t):
            errs.append(f"{where}: 채워지지 않은 자리 `{re.search(r'{{.*?}}', t).group(0)}` (근거를 확인해 채우거나 문장을 빼세요)")
        for ph in RULES["banned_phrases"]:
            if ph.lower() in t.lower():
                errs.append(f"{where}: 금지 표현 `{ph}`")
        for name, pat in RULES["flag_patterns"].items():
            if re.search(pat, t):
                warns.append(f"{where}: {name} (`{re.search(pat, t).group(0)}`) 다시 써보세요")

    for c in d.cards:
        for k, v in c.fields.items():
            if k in ("pose", "image", "logo"):
                continue
            role = "title" if k in ("title", "sign") else "body"
            miss = missing_glyphs(v, role)
            if miss:
                errs.append(f"카드 {c.no} `{k}`: 글꼴에 없는 글자 {' '.join(sorted(miss))} (빈 네모로 나옴)")

    cap = d.caption
    if cap:
        lines = [l for l in cap.split("\n") if l.strip()]
        first = lines[0].strip()
        if first.startswith("#"):
            errs.append("캡션 첫 줄이 해시태그로 시작합니다")
        elif EMOJI_RE.match(first):
            errs.append("캡션 첫 줄이 이모지로 시작합니다")
        elif any(first.startswith(g) for g in RULES["greeting_starts"]):
            errs.append("캡션 첫 줄이 인사로 시작합니다 (첫 줄은 훅)")
        if len(first) > RULES["first_line_warn_chars"]:
            warns.append(f"캡션 첫 줄이 {len(first)}자입니다. 피드에서 잘릴 수 있으니 핵심을 앞으로")
        tags = re.findall(r"(?:^|\s)(#[^\s#]+)", cap)
        if len(tags) > RULES["hashtag_limit"]:
            errs.append(f"해시태그 {len(tags)}개 (최대 {RULES['hashtag_limit']}개): {' '.join(tags)}")
        if len(set(tags)) < len(tags):
            errs.append("해시태그가 중복됩니다")
        if re.search(r"https?://|www\.|\b[a-z0-9-]+\.(com|co\.kr|kr|io|ai|net|org|me|ly)\b", cap, re.I):
            errs.append("캡션에 링크가 있습니다 (누를 수 없음. 링크는 프로필로)")
        body = re.sub(r"#[^\s#]+", "", cap)
        asks = [name for name, words in RULES["cta_types"].items() if any(w.lower() in body.lower() for w in words)]
        if len(asks) > 1:
            errs.append(f"캡션 요청이 {len(asks)}종류입니다 ({', '.join(asks)}). 하나만 남기세요")
        elif not asks:
            warns.append("캡션에 요청(저장·댓글·팔로우 중 하나)이 없습니다")
        if len(cap) > 2200:
            errs.append(f"캡션이 {len(cap)}자입니다 (최대 2200자)")
    cover_text = " ".join(d.cards[0].fields.get(k, "") for k in ("title", "sub")) if d.cards else ""
    if cover_text and not re.search(r"\d", cover_text):
        warns.append("[R-13] 표지에 숫자가 없습니다. 숫자와 장면으로 구체적으로 썼는지 확인하세요")
    if not d.meta.get("alt"):
        warns.append("머리말에 `alt`(표지 대체 텍스트)가 없습니다")
    if d.invisible_removed:
        warns.append(f"보이지 않는 문자 {d.invisible_removed}개를 지웠습니다 (원고 파일은 그대로)")
    return errs, warns


SCENE_COVER_POSES = {"03_tired_melting", "07_warning_x", "06_thinking"}   # R-06: 짜증·고민하는 직장인
FREE_WORDS = ("무료", "유료", "한도", "크레딧", "요금", "결제")
DATA_AXES = {"A", "E", "D", "C"}


def _norm(t: str) -> str:
    return re.sub(r"\s+", "", t.replace("**", ""))


def check_rules(d: Draft) -> list[str]:
    """학습 규칙 R-01~R-14 자동 검사 (harness/learning/rules.md). 하나라도 실패하면 '확인 필요' = 게시 불가(R-10)."""
    errs = []
    if not d.cards:
        return errs
    cover, last = d.cards[0], d.cards[-1]
    axis = d.meta.get("axis", "")
    # R-01 표지에 실제 업무 장면
    if not cover.fields.get("image"):
        errs.append("[R-01] 표지에 업무 장면 이미지(`image:`)가 없습니다")
    # R-02 실제 도구는 공식 로고·아이콘 또는 실제 화면
    if d.meta.get("tool"):
        has_logo = any(c.fields.get("logo") for c in d.cards[:2])
        has_shot = sum(1 for c in d.cards if c.fields.get("image")) >= 2
        if not (has_logo and has_shot):
            errs.append(f"[R-02] 도구 `{d.meta['tool']}`: 1~2장에 공식 로고(`logo:`)와 실제 사용 화면(`image:`, 표지 외 1장 이상)이 필요합니다")
        if not (cover.fields.get("logo") or "/shots/" in cover.fields.get("image", "")):
            errs.append("[R-02] 첫 장에 공식 로고(`logo:`)나 실제 화면(`assets/shots/`)이 없습니다")
    elif axis == "C":
        errs.append("[R-02] C축(AI 도구)은 머리말에 `tool:`(도구 이름)이 필요합니다")
    # R-03 2장 이내 전후 비교
    if len(d.cards) >= 2:
        c2 = d.cards[1]
        if not any(c2.fields.get(k) for k in ("table", "chat", "image")):
            errs.append("[R-03] 2장에 전후 비교(`table`, `chat`, `image` 중 하나)가 없습니다")
        head = " ".join(_norm(c.fields.get("title", "") + c.fields.get("sub", "")) for c in d.cards[:2])
        if not re.search(r"전|후|vs|VS|바뀐|결과", head):
            errs.append("[R-03] 1~2장 제목에 전후 비교가 드러나지 않습니다 (전, 후, vs, 결과 등)")
    # R-04 프롬프트(box)는 마지막 도구로만: 팻말 카드 바로 앞 장에서만
    allowed = {last.no - 1} if "sign" in last.fields else {last.no}
    for c in d.cards:
        if c.fields.get("box") and c.no not in allowed:
            errs.append(f"[R-04] 카드 {c.no}: 복사용 문장(`box`)은 마지막 도구 카드(카드 {min(allowed)})에만 씁니다")
    # R-05 복사용 문장은 캡션에 전문
    capn = _norm(d.caption)
    for c in d.cards:
        b = c.fields.get("box")
        if b and _norm(b) not in capn:
            errs.append(f"[R-05] 카드 {c.no}의 복사용 문장이 캡션에 전문으로 없습니다 (이미지 속에만 있으면 게시 실패)")
    # R-06 표지 감자는 짜증·고민하는 직장인
    if cover.fields.get("pose", "03_tired_melting") not in SCENE_COVER_POSES:   # R-15: 표지 이미지 유무와 관계없이
        errs.append(f"[R-06] 표지 포즈 `{cover.fields.get('pose')}`는 설명자 포즈입니다 ({', '.join(sorted(SCENE_COVER_POSES))} 중 하나)")
    # R-07 무료·유료·한도: 캡션 첫 줄은 짧게(30자 이하), 둘째 줄에 공식 숫자·조건
    if d.meta.get("tool") or axis in ("B", "C"):
        lines = [l.strip() for l in (d.caption or "").strip().split("\n") if l.strip()]
        first, second = (lines + ["", ""])[:2]
        if len(first) > 30:
            errs.append(f"[R-07] 캡션 첫 줄이 깁니다 ({len(first)}자, 30자 이하로 짧게)")
        if not any(w in second for w in FREE_WORDS):
            errs.append("[R-07] 캡션 둘째 줄에 무료·유료·한도 조건이 없습니다")
        elif not re.search(r"\d", second):
            errs.append("[R-07] 무료 한도를 '한도 있음'이 아니라 공식 숫자·조건으로 적어야 합니다 (둘째 줄에 숫자 없음)")
        # R-14 크레딧은 실제 사용량으로. 공식 환산이 없으면 없다고 적는다
        if "크레딧" in second and not re.search(r"\d+\s*(번|회|개|장|건|분)|미공개", re.sub(r"\d[\d,]*\s*크레딧(\s*한 번)?", "", second)):
            errs.append("[R-14] 크레딧 숫자만 있습니다. 실제 사용량(몇 번, 몇 개, 몇 장)으로 바꾸거나 '작업당 사용량은 공식 미공개'라고 적으세요")
        if not d.meta.get("sources"):
            errs.append("[R-07] 무료·유료 주장의 공식 출처(`sources`)가 없습니다")
    # R-11 공식 화면을 쓰면 카드 안에 출처(credit) 표시
    for c in d.cards:
        img = c.fields.get("image", "")
        if "/shots/" in img and not c.fields.get("credit"):
            errs.append(f"[R-11] 카드 {c.no}: 공식 화면을 썼는데 카드 안 출처(`credit:`)가 없습니다")
    # R-12 공식 화면을 확보할 수 없으면 가짜 화면 금지: shots는 공식 수집본에서만
    for c in d.cards:
        img = c.fields.get("image", "")
        m = re.match(r"assets/shots/([a-z0-9]+)_", img)
        if m and not (ROOT / "assets" / "shots" / f"{m.group(1)}_store.json").exists():
            errs.append(f"[R-12] 카드 {c.no}: `{img}`의 공식 출처 기록(assets/shots/{m.group(1)}_store.json)이 없습니다. 가짜 화면 금지, 주제를 바꾸세요")
    # R-08 선택지는 캡션에서도 각각 알 수 있게
    opts = re.findall(r"^([A-E])[.)]\s*(.+)$", last.fields.get("body", ""), re.M)
    for letter, text in opts:
        if not re.search(rf"{letter}[.)]?\s*{re.escape(_norm(text))}", capn):
            errs.append(f"[R-08] 선택지 `{letter}. {text}`가 캡션에 그대로 없습니다 (캡션에 'A. …' 형태로)")
    # R-09 예시 데이터는 예시임을 표시
    if axis in DATA_AXES and any(c.fields.get(k) for c in d.cards for k in ("table", "chat")):
        alltext = " ".join(v for c in d.cards for k, v in c.fields.items() if k not in ("pose", "image", "logo")) + d.caption
        if "예시" not in alltext:
            errs.append("[R-09] 표·대화 예시 데이터가 있는데 '예시' 표시가 없습니다")
    return errs


# ---------------------------------------------------------------- 폰트·글자 배치
_font_cache: dict = {}


_WEIGHT_FALLBACK = {"Black": ["Black", "Heavy", "ExtraBold", "Bold"], "Bold": ["Bold"], "Medium": ["Medium"], "Regular": ["Regular"]}


def font(size: int, weight: str = "Regular", role: str = "body") -> ImageFont.FreeTypeFont:
    name = FONT_ROLE[role]
    key = (name, size, weight)
    if key not in _font_cache:
        f = ImageFont.truetype(str(FONT_FILES[name]), round(size * FONT_SCALE.get(name, 1.0)))
        try:
            names = [n.decode() if isinstance(n, bytes) else n for n in f.get_variation_names()]
        except OSError:  # 굵기가 하나뿐인 글꼴
            names = []
        for cand in _WEIGHT_FALLBACK.get(weight, [weight]):
            if cand in names:
                f.set_variation_by_name(cand)
                break
        _font_cache[key] = f
    return _font_cache[key]


def rich_tokens(line: str) -> list[tuple[str, bool]]:
    """`**강조**`를 (글자, 강조여부) 조각으로 나눈다."""
    parts = re.split(r"(\*\*.+?\*\*)", line)
    out = []
    for p in parts:
        if not p:
            continue
        if p.startswith("**") and p.endswith("**"):
            out.append((p[2:-2], True))
        else:
            out.append((p, False))
    return out


@dataclass
class TextStyle:
    size: int
    weight: str = "Regular"
    color: tuple = TEXT
    emph_weight: str = "Bold"
    emph_color: tuple = ACCENT
    leading: float = 1.45
    highlight: bool = False   # True면 강조를 주황 글씨 대신 형광펜으로
    role: str = "body"        # "title"이면 제목용 글꼴

    def f(self, emph: bool):
        return font(self.size, self.emph_weight if emph else self.weight, self.role)

    @property
    def line_h(self) -> int:
        return int(self.size * self.leading)


def wrap(text: str, style: TextStyle, max_w: int) -> list[list[tuple[str, bool]]]:
    lines: list[list[tuple[str, bool]]] = []
    for para in text.split("\n"):
        if not para.strip():
            lines.append([])
            continue
        # 단어 단위 조각: (단어, 강조, 앞에 공백 여부)
        words = []
        for seg, emph in rich_tokens(para):
            for i, w in enumerate(re.split(r"( +)", seg)):
                if w.strip() == "":
                    if words:
                        words[-1] = (words[-1][0], words[-1][1], True)
                    continue
                words.append((w, emph, False))
        line: list[tuple[str, bool]] = []
        line_w = 0.0
        space_w = style.f(False).getlength(" ")
        pending_space = False
        for w, emph, space_after in words:
            ww = style.f(emph).getlength(w)
            add = (space_w if pending_space and line else 0) + ww
            if line and line_w + add > max_w:
                lines.append(line)
                line, line_w = [], 0.0
                add = ww
            if ww > max_w:  # 한 단어가 너무 길면 글자 단위로 자른다
                for ch in w:
                    cw = style.f(emph).getlength(ch)
                    if line and line_w + cw > max_w:
                        lines.append(line)
                        line, line_w = [], 0.0
                    line.append((ch, emph))
                    line_w += cw
            else:
                if pending_space and line:
                    line.append((" ", False))
                line.append((w, emph))
                line_w += add
            pending_space = space_after
        lines.append(line)
    return lines


def line_width(line, style: TextStyle) -> float:
    return sum(style.f(e).getlength(t) for t, e in line)


def draw_text(draw: ImageDraw.ImageDraw, lines, style: TextStyle, x: int, y: int, align="left", box_w=0) -> int:
    for line in lines:
        cx = x
        if align == "center":
            cx = x + (box_w - line_width(line, style)) / 2
        for t, e in line:
            f = style.f(e)
            tw = f.getlength(t)
            if e and style.highlight and t.strip():
                _, top, _, bottom = f.getbbox("가")
                hy0 = y + top + (bottom - top) * 0.45
                draw.rounded_rectangle((cx - 4, hy0, cx + tw + 4, y + bottom + 6), radius=6, fill=HIGHLIGHT)
                draw.text((cx, y), t, font=f, fill=style.color)
            else:
                draw.text((cx, y), t, font=f, fill=style.emph_color if e else style.color)
            cx += tw
        y += style.line_h
    return y


# ---------------------------------------------------------------- 캐릭터
def cutout(pose: str) -> Image.Image:
    """흰 배경을 투명하게 만든 캐릭터. 한 번 만들면 design/character/cutout/에 저장해 재사용."""
    CUTOUT_DIR.mkdir(parents=True, exist_ok=True)
    cached = CUTOUT_DIR / f"{pose}.png"
    if cached.exists():
        return Image.open(cached).convert("RGBA")
    src = next(CHAR_DIR.glob(f"{pose}.*"))
    im = Image.open(src).convert("RGB")
    key = (255, 0, 255)
    w, h = im.size
    seeds = [(x, 0) for x in range(0, w, 32)] + [(x, h - 1) for x in range(0, w, 32)]
    seeds += [(0, y) for y in range(0, h, 32)] + [(w - 1, y) for y in range(0, h, 32)]
    for s in seeds:
        px = im.getpixel(s)
        if px != key and min(px) > 235:
            ImageDraw.floodfill(im, s, key, thresh=40)
    _clear_enclosed_white(im, key, pose)
    rgba = im.convert("RGBA")
    pixels = rgba.get_flattened_data() if hasattr(rgba, "get_flattened_data") else rgba.getdata()
    data = [(0, 0, 0, 0) if p[:3] == key else p for p in pixels]
    rgba.putdata(data)
    rgba.save(cached)
    return rgba


def _clear_enclosed_white(im: Image.Image, key: tuple, pose: str, min_area: int = 300):
    """다리 사이·팔 안쪽처럼 선으로 둘러싸인 흰 배경 조각을 지운다.
    눈 흰자(#F2F4F3)는 기준(250)보다 어두워 남고, 이빨 같은 작은 조각은 min_area로 보호한다.
    04_sign_blank의 팻말 안쪽은 글씨를 넣을 자리라 남긴다."""
    w, h = im.size
    px = im.load()
    seen = bytearray(w * h)
    keep_box = None
    if pose == "04_sign_blank":
        sx = w / 1024
        keep_box = tuple(int(v * sx) for v in SIGN_BOX_SRC)

    def white(p):
        return p != key and min(p) >= 250

    for sy in range(0, h, 6):
        for sx_ in range(0, w, 6):
            if seen[sy * w + sx_] or not white(px[sx_, sy]):
                continue
            stack, comp = [(sx_, sy)], []
            seen[sy * w + sx_] = 1
            while stack:
                x, y = stack.pop()
                comp.append((x, y))
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and not seen[ny * w + nx]:
                        if white(px[nx, ny]):
                            seen[ny * w + nx] = 1
                            stack.append((nx, ny))
            if len(comp) < min_area:
                continue
            if keep_box:
                cx = sum(p[0] for p in comp) / len(comp)
                cy = sum(p[1] for p in comp) / len(comp)
                if keep_box[0] <= cx <= keep_box[2] and keep_box[1] <= cy <= keep_box[3]:
                    continue
            for x, y in comp:
                px[x, y] = key


def place_character(card_img: Image.Image, pose: str, width: int, right: int, bottom: int):
    """캐릭터를 잘라낸 뒤 오른쪽 아래 기준으로 붙인다. 붙인 상자와 변환 정보를 돌려준다."""
    ch = cutout(pose)
    bbox = ch.getbbox()
    ch_c = ch.crop(bbox)
    scale = width / ch_c.width
    ch_c = ch_c.resize((width, int(ch_c.height * scale)), Image.LANCZOS)
    x, y = right - ch_c.width, bottom - ch_c.height
    card_img.alpha_composite(ch_c, (x, y))
    return (x, y, x + ch_c.width, y + ch_c.height), bbox, scale


# ---------------------------------------------------------------- 카드 그리기
@dataclass
class Result:
    no: int
    image: Image.Image
    problems: list


def base_card(no: int, total: int, cover: bool = False) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(img)
    if cover:  # 캐릭터 뒤 큰 원
        d.ellipse((W - 640, H - 860, W + 180, H - 40), fill=BLOB)
    d.text((MARGIN, 56), BRAND, font=font(32, "Bold", "title"), fill=TEXT)
    page = f"{no} / {total}"
    d.text((W - MARGIN - font(28, "Medium").getlength(page), 58), page, font=font(28, "Medium"), fill=SUBTEXT)
    # 진행 바
    bar_y = 116
    d.rounded_rectangle((MARGIN, bar_y, W - MARGIN, bar_y + 8), radius=4, fill=TRACK)
    d.rounded_rectangle((MARGIN, bar_y, MARGIN + (W - 2 * MARGIN) * no / total, bar_y + 8), radius=4, fill=POTATO)
    d.text((MARGIN, H - 78), HANDLE, font=font(26, "Medium"), fill=SUBTEXT)
    if cover:
        hint = "넘겨보기"
        hf = font(28, "Bold")
        ax1 = W - MARGIN          # 화살표는 글꼴에 없을 수 있어 직접 그린다
        ax0, ay = ax1 - 34, H - 62
        d.line((ax0, ay, ax1 - 4, ay), fill=ACCENT, width=4)
        d.line((ax1 - 16, ay - 11, ax1 - 3, ay), fill=ACCENT, width=4)
        d.line((ax1 - 16, ay + 11, ax1 - 3, ay), fill=ACCENT, width=4)
        d.text((ax0 - 14 - hf.getlength(hint), H - 80), hint, font=hf, fill=ACCENT)
    return img, d


def check(problems: list, what: str, y_end: float, limit: int):
    if y_end > limit:
        problems.append(f"{what} 글자가 영역을 {int(y_end - limit)}px 넘침")


def paste_logo(img: Image.Image, path_text: str, x: int, y: int, size: int, probs: list, where: str) -> int:
    """공식 앱 아이콘·로고 파일을 붙인다 (R-02). 붙인 너비를 돌려준다."""
    path = (ROOT / path_text.strip()).resolve()
    if not path.exists():
        probs.append(f"{where} 로고 파일이 없습니다: {path_text}")
        return 0
    lg = Image.open(path).convert("RGBA")
    lg.thumbnail((size, size), Image.LANCZOS)
    img.alpha_composite(lg, (x, y + (size - lg.height) // 2))
    return lg.width


def render_cover(c: Card, total: int, axis: str) -> Result:
    if c.fields.get("image"):
        return render_scene_cover(c, total, axis)
    img, d = base_card(c.no, total, cover=True)
    probs: list = []
    pose = c.fields.get("pose", "06_thinking")
    char_box, _, _ = place_character(img, pose, 460, W - 90, H - 120)
    d = ImageDraw.Draw(img)

    # 축 라벨
    label = AXIS_LABEL.get(axis, "")
    y = 170
    if label:
        lf = font(30, "Bold")
        lw = lf.getlength(label)
        d.rounded_rectangle((MARGIN, y, MARGIN + lw + 48, y + 58), radius=29, fill=POTATO)
        d.text((MARGIN + 24, y + 9), label, font=lf, fill=TEXT)
        y += 100

    title_style = TextStyle(84, "Black", leading=1.25, emph_weight="Black", role="title")
    lines = wrap(c.fields.get("title", ""), title_style, W - 2 * MARGIN)
    y = draw_text(d, lines, title_style, MARGIN, y)
    if c.fields.get("sub"):
        y += 24
        sub_style = TextStyle(42, "Medium", color=SUBTEXT, leading=1.4)
        y = draw_text(d, wrap(c.fields["sub"], sub_style, W - 2 * MARGIN - 120), sub_style, MARGIN, y)
    check(probs, "표지", y, char_box[1] + 40)
    return Result(c.no, img, probs)


def render_scene_cover(c: Card, total: int, axis: str) -> Result:
    """업무 장면 표지 (R-01): 제목 아래에 실제 장면 이미지를 크게, 짜증 난 감자는 오른쪽 아래."""
    img, d = base_card(c.no, total)
    probs: list = []
    y = 150
    label = AXIS_LABEL.get(axis, "")
    logo_w = 0
    if c.fields.get("logo"):
        logo_w = paste_logo(img, c.fields["logo"], W - MARGIN - 110, y, 110, probs, "표지")
        d = ImageDraw.Draw(img)
    if label:
        lf = font(28, "Bold")
        lw = lf.getlength(label)
        d.rounded_rectangle((MARGIN, y, MARGIN + lw + 44, y + 52), radius=26, fill=POTATO)
        d.text((MARGIN + 22, y + 8), label, font=lf, fill=TEXT)
        y += 72
    title_style = TextStyle(72, "Black", leading=1.22, emph_weight="Black", role="title")
    tw = W - 2 * MARGIN - (logo_w + 20 if logo_w else 0)
    y = draw_text(d, wrap(c.fields.get("title", ""), title_style, tw), title_style, MARGIN, y)
    if c.fields.get("sub"):
        sub_style = TextStyle(38, "Medium", color=SUBTEXT, leading=1.35)
        y = draw_text(d, wrap(c.fields["sub"], sub_style, W - 2 * MARGIN), sub_style, MARGIN, y + 12)
    y += 28
    room = H - 120 - y
    if room < 420:
        probs.append(f"표지 장면 이미지 공간이 부족합니다 ({room}px). 제목·부제를 줄이세요")
    draw_image(img, ImageDraw.Draw(img), c.fields["image"], c.fields.get("credit", ""), MARGIN, y, W - 2 * MARGIN, max(room, 300), probs, "표지")
    pose = c.fields.get("pose", "03_tired_melting")
    place_character(img, pose, 300, W - 30, H - 70)
    return Result(c.no, img, probs)


# ---------------------------------------------------------------- 시각 요소 블록
def text_block_h(lines, style: TextStyle) -> int:
    return len(lines) * style.line_h - (style.line_h - style.size)


def parse_table(text: str) -> list[list[str]]:
    rows = []
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            continue
        rows.append(cells)
    return rows


def table_natural_w(rows, size: int, pad: int = 22) -> list[float]:
    ncol = max(len(r) for r in rows)
    widths = [0.0] * ncol
    for ri, r in enumerate(rows):
        f = font(size, "Bold" if ri == 0 else "Regular")
        for ci, cell in enumerate(r):
            widths[ci] = max(widths[ci], f.getlength(cell) + 2 * pad)
    return widths


def draw_table(d, rows, x, y, max_w, probs, where, size=34, stretch=True) -> int:
    """마크다운 표를 그린다. 넓으면 글씨를 줄이고, 그래도 넓으면 문제로 기록. 높이를 돌려준다."""
    if not rows:
        return 0
    while True:
        widths = table_natural_w(rows, size)
        if sum(widths) <= max_w or size <= 24:
            break
        size -= 2
    total = sum(widths)
    if total > max_w:
        probs.append(f"{where} 표가 너무 넓습니다 (칸 내용을 줄이세요)")
    elif stretch:
        extra = (max_w - total) / len(widths)
        widths = [w + extra for w in widths]
    row_h = int(size * 1.95)
    tw = sum(widths)
    th = row_h * len(rows)
    d.rounded_rectangle((x, y, x + tw, y + th), radius=18, fill=BOX_FILL, outline=BOX_LINE, width=3)
    # 머리 행
    d.rounded_rectangle((x, y, x + tw, y + row_h), radius=18, fill=POTATO)
    d.rectangle((x, y + row_h - 18, x + tw, y + row_h), fill=POTATO)
    for ri, r in enumerate(rows):
        ry = y + ri * row_h
        if ri > 0 and ri % 2 == 0:
            d.rectangle((x + 3, ry, x + tw - 3, ry + row_h - (3 if ri == len(rows) - 1 else 0)), fill=ROW_ALT)
        if ri > 1:
            d.line((x + 3, ry, x + tw - 3, ry), fill=BOX_LINE, width=2)
        f = font(size, "Bold" if ri == 0 else "Regular")
        cx = x
        for ci, w in enumerate(widths):
            cell = r[ci] if ci < len(r) else ""
            d.text((cx + 22, ry + (row_h - size) / 2 - size * 0.18), cell, font=f, fill=TEXT)
            cx += w
    return th


def draw_box(d, text, x, y, w, label="복사해서 쓰기", spacious=False, tall=False) -> int:
    pad = 52 if spacious else 40
    xs = TextStyle(52, "Medium", leading=2.05 if tall else 1.8) if spacious else TextStyle(40, "Medium", leading=1.5)
    lines = wrap(text, xs, w - 2 * pad)
    box_h = text_block_h(lines, xs) + 2 * pad + 10
    d.rounded_rectangle((x, y, x + w, y + box_h), radius=24, fill=BOX_FILL, outline=POTATO, width=4)
    if label:
        lf = font(26, "Bold")
        lw = lf.getlength(label)
        d.rounded_rectangle((x + 28, y - 22, x + 28 + lw + 36, y + 22), radius=22, fill=POTATO)
        d.text((x + 46, y - 18), label, font=lf, fill=TEXT)
    draw_text(d, lines, xs, x + pad, y + pad + 2)
    return box_h


def parse_chat(text: str) -> list[tuple[str, str]]:
    msgs: list[list[str]] = []
    for line in text.split("\n"):
        m = re.match(r"(나|AI):\s?(.*)$", line.strip())
        if m:
            msgs.append([m.group(1), m.group(2)])
        elif msgs:
            msgs[-1][1] += "\n" + line.strip()
    return [(who, body.strip()) for who, body in msgs]


def draw_chat(d, text, x, y, w, probs, where, spacious=False, full_width=False, compact=False) -> int:
    """채팅 화면 목업. `나:` 는 오른쪽 어두운 말풍선, `AI:` 는 왼쪽 흰 말풍선(안에 표 가능)."""
    style_user = TextStyle(42 if full_width else (38 if spacious else 36), "Medium", color=(255, 255, 255), leading=1.5 if full_width else 1.45)
    style_ai = TextStyle(44, "Regular", leading=1.65, highlight=True) if full_width else TextStyle(36, "Regular", leading=1.45, highlight=True)
    pad, gap, avatar = (36, 42, 60) if full_width else (28, 26, 60)
    if compact:
        style_user = TextStyle(36, "Medium", color=(255, 255, 255), leading=1.55)
        style_ai = TextStyle(36, "Regular", leading=1.55, highlight=True)
        pad, gap = 33, 36
    y0 = y
    # 채팅창 틀
    for who, body in parse_chat(text):
        if who == "나":
            max_bw = int(w * 0.8)
            lines = wrap(body, style_user, max_bw - 2 * pad)
            bw = max(line_width(l, style_user) for l in lines) + 2 * pad
            bh = text_block_h(lines, style_user) + 2 * pad
            bx = x + w - bw
            d.rounded_rectangle((bx, y, bx + bw, y + bh), radius=30, fill=USER_BUBBLE)
            d.polygon([(bx + bw - 30, y + bh - 2), (bx + bw + 14, y + bh + 10), (bx + bw - 6, y + bh - 26)], fill=USER_BUBBLE)
            draw_text(d, lines, style_user, int(bx + pad), int(y + pad - 4))
            y += bh + gap
        else:
            # 아바타
            d.ellipse((x, y, x + avatar, y + avatar), fill=POTATO)
            af = font(24, "Black")
            d.text((x + (avatar - af.getlength("AI")) / 2, y + 13), "AI", font=af, fill=TEXT)
            bx = x + avatar + 16
            max_bw = w - avatar - 16
            text_part = "\n".join(l for l in body.split("\n") if not l.strip().startswith("|")).strip()
            rows = parse_table(body)
            lines = wrap(text_part, style_ai, max_bw - 2 * pad) if text_part else []
            inner_w = max([line_width(l, style_ai) for l in lines] + [0])
            if rows or full_width:
                inner_w = max_bw - 2 * pad
            bw = inner_w + 2 * pad
            th = text_block_h(lines, style_ai) if lines else 0
            # 표 높이 미리 계산용 임시 그리기 없이: 행 수 × 행 높이 (글씨 크기 30 기준)
            tsize = 36 if spacious else 30
            table_h = 0
            if rows:
                while sum(table_natural_w(rows, tsize)) > inner_w and tsize > 24:
                    tsize -= 2
                table_h = int(tsize * 1.95) * len(rows)
            bh = th + (table_h + (20 if lines else 0)) + 2 * pad
            d.rounded_rectangle((bx, y, bx + bw, y + bh), radius=30, fill=BOX_FILL, outline=BOX_LINE, width=3)
            ty = y + pad - 4
            if lines:
                ty = draw_text(d, lines, style_ai, int(bx + pad), int(ty))
                ty += 20 - (style_ai.line_h - style_ai.size)
            if rows:
                draw_table(d, rows, bx + pad, ty, inner_w, probs, where, size=tsize)
            y += bh + gap
    return y - y0 - gap


def draw_steps(d, text, x, y, w) -> int:
    style = TextStyle(42, "Regular", leading=1.45, highlight=True)
    badge = 58
    y0 = y
    items = [re.sub(r"^\d+[.)]\s*", "", l.strip()) for l in text.split("\n") if l.strip()]
    for i, item in enumerate(items, 1):
        d.ellipse((x, y, x + badge, y + badge), fill=POTATO)
        bf = font(30, "Black")
        num = str(i)
        d.text((x + (badge - bf.getlength(num)) / 2, y + 8), num, font=bf, fill=TEXT)
        lines = wrap(item, style, w - badge - 24)
        ty = draw_text(d, lines, style, x + badge + 24, y + 2)
        if i < len(items):  # 단계 사이 점선
            for dy in range(int(y + badge + 6), int(ty + 6), 12):
                d.ellipse((x + badge / 2 - 3, dy, x + badge / 2 + 3, dy + 6), fill=TRACK)
        y = max(ty, y + badge) + 28
    return y - y0 - 28


def draw_phone(img: Image.Image, d, shot: Image.Image, credit: str, x, y, w, max_h) -> int:
    """세로 휴대폰 화면을 둥근 폰 테두리에 넣어 왼쪽에 세운다."""
    cap_h = 44 if credit else 0
    bez = 18
    ph = int(max_h - cap_h)
    sw = int((ph - 2 * bez) * shot.width / shot.height)
    if sw + 2 * bez > w:
        sw = int(w - 2 * bez)
        ph = int(sw * shot.height / shot.width) + 2 * bez
    shot = shot.resize((sw, ph - 2 * bez), Image.LANCZOS)
    pw = sw + 2 * bez
    shadow = Image.new("RGBA", (pw + 60, ph + 60), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((30, 38, pw + 30, ph + 38), radius=48, fill=(120, 90, 40, 70))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)), (int(x - 30), int(y - 30)))
    body = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    ImageDraw.Draw(body).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=48, fill=TEXT + (255,))
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, shot.width - 1, shot.height - 1), radius=32, fill=255)
    body.paste(shot, (bez, bez), mask)
    img.alpha_composite(body, (int(x), int(y)))
    if credit:
        ImageDraw.Draw(img).text((x, y + ph + 12), credit, font=font(26, "Medium"), fill=SUBTEXT)
    return ph + cap_h


def draw_image(img: Image.Image, d, path_text: str, credit: str, x, y, w, max_h, probs, where) -> int:
    """앱·웹 화면 캡처를 브라우저 창 틀에 넣는다. 세로가 길면 위쪽부터 보이도록 잘라낸다."""
    bar = 46
    path = (ROOT / path_text.strip()).resolve()
    frame_h_max = max_h - (44 if credit else 0)
    if not path.exists():
        probs.append(f"{where} 이미지 파일이 없습니다: {path_text}")
        d.rounded_rectangle((x, y, x + w, y + 300), radius=22, fill=(235, 235, 235))
        d.text((x + 30, y + 130), f"이미지 없음: {path_text}", font=font(30, "Medium"), fill=SUBTEXT)
        return 300
    shot = Image.open(path).convert("RGB")
    if shot.height > shot.width * 1.3:   # 휴대폰 세로 캡처: 잘라내지 않고 폰 모양으로 통째로
        return draw_phone(img, d, shot, credit, x, y, w, max_h)
    shot = shot.resize((int(w), int(shot.height * w / shot.width)), Image.LANCZOS)
    body_h = min(shot.height, int(frame_h_max - bar))
    if body_h < 200:
        probs.append(f"{where} 이미지 넣을 공간이 부족합니다")
        body_h = max(body_h, 50)
    shot = shot.crop((0, 0, int(w), body_h))
    fh = bar + body_h
    frame = Image.new("RGBA", (int(w), fh), (246, 242, 235, 255))
    fd = ImageDraw.Draw(frame)
    for i, col in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        fd.ellipse((22 + i * 30, 15, 38 + i * 30, 31), fill=col)
    frame.paste(shot, (0, bar))
    mask = Image.new("L", frame.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, frame.width - 1, frame.height - 1), radius=22, fill=255)
    shadow = Image.new("RGBA", (frame.width + 60, frame.height + 60), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((30, 38, frame.width + 30, frame.height + 38), radius=22, fill=(120, 90, 40, 70))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    img.alpha_composite(shadow, (int(x - 30), int(y - 30)))
    frame.putalpha(mask)
    img.alpha_composite(frame, (int(x), int(y)))
    d.rounded_rectangle((x, y, x + w, y + fh), radius=22, outline=BOX_LINE, width=2)
    if credit:
        d.text((x, y + fh + 12), credit, font=font(26, "Medium"), fill=SUBTEXT)
        fh += 44
    return fh


def render_body(c: Card, total: int) -> Result:
    img, d = base_card(c.no, total)
    probs: list = []
    pose = c.fields.get("pose")
    limit = H - 130
    if pose:
        width, right = 280, W - 50
        if c.fields.get("layout") in ("centered", "centered_compact"):
            left, top, edge, bottom = cutout(pose).getbbox()
            max_height = 450 if c.fields["layout"] == "centered_compact" else 510
            width = min(W - 2 * MARGIN, round((edge - left) * max_height / (bottom - top)))
            right = (W + width) // 2
        char_box, _, _ = place_character(img, pose, width, right, H - 100)
        d = ImageDraw.Draw(img)
        limit = char_box[1] - 20
    max_w = W - 2 * MARGIN
    where = f"카드 {c.no}"
    y = 170
    if c.fields.get("logo"):
        paste_logo(img, c.fields["logo"], W - MARGIN - 90, y, 90, probs, where)
        d = ImageDraw.Draw(img)
    layout = c.fields.get("layout")
    spacious = layout in ("spacious", "full_chat", "compact_chat", "tall_prompt")
    blocks = [k for k in c.fields if k not in ("pose", "credit", "sub", "sign", "logo", "layout")]
    for i, k in enumerate(blocks):
        v = c.fields[k]
        if not v:
            continue
        if k == "title":
            ts = TextStyle(66, "Bold", leading=1.3, emph_weight="Black", role="title")
            y = draw_text(d, wrap(v, ts, max_w), ts, MARGIN, y) + (0 if spacious else 10)
        elif k == "body":
            bs = TextStyle(46, "Regular", leading=1.55, highlight=True)
            y = draw_text(d, wrap(v, bs, max_w), bs, MARGIN, y)
        elif k == "box":
            gap = 0 if spacious else 22
            y += gap + draw_box(d, v, MARGIN, y + gap, max_w, spacious=spacious, tall=layout == "tall_prompt")
        elif k == "chat":
            y += draw_chat(d, v, MARGIN, y, max_w, probs, where, spacious=spacious, full_width=layout in ("full_chat", "compact_chat"), compact=layout == "compact_chat")
        elif k == "table":
            y += draw_table(d, parse_table(v), MARGIN, y, max_w, probs, where)
        elif k == "steps":
            y += draw_steps(d, v, MARGIN, y, max_w)
        elif k == "image":
            room = limit - y
            h_used = draw_image(img, d, v, c.fields.get("credit", ""), MARGIN, y, max_w, room, probs, where)
            d = ImageDraw.Draw(img)
            y += h_used
        y += 36
    check(probs, where, y - 36, limit)
    return Result(c.no, img, probs)


def render_sign(c: Card, total: int) -> Result:
    img, d = base_card(c.no, total)
    probs: list = []
    max_w = W - 2 * MARGIN
    y = 150
    if c.fields.get("title"):
        ts = TextStyle(54, "Bold", leading=1.3, emph_weight="Black", role="title")
        y = draw_text(d, wrap(c.fields["title"], ts, max_w), ts, MARGIN, y)
    if c.fields.get("body"):
        bs = TextStyle(38, "Regular", color=SUBTEXT, leading=1.45)
        y = draw_text(d, wrap(c.fields["body"], bs, max_w), bs, MARGIN, y + 8)
    char_w = 600
    box, bbox, scale = place_character(img, "04_sign_blank", char_w, (W + char_w) // 2, H - 100)
    check(probs, f"카드 {c.no} 제목·본문", y + 10, box[1])
    d = ImageDraw.Draw(img)
    # 팻말 안쪽 영역을 붙인 위치로 변환
    sx0, sy0, sx1, sy1 = SIGN_BOX_SRC
    ix0 = box[0] + (sx0 - bbox[0]) * scale
    iy0 = box[1] + (sy0 - bbox[1]) * scale
    ix1 = box[0] + (sx1 - bbox[0]) * scale
    iy1 = box[1] + (sy1 - bbox[1]) * scale
    pad = 24
    inner_w, inner_h = ix1 - ix0 - 2 * pad, iy1 - iy0 - 2 * pad
    sign = c.fields.get("sign", "")
    for size in range(68, 35, -4):
        ss = TextStyle(size, "Bold", leading=1.3, emph_weight="Black", role="title")
        lines = wrap(sign, ss, inner_w)
        th = len(lines) * ss.line_h - (ss.line_h - ss.size)
        if th <= inner_h:
            break
    else:
        probs.append(f"카드 {c.no} 팻말 글자가 너무 깁니다")
    top = iy0 + pad + (inner_h - th) / 2 - size * 0.15
    draw_text(d, lines, ss, int(ix0 + pad), int(top), align="center", box_w=int(inner_w))
    return Result(c.no, img, probs)


def render_card(c: Card, total: int, axis: str) -> Result:
    if c.no == 1:
        return render_cover(c, total, axis)
    if "sign" in c.fields:
        return render_sign(c, total)
    return render_body(c, total)


# ---------------------------------------------------------------- 출력
def contact_sheet(results: list[Result], path: Path):
    tw, th, gap, cols = 360, 450, 24, 3
    rows = (len(results) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, rows * (th + 44) + (rows + 1) * gap), (230, 230, 230))
    d = ImageDraw.Draw(sheet)
    for i, r in enumerate(results):
        x = gap + (i % cols) * (tw + gap)
        y = gap + (i // cols) * (th + 44 + gap)
        sheet.paste(r.image.convert("RGB").resize((tw, th), Image.LANCZOS), (x, y))
        ok = not r.problems
        d.text((x, y + th + 8), f"{r.no}  {'OK' if ok else '확인 필요'}", font=font(26, "Bold"),
               fill=(40, 120, 60) if ok else (200, 40, 40))
        if not ok:
            d.rectangle((x - 4, y - 4, x + tw + 4, y + th + 4), outline=(200, 40, 40), width=6)
    sheet.save(path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="퇴근감자 카드뉴스 렌더러")
    ap.add_argument("draft", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "output")
    ap.add_argument("--title-font", choices=FONT_FILES, default=FONT_ROLE["title"])
    ap.add_argument("--body-font", choices=FONT_FILES, default=FONT_ROLE["body"])
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # 윈도우 콘솔(cp949)에서 못 쓰는 글자로 멈추지 않게
        sys.stdout.reconfigure(errors="replace")
    FONT_ROLE.update(title=a.title_font, body=a.body_font)
    _font_cache.clear()

    draft = parse_draft(a.draft)
    errors = validate(draft)
    copy_errs, warnings = check_copy(draft)
    errors += copy_errs + check_rules(draft)
    out = a.out / draft.meta.get("id", a.draft.stem)
    out.mkdir(parents=True, exist_ok=True)

    results = []
    if not any("포즈" in e or "카드는" in e for e in errors):
        for c in draft.cards:
            r = render_card(c, len(draft.cards), draft.meta.get("axis", ""))
            rgb = r.image.convert("RGB")
            rgb.save(out / f"card_{c.no:02d}.png")
            rgb.save(out / f"card_{c.no:02d}.jpg", quality=95, subsampling=0)
            results.append(r)
        contact_sheet(results, out / "preview.png")
    (out / "caption.txt").write_text(draft.caption + "\n", encoding="utf-8")
    if isinstance(draft.meta.get("alt"), str) and draft.meta["alt"]:
        (out / "alt.txt").write_text(draft.meta["alt"] + "\n", encoding="utf-8")

    problems = errors + [p for r in results for p in r.problems]
    status = "통과" if not problems else "확인 필요"
    report = [
        f"# 렌더 결과: {draft.meta.get('id', '')}",
        "",
        f"- 상태: **{status}**",
        f"- 축: {draft.meta.get('axis', '')} ({AXIS_LABEL.get(draft.meta.get('axis', ''), '')})",
        f"- 게시 예정: {draft.meta.get('publish_at', '')} KST",
        f"- 훅: {draft.meta.get('hook', '')} {RULES['hooks'].get(draft.meta.get('hook', ''), '')}",
        f"- 카드: {len(draft.cards)}장",
        f"- 출처: {', '.join(draft.meta.get('sources') or []) or '없음'}",
        "",
        "## 문제",
        *([f"- {p}" for p in problems] or ["- 없음"]),
        "",
        "## 참고 (경고, 통과에는 영향 없음)",
        *([f"- {w}" for w in warnings] or ["- 없음"]),
    ]
    (out / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"[{status}] {out}")
    for p in problems:
        print(" -", p)
    for w in warnings:
        print(" ~", w)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
