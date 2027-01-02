"""도구 소개용 공식 이미지를 자동으로 받는다 (D-29). 사람이 캡처하지 않는다.
    python render/fetch_assets.py appstore <앱스토어 id> <slug>
      → assets/logos/<slug>.png          공식 앱 아이콘
        assets/shots/<slug>_store_N.png  개발사가 App Store에 올린 실제 앱 화면
        assets/shots/<slug>_store.json   출처(개발사, 주소) 기록
출처는 Apple iTunes Search API(공식). 카드에는 credit: "App Store 공식 화면 (개발사)"를 단다."""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "toegeun-renderer/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def appstore(app_id: str, slug: str):
    info = json.loads(get(f"https://itunes.apple.com/lookup?id={app_id}&country=kr"))["results"]
    if not info:
        sys.exit(f"App Store에서 id {app_id}를 찾지 못했습니다")
    a = info[0]
    big = lambda u, size: re.sub(r"/\d+x\d+bb\.(png|jpg)$", f"/{size}bb.png", u)
    logos, shots = ROOT / "assets" / "logos", ROOT / "assets" / "shots"
    logos.mkdir(parents=True, exist_ok=True)
    shots.mkdir(parents=True, exist_ok=True)
    (logos / f"{slug}.png").write_bytes(get(big(a["artworkUrl512"], "512x512")))
    files = []
    for i, u in enumerate(a.get("screenshotUrls", []), 1):
        p = shots / f"{slug}_store_{i}.png"
        p.write_bytes(get(big(u, "1242x2208")))
        files.append(p.name)
    meta = {"app": a["trackName"], "seller": a["sellerName"], "app_id": app_id,
            "store_url": a.get("trackViewUrl"), "icon": f"assets/logos/{slug}.png", "shots": files,
            "credit": f"App Store 공식 화면 ({a['sellerName']})"}
    (shots / f"{slug}_store.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{a['trackName']} / {a['sellerName']}: 아이콘 1, 화면 {len(files)}장 저장")
    print("credit:", meta["credit"])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if len(sys.argv) == 4 and sys.argv[1] == "appstore":
        appstore(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
