---
name: private-feature
description: 개인 프로젝트 풀 파이프라인 — PRD 작성→검수→시니어 설계(be 먼저, fe/dba 병렬)→pm 정합 검증→구현 지휘(wave 병렬)→리뷰→PR 자동머지→AC 충족 확인→작업 정리(문서 드리프트·사람 개입 처분·규칙 환류). 요구사항 텍스트 또는 기존 PRD 경로를 인수로 받는다. 사용자 게이트 2회(PRD 승인, 설계 승인). 가벼운 작업은 /private-implement.
user-invocable: true
requires: L2
roles: [prd.author, prd.review, design.be, design.fe, design.db, design.review, plan.coordinate, implement.be, implement.fe, implement.mysql, implement.mongodb, implement.kafka, implement.redis, review.code, review.infra, qa]
---

요구사항: $ARGUMENTS

현재 디렉토리: !`pwd`
개인 프로젝트 마커: !`[ -f "$(git rev-parse --show-toplevel 2>/dev/null)/.claude/private-project" ] && echo "OK" || echo "없음 — 개인 프로젝트가 아니면 이 파이프라인을 쓰지 않는다"`

라우팅 (roles.json active_profile 해석):
!`~/.harness/bin/harness role --compact prd.author prd.review design.be design.fe design.db design.review plan.coordinate implement.be implement.fe review.code review.infra qa`

---

## 실행 규약 (모든 단계 공통)

단계는 **role** 로만 지정한다. 구체 agent·모델·런타임은 `roles.json` 이 정한다 — 스킬에 하드코딩하지 않는다.

- 위 라우팅 표의 `invoke` 를 **그대로** 실행한다. `claude/*` 는 `Agent(...)`, `codex/*` 는 Bash 로 `codex exec`(페르소나를 stdin 으로 주입).
- 표에 없는 role 이 필요하면 `~/.harness/bin/harness role <role>` 로 해석해 쓴다. 임의로 agent 를 고르지 않는다.
- `codex exec` 는 별도 세션이라 컨텍스트를 물려받지 않는다 — **입력 파일 경로·산출 경로·계약을 프롬프트에 전부 적는다.** 산출물은 파일로 받고, 경로를 다음 단계 프롬프트에 넘긴다.
- **codex 백그라운드 실행** — `run_in_background` 로 띄운 Bash 의 foreground 프로세스가 `codex exec` 자체여야 한다. 안에서 `&` 로 다시 띄우면 바깥 셸이 즉시 끝나 "completed" 알림이 시작 직후 오고 실제 완료 때는 알림이 없다. 끝에 `&` 를 붙이지 않고, 실행 직후 `pgrep -f "codex exec"` 로 생존을 확인한다. 병렬은 한 메시지에서 Bash 를 여러 번 호출해 만든다.
- `<worktree>` 는 그 단계가 작업할 디렉토리다 (문서 단계는 산출물 저장 루트, 구현 단계는 해당 티켓 worktree).
- codex 는 서브에이전트를 스폰할 수 없다(L1). **wave 병렬·fanout 은 메인 세션이 소유**하고, codex 단계는 단발 호출로 소비한다.
- **규칙 선반영 (재작업 라운드 방지)** — 모든 `implement.*`·`review.*` 프롬프트에 [private-pipeline-ops](../../rules/private-pipeline-ops.md) §2·§3 의 공통 항목을 **처음부터** 싣는다. 구현: [private-log-safety](../../rules/private-log-safety.md)(+logger 호출 grep 첨부)·[private-test-strength](../../rules/private-test-strength.md)·`!!`/약어/`@Transactional` 변조·소유 경로, 재구현이면 [private-reimplementation-parity](../../rules/private-reimplementation-parity.md), 안전 가드면 [private-guard-design](../../rules/private-guard-design.md)(위협 모델 한 줄 포함). 리뷰: 위협 모델·p-level 판정 기준·정본 문서를 첫 프롬프트에 명시하고 재리뷰는 변경분만 본다. 리뷰 중간에 새 판정 기준을 만들어 주지 않는다.

