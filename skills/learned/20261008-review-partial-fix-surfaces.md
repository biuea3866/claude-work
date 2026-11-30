# 제안 — `#review-partial-fix-surfaces` (2개 run 반복)

## 근거 run
- `runs/private-implement/20261007-orca-session-dashboard/retro.md` — 1회차 지적의 부분 반영이 2회차 p0·p1 로 재등장, 접두사 매칭 지적을 좁게 고쳐 5회차 재지적
- `runs/private-implement/20261007-orca-dashboard-history/retro.md` — 리다이렉션(`2>` → `output>file`)·완료 판정(히스토리만 수정, 카드 미수정) 이 회차마다 인접 경로로 재지적 → 리뷰 상한 도달

## 현상
- 재현 테스트(RED)가 리뷰 지적 문장의 예시 1개만 고정 → GREEN 이 그 예시만 막음 → 다음 리뷰가 같은 결함 계열의 인접 입력으로 재지적.
- 같은 판정을 쓰는 다른 호출처(카드 vs 히스토리)를 함께 고치지 않음.

## 수정안
1. `skills/private-implement/SKILL.md` Step 6 지적 라우팅에 명시: "동작 결함 지적의 재현 테스트는 지적 예시 + **결함 계열의 변형 최소 2개**(경계·인접 문법·다른 호출처)를 포함한다."
2. `agents/private-test-author.md` 재현 테스트 규칙에 "같은 판정 함수를 쓰는 모든 공개 호출처에서 동일 입력 일관성 검사" 추가.
3. 자연어 판정(완료·후속)처럼 반례가 무한한 규칙은 Step 1 사용자 게이트에서 "결정적 신호로 좁히는 안"을 함께 제시.

## 반영 절차
- 사용자 승인 후 `~/.harness` 별도 브랜치·PR.
