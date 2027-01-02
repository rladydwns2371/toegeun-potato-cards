# 학습 자료

실제 게시 결과에서 배운 것을 GPT/Codex가 다음 원고에 쓰도록 모아 둔다.

- `rules.md`: 규칙 원본 (R-번호). 새 규칙은 여기 먼저 추가한다.
- `cases/YYYY-MM-DD_<id>.md`: 게시물 하나에서 배운 것. 아래 형식.

```markdown
# <id> (<게시 링크>)
- 형식: 캐러셀 N장 / 릴스 N초
- 좋았던 점: …
- 문제: [R-xx] … (규칙 ID를 붙인다. 새 문제면 rules.md에 규칙 추가)
- 고친 예: 전 … → 후 …
- 출처: 사용자 피드백 / Muse 피드백 / 인사이트 (날짜)
```

## 넣는 경로
- 사용자 피드백: 채팅으로 Claude에게 주거나 `publish.py feedback <id> … [--rule]` (approvals.md에 기록)
- Muse의 하루 한 번 피드백 프롬프트: 사용자가 Claude에게 붙여 주면 Claude가 사례·규칙으로 가공해 여기 넣는다
- Claude가 주 1회 approvals.md의 `--rule` 피드백을 rules.md·스킬·검수 코드로 옮긴다

## GPT/Codex가 읽는 순서
1. `rules.md` 전체 2. `cases/` 최근 5개 3. approvals.md 최근 피드백 4. 최근 주간 회고 (`reports/weekly/`). 일일 수치는 원고 방향에 쓰지 않는다 (D-31)