## 구현 리뷰 횟수 제한 및 회고

- 티켓별 구현 리뷰(`review.code` 또는 `review.infra`)는 **총 1회**만 실행한다. PR 단계의 중복 리뷰, 수정 후 재리뷰, 같은 범위를 후속 티켓으로 포장한 재리뷰는 금지한다. 이 규칙은 아래 반복 리뷰 지침보다 우선한다.
- 첫 리뷰 지적은 구현자가 보완하고, 기존 지적별 수정 근거·테스트 raw 출력·exit code로 확인한다. 새 리뷰어 호출이나 추가 지적 발굴은 하지 않는다.
- `REQUEST_CHANGES`를 임의로 `PASS`로 변경하지 않는다. 최초 verdict를 보존하고 수정 확인 결과를 별도로 기록한다. 미해결 결함 또는 실패한 필수 테스트가 있으면 머지·다음 wave를 보류하고 사용자에게 보고한다. 지적이 해결되고 기존 머지 게이트를 충족하면 재리뷰 없이 진행한다.
- PRD·설계 검수, Step 5의 최종 AC 충족 평가, prod QA는 별도 목적의 평가로 유지한다. 최종 AC 평가를 티켓 코드 재리뷰로 확대하지 않는다.
- 리뷰마다 티켓 ID, 시작·종료 시각, 소요 시간, 실행 횟수(최대 1), 최초 verdict, 지적별 등급·근거·수정·검증·미해결 사유를 파일로 남긴다. 시간 미측정은 미측정으로 표기한다.
- Step 6 `RETRO.md`에 `## 구현 리뷰 회고`를 추가한다. 위 기록과 지연 원인, 예방 지침 및 반영 파일을 포함한다. 미해결 결함을 회고 기록만으로 종결하지 않는다.
- 이번 정책 변경 근거: 사용자가 구현 리뷰 장기화를 보고함. 실제 소요 시간과 반복 횟수는 미측정이며 병목 원인은 아직 확정하지 않음. 예방 지침은 티켓별 리뷰 1회 및 PR 중복 리뷰 제거.

## 실행 상태 관리 (runs/)

상태는 **메인 세션이 기억하지 않는다** — `~/.harness/bin/harness run` 이 소유한다. 어느 노드가 열렸는지·계약을 통과했는지는 `runs/<run-id>/state.json` 이 정본이다.

| 시점 | 명령 |
|---|---|
| 시작 | `~/.harness/bin/harness run new orchestration/private-feature.json --objective "<앱 카테고리> / <기능명>" --level <L1\|L2>` |
| **무인 병렬 실행 (기본)** | `~/.harness/bin/harness run dispatch` — 열린 노드를 **실제로 동시 실행**하고 계약 검증까지 자동 ([ADR 0005](../../docs/decisions/0005-dispatcher-execution-layer.md)) |
| 실행 계획만 확인 | `~/.harness/bin/harness run dispatch --dry-run` — LLM 호출 0 |
| 티켓 wave (구현 단계) | `~/.harness/bin/harness run wave --repo <대상 레포> [--plan-only]` — 티켓별 워크트리 확보 후 병렬 |
| 손으로 부를 때 | `~/.harness/bin/harness run next` — 열린 노드와 그 `invoke` 를 그대로 실행 |
| 단계 완료 (손으로 부른 경우) | `~/.harness/bin/harness run done <node> --result <runs/.../result.json>` |
| 사용자 게이트 | `~/.harness/bin/harness run gate <node> --approve` / `--reject "<사유>"` |
| 실패 | `~/.harness/bin/harness run fail <node> --reason "<사유>" --kind <error\|contract_violation>` |
| 재개·현황 | `~/.harness/bin/harness run status` |
| 런타임 예산 게이트 | `~/.harness/bin/harness run budget --approve` / `--reject` |

