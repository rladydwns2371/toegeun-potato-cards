<p align="center"><img src="design/character/cutout/00_base.png" alt="둥근 안경을 쓴 감자 캐릭터" width="200"></p>

<h1 align="center">퇴근감자</h1>

<p align="center">퇴근 전에 귀찮은 업무 하나를 없애고 싶은 사람을 위한 카드뉴스<br>
<a href="https://www.instagram.com/toegeun.potato/">@toegeun.potato</a> · <a href="../../README.md">Instagram Automation</a>의 첫 번째 계정</p>

## 프롬프트와 규칙

| 무엇 | 파일 |
|---|---|
| 카드뉴스 원고 작성 스킬 | [`harness/skills/toegeun-card-draft`](harness/skills/toegeun-card-draft/SKILL.md) |
| 인사이트 분석 스킬 | [`harness/skills/toegeun-insights-review`](harness/skills/toegeun-insights-review/SKILL.md) |
| 캐릭터 포즈 생성 프롬프트 | [`design/character_prompts_gemini.md`](design/character_prompts_gemini.md) |
| 기술 조사 프롬프트 | [`research/prompts/03_tech_feasibility.md`](research/prompts/03_tech_feasibility.md) |
| 피드백에서 나온 규칙과 사례 | [`harness/learning`](harness/learning/) |
| 에이전트 역할, 승인 게이트 | [`ops/roles.md`](ops/roles.md) |
| 하루 업무 흐름, 인계 양식 | [`ops/pipeline_daily.md`](ops/pipeline_daily.md) |
| 캐릭터 명세, 원고 형식 | [`design/character.md`](design/character.md), [`design/draft_format.md`](design/draft_format.md) |

## 한 편이 만들어지는 과정

`2027-01-02_weekly-report-frame`을 예로 들면 이렇습니다.

1. **기획서:** Claude Code가 주제, 근거, 카드별 문구를 정합니다. → [기획서](drafts/DAILY-2027-01-02_weekly-report-frame.plan.md)
2. **원고:** Codex가 렌더러가 읽는 Markdown으로 옮깁니다. → [원고](drafts/2027-01-02_weekly-report-frame.md)
3. **카드:** 렌더러가 규칙을 검사하고 1080×1350 이미지를 그립니다. → [카드 7장](../../2027-01-02_weekly-report-frame/)

<table>
  <tr>
    <td width="25%"><img src="../../2027-01-02_weekly-report-frame/card_01.jpg" alt="표지: 매주 쓰던 보고서, 목차가 먼저 잡혀 있어요"></td>
    <td width="25%"><img src="../../2027-01-02_weekly-report-frame/card_02.jpg" alt="주간보고 정리 전후 비교"></td>
    <td width="25%"><img src="../../2027-01-02_weekly-report-frame/card_04.jpg" alt="반복 업무를 순서대로 적는 방법"></td>
    <td width="25%"><img src="../../2027-01-02_weekly-report-frame/card_06.jpg" alt="그대로 복사하는 문장"></td>
  </tr>
</table>

## 직접 렌더해 보기

Python 3.11과 Pillow에서 확인했습니다.

1. Google Fonts에서 [Jua](https://fonts.google.com/specimen/Jua)와 [Black Han Sans](https://fonts.google.com/specimen/Black+Han+Sans)를 받아 `assets/fonts/`에 `Jua-Regular.ttf`, `BlackHanSans-Regular.ttf`로 넣습니다.
2. 이 폴더에서 실행합니다.

```bash
pip install pillow
python render/render.py drafts/2027-01-02_weekly-report-frame.md
```

결과는 `output/<id>/`에 카드, 캡션, 검사 보고서로 나옵니다.

## 공개하지 않는 것

의사결정 기록(`DECISIONS.md`), 게시 로그, 성과 수치, 조사 결과, 수익화 자료는 로컬에만 둡니다. 문서에 나오는 `D-`, `O-`, `H-` 번호는 그 기록의 번호입니다. 다른 회사의 로고와 앱 화면도 올리지 않아서, 실제 도구를 소개한 원고(`tool-*`)는 이미지를 따로 받아야 렌더됩니다.
