---
id: private-pipeline-ops
title: "[개인] 파이프라인 운영 규칙 (반복 판정·재작업 방지)"
scope: task
level: MUST
context: private
---

# [개인] 파이프라인 운영 규칙 (반복 판정·재작업 방지)

`/private-feature`·`/private-implement`를 돌리는 메인 세션과 구현·리뷰 에이전트 프롬프트가 따르는 운영 규칙. 한 번 겪은 재작업 라운드를 다음 실행에서 반복하지 않게 하는 것이 목적이다 (SSOT). 스킬 본문에 복제하지 않고 링크로 소비한다.

## 1. 착수 전 환경 점검

- 구현 착수 전에 대상 레포의 설계 저장소 포트·이름이 **이미 점유**됐는지 확인한다(`docker ps`, `lsof -iTCP -sTCP:LISTEN`). 점유되어 있으면 구현 전에 충돌 해소 방식을 사용자에게 묻는다.
- 상주 서비스가 있으면 모든 구현 지침에 "상주 서비스·기존 DB 접속 금지, 접속 대상은 일회용 컨테이너로 고정(fail-closed)"을 선반영한다 ([private-guard-design](./private-guard-design.md)).
- 실행 중인 프로세스·컨테이너·Gradle 데몬은 중지·교체·kill 하지 않는다.

## 2. 구현 지침에 처음부터 싣는 공통 항목

[private-log-safety](./private-log-safety.md), `!!` 전 소스(test·testFixtures 포함) 0건 grep, 약어 변수명 0건, `@Transactional` 위치(UseCase 외 금지)와 어노테이션 제거 변조, 변조 시험(항목별 단독 실행·원복·`git diff` 잔존 0), `red_first` 정직 기록, 소유 경로 밖 수정 금지. 리뷰에서 처음 나올 항목을 **구현 지침 단계에서 선반영**한다.

**반복 부류별 필수 첨부 규칙(로드 누락 방지)** — 구현·리뷰 프롬프트 첫머리에 다음 규칙 파일 경로를 반드시 싣는다: 테스트 약함 → [private-test-strength](./private-test-strength.md) 9~13, 가드 우회·fail-open → [private-guard-design](./private-guard-design.md) "실패를 허용으로 바꾸는 fail-open", 로그 유출 → [private-log-safety](./private-log-safety.md), 소유 경로 위반 → [private-ticket](./private-ticket.md) "상수·문서 갱신 티켓의 소유 경로 선반영", 대기 신호 → 아래 §11.

## 3. 리뷰 프롬프트에 처음부터 싣는 것

- 위협 모델·p-level 판정 기준·정본 문서(샘플 동작 기준 포함)를 **첫 프롬프트에** 명시한다 — 리뷰 도중에 새 기준을 만들어 주지 않는다.
- 재리뷰는 **변경분만** 보게 하고 이전 승인 항목은 회귀 여부만 확인시킨다.
- 같은 부류 지적이 반복되면 §4.

## 4. 같은 부류 지적의 반복 (자동 에스컬레이션)

- 메인 세션은 리뷰가 `REQUEST_CHANGES`를 낼 때마다 지적을 분류해 `runs/<run-id>/FINDINGS-LEDGER.md`에 기록한다(`bin/harness-feedback scan <run-id>`).
- **같은 분류가 2회 나오면**: ① 이후 모든 구현·리뷰 프롬프트에 해당 규칙을 선반영, ② `rules/`에 해당 규칙이 없으면 즉시 추가(§8).
- 가드류는 [private-guard-design](./private-guard-design.md)의 2라운드/3라운드 규칙을 따른다.

## 5. 교차 수정 (소유 밖 파일)

기본은 소유 경로 밖 직접 수정 금지(소유 티켓으로 반환). 아래를 **모두** 만족할 때만 코디네이터가 승인한다: 메서드·파일 **1개 추가**, 기존 시그니처 변경 금지, 같은 티켓에서 그 메서드의 테스트 동반, PR 본문에 명시. 계약을 소비 티켓이 소유하는 경우는 레포 `CLAUDE.md` 공용 소유 절에 1줄 예외를 추가한다. 승인은 SendMessage 지시문에 범위를 적어 준다.

## 6. 빌드·rebase·머지 프로토콜

- **빌드 도중 rebase·checkout 금지** — 결과가 오염된다. 빌드가 끝난 뒤 rebase한다.
- 머지 직전에 `git fetch` 후 **최신 `origin/main` 기준 `clean build` 1회**(exit 0 + 테스트 XML 집계 + 결과 갱신 시각)를 확인한다. 그 사이 `main`이 이동했으면(다른 티켓 머지) rebase 후 다시 한다.
- Gradle 은 슬롯 스크립트(동시 3개 제한)로만 실행하고, 임시 스크립트·로그는 티켓별 접두사를 붙여 충돌을 피한다. Gradle 데몬 중지 금지.