- **계약 위반이면 `run done` 이 거부된다.** 지적을 담당 role 에게 넘겨 보완한 뒤 다시 보고한다 — 조용히 통과시키지 않는다.
- 구현 리뷰의 자동 재시도는 0회다. `REQUEST_CHANGES` 시 최초 verdict와 지적을 보존하고 위 1회 제한 절차로 수정·검증한다. PRD·설계 검수의 재시도는 유지한다.
- **병렬은 기계가 강제한다.** `run dispatch` 가 같은 wave 를 동시에 띄운다. `run next` 로 손수 부를 때만 "한 메시지에서 동시 스폰" 규율이 필요하다 — 그때도 직렬로 흐르면 `/private-wave-audit` 이 사후에 잡는다.
- 티켓 fanout·wave 순서는 `plan` 산출물의 `depends_on` 에서 엔진이 만든다 — 순서를 손으로 관리하지 않는다.
- **`host` 런타임 노드는 디스패처가 실행하지 않는다** (부를 subprocess 가 없다). `run dispatch` 가 "수동 실행 필요"로 보고하면 현재 세션에서 직접 수행하고 `run done` 으로 보고한다.
- **같은 wave 의 티켓 소유 경로가 겹치면 `run wave` 가 실행 전에 막는다** — 병렬 실행이 곧 머지 충돌이다. 티켓을 다른 wave 로 나눈다.
- **런타임 예산 게이트가 뜨면 디스패치를 멈춘다.** codex 주간 사용량이 80% 를 넘으면 `run next` 가 invoke 대신 게이트를 출력한다. 사용자에게 사용량·리셋 시각과 "전환 시 교차 리뷰 이점을 잃는다"는 트레이드오프를 보고하고 `--approve`(남은 노드를 claude-only 로) / `--reject`(현행 유지) 를 받는다. 임의로 결정하지 않는다 ([ADR 0004](../../docs/decisions/0004-runtime-budget-failover.md)).

개인 프로젝트 전용 heavy 파이프라인. 메인 세션은 오케스트레이션만 하고, 산출물은 전부 서브에이전트가 만든다. 산출물 저장 루트: `/Users/biuea/Desktop/dpdpdndn/프로젝트/{앱 카테고리}/`.

## Step 0 — 전제 확인

- 마커가 없으면 중단하고 안내한다 (`touch .claude/private-project` + 커밋).
- 앱 카테고리가 인수에서 특정되지 않으면 저장 루트의 디렉토리 목록을 보여주고 사용자에게 확인한다.
- 인수가 기존 PRD 경로면 Step 1을 건너뛰고 Step 2부터 시작한다.
- **환경 점검** ([private-pipeline-ops](../../rules/private-pipeline-ops.md) §1) — 설계 저장소 포트·이름이 이미 점유됐는지(`docker ps`, `lsof -iTCP -sTCP:LISTEN`) 확인한다. 상주 서비스가 있으면 구현 전에 사용자에게 충돌 해소 방식을 묻고, 모든 구현 지침에 "상주 서비스 접속 금지·접속 대상 일회용 컨테이너 고정(fail-closed)"을 싣는다. 실행 중인 프로세스·컨테이너·Gradle 데몬은 건드리지 않는다.

## Step 1 — PRD

1. **role `prd.author`** — 요구사항 전달. 질문 목록이 반환되면 **사용자에게 그대로 전달**하고 답변을 받아 재실행한다 (가정 금지).
2. **role `prd.review`** — PRD 경로 전달. `NEEDS_REVISION`이면 지적 목록을 writer에게 넘겨 보완 → 재검수 (최대 2회, 이후 사용자 에스컬레이션).
3. **게이트 ① (사용자 승인)** — PRD 경로·Goals/Non-Goals·P0 요구사항·검수 결과를 요약 보고하고 설계 진행 승인을 받는다.

## Step 2 — 설계 (be 먼저 → fe/dba 병렬)

1. **role `design.be`** — PRD 경로 전달. TDD + BE 티켓 + API 계약 산출.
2. senior-be 완료 후 **동시 실행** (`run dispatch` 가 두 노드를 함께 띄운다. 손으로 부르면 한 메시지에서 동시 스폰):
   - **role `design.fe`** — PRD + BE TDD 경로 (API 계약 소비, FE 설계 + FE 티켓)
   - **role `design.db`** — PRD + BE TDD 경로 (도메인 모델 소비, DB 설계) — 테이블 변경이 없으면 스킵
