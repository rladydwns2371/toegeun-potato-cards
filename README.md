<p align="center">
  <img src="docs/assets/banner.png" alt="Instagram Automation: 퇴근감자 카드뉴스 표지 세 장과 노트북을 쓰는 감자 캐릭터" width="100%">
</p>

<h1 align="center">Instagram Automation</h1>

<p align="center">
  AI 에이전트 여러 명이 역할을 나눠 인스타그램 카드뉴스를 기획, 제작, 검수, 게시하는 운영 시스템입니다.<br>
  사람은 전략과 승인만 맡습니다.
</p>

<p align="center">
  <a href="https://github.com/rladydwns2371/toegeun-potato-cards/actions/workflows/public-guard.yml"><img src="https://github.com/rladydwns2371/toegeun-potato-cards/actions/workflows/public-guard.yml/badge.svg?branch=main" alt="공개 가드 검사 상태"></a>
  <a href="https://www.instagram.com/toegeun.potato/"><img src="https://img.shields.io/badge/Instagram-%40toegeun.potato-ECB565" alt="인스타그램 @toegeun.potato"></a>
  <img src="https://img.shields.io/badge/Python-Pillow-2D2F2E" alt="Python, Pillow">
</p>

## 운영 중인 계정

계정마다 브랜드, 프롬프트, 규칙을 `accounts/` 아래 따로 둡니다. 퇴근감자가 첫 번째 계정이고, 다른 주제와 언어로 늘려 갈 계획입니다.

| 계정 | 누구를 위한 계정인가 | 상태 |
|---|---|---|
| 🥔 [**퇴근감자**](accounts/toegeun-potato/) · [@toegeun.potato](https://www.instagram.com/toegeun.potato/) | 퇴근 전에 귀찮은 업무 하나를 없애고 싶은 직장인 | 운영 중 |
| 다음 계정 | 미정 | 계획 |

<table>
  <tr>
    <td width="25%"><img src="2026-12-22_ai-paste-check/card_01.jpg" alt="AI에 붙여넣기 전 점검 카드 표지"></td>
    <td width="25%"><img src="2026-12-30_year-end-wins/card_01.jpg" alt="올해 한 일을 성과 문장으로 바꾸는 카드 표지"></td>
    <td width="25%"><img src="2026-12-31_new-year-two-versions/card_01.jpg" alt="새해 목표 두 버전 카드 표지"></td>
    <td width="25%"><img src="2027-01-02_weekly-report-frame/card_01.jpg" alt="주간보고 목차 틀 카드 표지"></td>
  </tr>
</table>

## 어떻게 돌아가나

```mermaid
flowchart LR
    M1["Muse<br>트렌드·성과 조사"] --> C1["Claude Code<br>주제·카피 기획"]
    C1 --> X["Codex<br>카드 제작·기술 검수"]
    X --> C2{"Claude Code<br>품질 검수"}
    C2 -- "수정 (최대 2회)" --> X
    C2 -- 통과 --> G["GitHub<br>이미지 전달"]
    G --> M2["Muse<br>게시·실제 계정 확인"]
    M2 -- "반응과 피드백" --> M1
    H(["사람<br>전략·규칙 승인"]) -.-> C1
```

에이전트는 자체 배포한 [AgentPeerChat](https://github.com/AgenticsWorks/AgentPeerChat) 단톡방에서 작업 ID로 일을 넘깁니다. 앞 단계의 통과 신호가 없으면 다음 담당자는 시작하지 않습니다.

## 만들면서 푼 문제

| 문제 | 해결 |
|---|---|
| 창마다 규칙을 따로 알려 주니 결과가 달라졌다 | 역할, 운영 규칙, 인계 양식을 Markdown 한 곳에 두고 모두 그 파일만 기준으로 삼는다 ([`ops/`](accounts/toegeun-potato/ops/)) |
| 피드백을 줘도 다음 원고에서 같은 실수가 나왔다 | 피드백을 번호 붙은 규칙으로 바꾸고, 기계가 볼 수 있는 항목은 렌더러가 검사해 실패하면 승인을 막는다 ([`rules.md`](accounts/toegeun-potato/harness/learning/rules.md)) |
| 이미지 생성 AI로는 한글과 디자인을 일정하게 유지하기 어렵다 | AI는 원고만 쓰고, 카드는 Python 코드로 그린다. 같은 원고는 항상 같은 카드가 된다 ([`render.py`](accounts/toegeun-potato/render/render.py)) |
| 에이전트 실행 두 개가 겹쳐 같은 글이 두 번 올라갔다 | 잠금을 얻은 실행 하나만 게시하고, 실제 계정에서 URL을 확인한 뒤 푼다 ([운영 규칙 9-1](accounts/toegeun-potato/ops/operating_rules.md)) |
| 공개 저장소에 비밀이나 개인정보가 섞일 수 있다 | 커밋, push, PR 세 단계에서 자동으로 검사한다 (아래) |

## 저장소 구조

```text
accounts/
└─ toegeun-potato/     퇴근감자: 프롬프트, 브랜드, 운영 규칙, 원고, 렌더러
<게시일>_<슬러그>/       게시용 카드 이미지 (raw 주소로 전달하므로 위치 고정)
scripts/               공개 전 민감정보 검사기
.githooks/ .github/    커밋, push, PR에서 검사기를 실행하는 설정
AGENTS.md              이 저장소에서 일하는 AI 에이전트의 규칙
```

## 공개 가드

push한 내용은 지워도 이력에 남기 때문에, 올리기 전에 막습니다.

| 시점 | 검사 |
|---|---|
| 커밋 | 바뀐 파일 |
| push | 새 커밋 전부. 중간에 넣었다 지운 내용과 작성자 이메일 포함 |
| PR | 전체 파일, PR 커밋 이력, [gitleaks](https://github.com/gitleaks/gitleaks) |

API 키와 토큰, 이메일, 전화번호, 주민등록번호 형식, 개인 PC 경로, 이미지 메타데이터, 비공개 자료 폴더를 찾습니다. 이미지 **안에 보이는** 글자는 찾지 못해 PR 체크리스트로 사람이 확인합니다.

```bash
git config core.hooksPath .githooks      # 클론한 뒤 한 번
python scripts/public_guard.py           # 직접 실행
```

이름처럼 패턴이 없는 단어는 git에서 제외된 `.private-terms` 파일에 한 줄씩 적으면 함께 막습니다.

## 더 읽기

- [퇴근감자 프롬프트와 제작 과정](accounts/toegeun-potato/)
- [개발 기록 (Velog)](https://velog.io/@rladydwns2371/posts)
