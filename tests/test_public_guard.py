"""python -m unittest discover tests. 가짜 비밀은 검사에 걸리지 않게 조각을 이어 만든다."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import public_guard as pg  # noqa: E402

FAKE = {
    "GitHub 토큰": "gh" + "p_" + "a1B2" * 9,
    "OpenAI·Anthropic 키": "sk" + "-ant-api03-" + "x9Y8" * 6,
    "AWS 키": "AK" + "IA" + "ABCD1234" * 2,
    "Google API 키": "AI" + "za" + "a1B2c" * 7,
    "Meta·Instagram 토큰": "EA" + "AG" + "a1B2" * 10,
    "비밀 키 블록": "-----BEGIN " + "RSA PRIVATE KEY-----",
    "비밀값 대입 의심": "password" + " = 'hunter2hunter2hunter2'",
    "이메일 주소": "someone" + "@" + "company.co.kr",
    "휴대폰 번호": "010" + "-1234-5678",
    "주민등록번호 형식": "900101" + "-1234567",
    "개인 PC 경로": "C:" + "\\Users\\someone\\Desktop",
}
GUARD = [sys.executable, str(ROOT / "scripts/public_guard.py")]


class Rules(unittest.TestCase):
    def test_detects_each_kind(self):
        for name, text in FAKE.items():
            with self.subTest(name):
                self.assertIn(name, [r for _, r in pg.check_text(f"앞 {text} 뒤", [])])

    def test_allows_normal_text(self):
        for text in ("noreply" + "@anthropic.com", "1+me" + "@users.noreply.github.com", "@toegeun.potato",
                     "2026-12-22_ai-paste-check", "토큰: 쓰지 않는다", "token = load_from_env()"):
            with self.subTest(text):
                self.assertEqual(pg.check_text(text, []), [])

    def test_private_terms_and_paths(self):
        self.assertEqual(pg.check_text("담당 홍길동", ["홍길동"]), [(1, "비공개 단어")])
        for p in (".env", "a/.env.local", "accounts/x/reports/a.json", "DECISIONS.md", "a/assets/shots/1.png"):
            with self.subTest(p):
                self.assertTrue(pg.check_path(p))
        for p in ("README.md", ".env.example", "accounts/x/ops/roles.md", "2026-12-22_x/card_01.jpg"):
            with self.subTest(p):
                self.assertIsNone(pg.check_path(p))

    def test_image_metadata(self):
        exif = b"\xff\xd8\xff\xe1\x00\x0aExif\0\0aa\xff\xda"
        text = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\x01tEXta\0\0\0\0"
        self.assertTrue(pg.check_image(exif))
        self.assertTrue(pg.check_image(text))
        self.assertIsNone(pg.check_image(b"\xff\xd8\xff\xe0\x00\x04aa\xff\xda"))
        self.assertTrue(pg.check_blob("a.zip", b"PK\0\0", []))


class EndToEnd(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        # 훅 안에서 테스트를 돌려도 바깥 저장소를 건드리지 않게 GIT_* 변수를 뺀다
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.git("init", "-q")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t" + "@example.com")
        self.commit("README.md", "ok")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.dir, env=self.env, check=True,
                              capture_output=True, text=True).stdout

    def commit(self, name, text):
        Path(self.dir, name).write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "update")

    def guard(self, *a, stdin=""):
        return subprocess.run([*GUARD, *a], cwd=self.dir, env=self.env, input=stdin,
                              capture_output=True, text=True, encoding="utf-8")

    def test_secret_removed_later_is_still_caught_in_range(self):
        secret = FAKE["GitHub 토큰"]
        self.commit("노트.md", secret)
        self.commit("노트.md", "지움")
        self.assertEqual(self.guard().returncode, 0)
        r = self.guard("--range", f"{self.base}..HEAD")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("노트.md:1", r.stdout)
        self.assertNotIn(secret, r.stdout)
        head = self.git("rev-parse", "HEAD").strip()
        r = self.guard("--pre-push", stdin=f"refs/heads/x {head} refs/heads/x {'0' * 40}\n")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_staged_and_author_email(self):
        Path(self.dir, "a.md").write_text(FAKE["휴대폰 번호"], encoding="utf-8")
        self.git("add", "a.md")
        self.assertEqual(self.guard("--staged").returncode, 1)
        self.git("rm", "-qf", "a.md")
        self.git("config", "user.email", FAKE["이메일 주소"])
        self.commit("b.md", "ok")
        r = self.guard("--range", f"{self.base}..HEAD")
        self.assertEqual(r.returncode, 1)
        self.assertIn("정보", r.stdout)


if __name__ == "__main__":
    unittest.main()