3. **role `design.review`** — 전 설계·티켓의 PRD 정합 검증. `NEEDS_REVISION`이면 지적을 해당 시니어에게 넘겨 보완 → 재검증 (최대 2회).
4. **게이트 ② (사용자 승인)** — 설계 문서 경로·채택 방안·티켓 DAG(wave 너비 분포)·무중단 배포 시나리오를 요약 보고하고 **구현 진행 승인**을 받는다. 이 승인은 구현→리뷰→PR→자동머지까지의 자동 진행을 포함한다.

## Step 3 — 구현 (승인 후 자동)

1. **role `plan.coordinate`** — 설계·티켓 전체 경로 전달. tpm이 통합 DAG 작성 후:
   - `run wave --repo <대상 레포> --plan-only` 로 티켓 wave 분포·소유 충돌을 먼저 확인한다. 모든 wave 너비가 1~2면 직선형 DAG — 분해 실패이므로 재분해를 senior 에게 돌린다.
   - `run wave --repo <대상 레포>` 로 티켓별 워크트리를 확보하고 wave 단위 병렬 실행한다. 인프라 티켓(`implement.mysql`/`mongodb`/`kafka`/`redis`)이 선행 wave에 오도록 `depends_on` 이 잡혀 있어야 한다.
   - wave 마다 role `review.code`(코드) / `review.infra`(인프라) 게이트를 통과시킨다. `REQUEST_CHANGES` 면 자동 재리뷰 없이 위 1회 제한 절차로 수정·검증한다.
   - 티켓 실패·worker 중단·질문·외부 의존 대기 또는 wave 종료 시 [private-pipeline-ops §12](../../rules/private-pipeline-ops.md#12-티켓-보류-중-독립-작업의-지속)를 적용해 상태 기록·DAG 재평가·후속 착수·worker 정리를 수행한다. 위 구현 리뷰 절의 다음 wave 보류 범위도 §12를 따른다.
2. 메인 세션은 tpm의 진행 보고(도메인 × wave × 티켓 표)를 사용자에게 중계한다. 게이트를 막는 실패는 즉시 보고.
3. **반복 지적 자동 감지 (사용자 요청 불필요)** — 리뷰가 `REQUEST_CHANGES` 를 낼 때마다 `~/.harness/bin/harness-feedback scan <run-id> --write` 로 `runs/<run-id>/FINDINGS-LEDGER.md` 를 갱신한다. 같은 부류가 **2회**(서로 다른 티켓 2곳 또는 같은 티켓 2라운드) 나오면 ① 이후 모든 구현·리뷰 프롬프트에 해당 규칙을 선반영하고 ② `rules/` 에 그 부류 규칙이 없으면(`RULE_MISSING`) 즉시 추가한다([private-pipeline-ops](../../rules/private-pipeline-ops.md) §4·§10). 안전 가드류는 [private-guard-design](../../rules/private-guard-design.md) 에스컬레이션을 따른다 — 같은 부류 **2라운드 연속**이면 패턴 추가를 멈추고 구조 방식으로 전환, **3라운드 이상**이면 구현을 멈추고 사용자에게 방향을 확인한다.
4. 머지 직전 [private-pipeline-ops](../../rules/private-pipeline-ops.md) §6·§7 — 빌드 도중 rebase 금지, 최신 `origin/main` 기준 `clean build` 1회와 증거(로그·XML 집계·갱신 시각·`!!` grep·소유 경로) 직접 확인, 에이전트 보고만으로 머지하지 않는다.

## Step 4 — 마무리 (자동)

브랜치 전략은 [private-branch-convention](../../rules/private-branch-convention.md)을 따른다 — **`origin/main` 기준 숏텀 티켓 브랜치를 각자 `main`으로 머지**한다. 전체 기능을 하나의 장수명 피처 브랜치에 모아 마지막에 통째로 머지하지 않는다.

각 티켓 브랜치마다 (senior가 wave 지휘 중 순차 처리):
1. 변경 모듈 테스트를 실제 실행해 exit 0 확인 후 push — `git push ... # tests-passed`.
2. `gh pr create --base main` 로 PR 생성 (제목: `[티켓ID] - <type> : 제목`, 본문: PRD·TDD 링크 + 변경 요약).
3. 티켓의 1회 리뷰 결과를 PR에 재사용한다. p0~p3 전부 반영 여부를 지적별 수정 근거·테스트 출력으로 확인하고 기존 머지 게이트 통과 후 `gh pr merge --squash --auto # p3-reflected` 실행. 미해결이면 보류·보고하며 재리뷰하지 않는다. 머지 후 티켓 브랜치 삭제.
4. **`main` 머지 = dev 배포** — 여기까지가 이 파이프라인의 범위다. 여러 티켓을 원자적으로만 릴리즈해야 하는 피치 못할 경우에만 피처 브랜치를 쓰되 base는 `main`, 근거를 PR에 남긴다.

## Step 5 — 요구사항 충족 확인 (자동)

티켓 리뷰는 "티켓 단위 코드 품질"만 본다. 기능 전체가 **PRD 의 AC 를 실제로 충족했는지**는 마지막 티켓이 머지된 뒤 여기서 한 번 본다. 이 단계가 [private-pipeline-ops](../../rules/private-pipeline-ops.md) §8 의 "최종 통합 리뷰"다.

1. **두 role 을 동시에 실행**한다. 프롬프트에는 PRD·TDD·티켓·머지된 PR 목록 경로만 싣고, **세션의 설계 경위는 넣지 않는다** — 작성자 편향을 격리하는 게 목적이다.

   | 축 | role | 판정 |
   |---|---|---|
   | 1. AC 충족 | `design.review` | PRD 세부 정책의 User Story·AC 항목마다 충족/미충족 + 근거(`파일:라인` 또는 테스트명). **PRD 커버리지 표**로 낸다 |
   | 4. 배포 의존성 | `design.review` | TDD Release Scenario 의 배포 순서(스키마 먼저/코드 먼저)·피처 플래그가 머지 순서와 맞는가 |
   | 5. 롤백 | `design.review` | 단계별 롤백 지점(플래그 OFF·역방향 DDL)이 실제 코드·마이그레이션에 존재하는가 |
   | 2. 테스트 커버 | `review.code` | AC 마다 대응 테스트가 있는가(scenario 레벨 포함). 티켓 경계를 넘는 흐름의 테스트 공백 |
   | 3. 사이드 이펙트 | `review.code` | API↔FE 계약 정합, 저장소 전체 grep 불변식, 티켓 사이 이음새(기본값 불일치·데드 분기) |

2. 미충족·p0~p2 가 있으면 **후속 티켓**(`{접두사}-NN`)을 만들어 Step 3 으로 되돌린다 — 이미 `main` 에 머지된 상태이므로 되돌리기가 아니라 보강이다. 보강 티켓도 같은 리뷰·머지 경로를 탄다. 보강 후 이 단계를 **변경분만** 다시 확인한다.
3. 결과를 사용자에게 한 번 게시한다 — AC 항목별 충족/미충족 + 근거, 후속 티켓 목록.

## Step 6 — 작업 정리 + 규칙 환류 (자동, 사용자 요청 불필요)

Step 5 가 통과하면 **완료 보고 직전에** 메인 세션이 스스로 수행한다. 사용자가 "수정해 줘" 라고 요청하길 기다리지 않는다. 입력은 기억이 아니라 **파일**이다 — 리뷰 지적(`FINDINGS-LEDGER.md`)은 에이전트끼리의 신호이고, 사람이 끼어든 지점(`FRICTION`)은 AI 가 못 알아들었거나 컨텍스트가 없던 지점이다. 산출은 **세 축이며 모두 필수**다.

**사람 개입 수집** — `harness run new` 시점에 훅(`private-friction-bind`)이 이 세션을 run 에 바인딩하고, 이후 사용자 프롬프트는 훅(`private-friction-log`)이 `runs/<run-id>/FRICTION.jsonl` 에 자동으로 쌓는다. 다른 세션에서 run 을 이어받으면 먼저 `~/.harness/bin/harness-feedback bind <run-id>` 를 실행한다(바인딩은 훅이 그 명령을 보고 만든다 — 세션 id 를 직접 다루지 않는다).

### 축 A — 문서 드리프트 (코드 변경이 유발)

- 이번 기능이 추가·제거한 엔드포인트·토픽·엔티티·설정 키를 대상 레포 `CLAUDE.md`·`AGENTS.md`·`docs/`·`.http` 샘플·앱 카테고리 문서 전반에 grep 해 갱신 대상을 찾는다. 개수·목록을 단언하는 문서(API 개수·route 수)는 특히 본다.
- 갱신 대상이 있으면 **실제로 수정**한다 — 티켓 PR 은 이미 머지됐으므로 `origin/main` 기준 별도 브랜치 `docs/<기능명>-drift` 에서 `[NO-TICKET] - docs : ...` PR 1개로 올리고 Step 4 와 같은 리뷰·머지 경로를 탄다.
- 문서는 최종 상태만 적는다 — "~로 이관됨"·"이후 더 이상 ~" 같은 이력 서술은 넣지 않는다(이력은 PR·커밋이 담당). 코드가 다른 배포 단위로 옮겨 갔으면 항목을 지우지 않고 담당 컴포넌트만 고친다.
- 갱신 대상이 없으면 "드리프트 없음" + grep 근거(명령·매치 0건)를 남긴다.

### 축 B — 컨텍스트 갭 (사람 개입이 유발)

1. `~/.harness/bin/harness-feedback friction <run-id> --write` — 사용자 프롬프트와 게이트 반려 사유가 `F1..Fn` 목록(`FRICTION.md`)으로 나온다. 최근 run 3건의 `RETRO.md` 경로도 함께 나온다.
2. **F번호 1건마다 처분 1개를 강제**한다. 처분 없는 F번호를 남기지 않는다.

   | 처분 | 대상 | 반영 |
   |---|---|---|
   | `memory` | 사용자 취향·사실처럼 개인 자산으로 남길 것 | 즉시 memory 에 write (승인 불요) |
   | `하네스 수정` | `rules/`·`skills/`·`agents/`·`roles.json` 의 누락·오류 | `~/.harness` 에 실제 수정 (아래 원칙) |
   | `문서 수정` | 대상 레포 문서의 누락 | 축 A 의 docs PR 에 포함 |
   | `기각` | 이번 한정 일회성 대화 | 사유 1줄 |

3. 최근 `RETRO.md` 3건을 읽어 **미반영으로 남은 제안을 재게시**한다(제안 증발 방지).

### 축 C — 리뷰 지적 환류

1. `~/.harness/bin/harness-feedback scan <run-id> --write` 로 반복 부류를 집계한다(종료 코드 3 = 규칙 없는 반복 부류, 4 = 규칙은 있는데 반복).
2. **`RULE_MISSING`** — 해당 부류의 규칙을 `rules/` 에 추가한다(실제 지적 사례 근거, 개조식 규칙 문체, README 목록·`private-code-review-criteria` 로드 목록 등록). 분류 정규식이 틀렸으면 `harness-feedback` 의 `CLASSES` 를 보정한다.
3. **`LOAD_MISS`** — 규칙이 있는데 반복됐다. 그 규칙이 어느 프롬프트·스킬 단계에 실리지 않았는지 찾아 이 스킬(`SKILL.md`)·구현 지침을 보정한다.
4. 미분류(`other`) 중 3건 이상 비슷한 지적이 있으면 새 부류 후보로 판단해 규칙화한다.
5. 반영 후 `~/.harness/bin/harness lint` 가 오류 0 이어야 한다. 실패하면 되돌리고 보고한다.
6. **추가·보강만** 한다 — 기존 규칙의 삭제·완화는 사용자 승인 없이 하지 않는다. 생성물(`~/.claude/CLAUDE.md`·`settings.json`)은 직접 고치지 않는다.
7. 이 스킬(`SKILL.md`)·`rules/` 를 고쳤으면 `~/.harness/bin/harness lint` 로 확인한다. 설치본(프로파일 skills)은 하네스 원본을 가리키므로 별도 복사가 필요 없다(`build --install` 은 settings·훅까지 재생성하므로 스킬 반영 목적으로 실행하지 않는다).
8. 반영 내역(추가·수정한 규칙·근거 부류·건수)을 완료 보고의 "규칙 환류" 항목에 **사후 보고**한다.

### 반영 원칙 — 기본은 "포함"이다 (opt-out)

- 이 단계는 제안서를 쓰는 단계가 아니라 **변경을 만드는 단계**다. 축 A·B·C 의 수정을 실제로 적용한다. `~/.harness` 수정은 격리 worktree 에서 커밋한다(전역 지침 §5).
- 완료 보고에는 **적용한 diff·커밋**을 게시한다. 사용자가 **거부한 항목만 되돌린다**(`git revert`). 승인을 기다리지 않는다.
- 기존 규칙의 삭제·완화는 예외다 — 사용자 승인 없이 하지 않는다(위 6).

### 산출물·검증 게이트 (없으면 Step 6 미완료)

`runs/<run-id>/RETRO.md` 를 Write 한다. 포함: `## 축 A` 섹션(갱신 파일·docs PR 또는 "드리프트 없음" 근거), `## 축 B` 섹션(`| F번호 | 입력 요약 | 처분 | 반영(커밋·파일·사유) |` 표), `## 축 C` 섹션(FINDINGS-LEDGER 요약·추가한 규칙), 재게시한 미반영 제안.

완료 보고 전에 반드시 확인한다. 실패면 Step 6 을 다시 수행한다.

```bash
~/.harness/bin/harness-feedback retro-check <run-id>   # 0 = 축 A 섹션 + 모든 F번호 처분 존재
~/.harness/bin/harness lint                            # 오류 0
~/.harness/bin/harness-feedback unbind <run-id>        # 통과 후 바인딩 해제 (FRICTION.jsonl 은 보존)
```

## prod 배포 (별도 요청 시)

prod 배포는 자동 진행하지 않는다 — 사용자가 요청하면 **role `qa`**를 먼저 실행한다 (dev 실구동 E2E + 회귀). **verdict PASS 없이 prod 배포 금지**, FAIL이면 버그 리포트를 담당 implementer에게 넘겨 수정 → QA 전체 재실행.

## 완료 보고

> 완료 단언은 `rules/COMPLETION-RULE.md` §1~4를 모두 충족해야 한다.

```
## /private-feature 결과: {in-progress | 완료}
- PRD / TDD / 설계 / 티켓: {경로들}
- 구현: {wave × 티켓 완료 표}
- 리뷰: {verdict 이력}
- PR: {URL, 머지 여부 + raw 출력}
- AC 충족: {Step 5 PRD 커버리지 표 — 충족 n / 전체 m, 후속 티켓}
- 작업 정리: {RETRO.md 경로, 축 A docs PR 또는 "드리프트 없음", 축 B F번호 처분 집계(memory/하네스 수정/문서 수정/기각), retro-check raw 출력}
- 규칙 환류: {Step 6 축 C 에서 추가·보강한 rules·SKILL.md, 근거 부류·건수 / 없음}
- 미해결: {있으면}
```

### 구현·리뷰 직전 로드 계약
실제 전송 prompt와 runner 생성 receipt를 같은 preflight로 검증한다. 규칙 ID·원본·hash·필수 절 불일치는 dispatch 전에 차단한다. LOAD_MISS는 실제 prompt 누락 근거로 확정하고 반복 지적만 있으면 의심으로 남긴다. L1 수동 전환에도 적용하며 TOTAL1/MAX1과 보류 상태를 보존한다.