## 7. 증거는 직접 확인한다

에이전트 보고만으로 머지하지 않는다. 빌드 로그 tail(`BUILD SUCCESSFUL`·`exit=0`), 테스트 XML 합계와 **갱신 시각**, `!!` grep, 소유 경로 밖 변경 여부, 변조 로그의 `residual_after_revert`를 메인이 확인한다. 도구 호출 수가 적은 보고도 로그 시각으로 대조한다.

## 8. 티켓 리뷰와 통합 리뷰의 역할

- 티켓 리뷰 체크리스트에 **이음새 항목**을 넣는다: 기본값 불일치(서로 다른 곳이 같은 설정의 기본값을 따로 정의), 데드 분기(구현됐지만 아무도 소비하지 않는 Gateway·플래그), 설계 체인 우회(TDD가 정한 호출 경로를 `@Value` 직접 읽기 등으로 우회), 타 티켓 테스트 헬퍼 결합. 최종 통합 리뷰에서 처음 나오지 않게 한다.
- 최종 통합 리뷰 = PRD 커버리지 표·API↔FE 정합·저장소 전체 grep 불변식·FOLLOWUPS 정합. 전수 Read 가 아니면 `reviewed.skipped`에 정직하게 적는다.

## 9. 운영 영향 동작의 승인 경계

서비스 교체·태그 생성·prod 배포·외부 사이트 수집 시작은 사용자 요청 없이 실행하지 않는다. 사용자가 요청하면 상주 서비스를 건드리지 않는 격리 환경(다른 포트·프로젝트 이름·새 볼륨)을 우선하고, 실행 결과와 영향을 보고한다.

## 10. 규칙 환류 (자동)

- 파이프라인이 끝나면(완료 보고 직전) 메인 세션은 `bin/harness-feedback scan <run-id>`로 반복 분류를 집계하고 `rules/`에 반영한다(사용자 요청 불필요).
- **추가·보강만** 한다 — 기존 규칙의 삭제·완화 금지. 반영 후 `bin/harness lint` 통과를 확인한다.
- 반영 내역(추가·수정한 규칙, 근거 분류·건수)은 완료 보고의 "규칙 환류" 항목에 사후 보고한다.
- 리뷰 지적만이 입력이 아니다 — **사람 개입**(사용자 정정·질문·게이트 반려, `runs/<run-id>/FRICTION.jsonl`)도 F번호마다 처분(memory·하네스 수정·문서 수정·기각)을 남긴다. 처분 누락은 `bin/harness-feedback retro-check <run-id>` 가 잡는다 (`/private-feature` Step 6 축 B).
- 규칙이 이미 있는데 같은 결함이 반복됐다면 **로드 누락**이 원인이다 — 그 결함 부류의 규칙을 어느 프롬프트·스킬 단계에 싣지 않았는지 찾아 스킬·지침을 보정한다.

## 11. 구현자 대기 신호와 결정 전달 (JD 생성 run 반복)

- 구현자는 백그라운드 빌드·시험의 **완료 알림을 받지 못한 채 idle 로 멈추는** 일이 반복된다(한 run 에서 5회 이상). 구현 지침에 "알림을 기다리지 말고 로그 끝줄(`exit=`)·프로세스를 직접 확인"을 처음부터 싣고, 메인은 프로세스 0개·산출물 무변경·마지막 로그 시각을 직접 확인해 5~10분 내 재지시한다. 빌드가 이미 끝났다면 메인이 증거(로그 끝줄·XML 합계·`!!`·소유 밖 diff)를 직접 확인하고 리뷰를 먼저 시작해도 된다.
- 코디네이터 결정(교차 수정 승인·질문 답)은 메시지가 엇갈려 구현자가 못 받는 일이 있다 — 구현자가 같은 질문을 되묻거나 결정과 충돌하는 커밋을 만들면 요약해 재전송하고, 충돌 커밋은 되돌리게 한다. 결정은 FOLLOWUPS 에도 G번호로 기록한다.
- 머지 직전 `mergeable_state` 가 `unstable` 이면 커밋 상태·체크런을 조회해 원인을 확인한다(이 레포는 CI 상태 0건이라 종합 상태만 pending 이고 GitGuardian 체크가 success 면 머지 가능).

## 참고 문서

- [private-log-safety](./private-log-safety.md) · [private-guard-design](./private-guard-design.md)
- [private-code-review-criteria](./private-code-review-criteria.md) · [private-branch-convention](./private-branch-convention.md)
- [COMPLETION-RULE](./COMPLETION-RULE.md)
