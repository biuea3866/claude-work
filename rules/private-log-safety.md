---
id: private-log-safety
title: "[개인] 로그 안전 규칙 (예외 메시지·외부 응답 기록 금지)"
scope: task
level: MUST
context: private
paths:
  - "**/*.kt"
---

# [개인] 로그 안전 규칙 (예외 메시지·외부 응답 기록 금지)

실패 로그에 예외 메시지·외부 응답 본문이 흘러 들어가는 결함을 막는 규칙. `private-be-implementer`가 구현 기준으로, `private-code-reviewer`가 p1 판정 기준으로 참조한다 (SSOT).

**이력**: 같은 유형이 티켓마다 새로 발견됐다 — BE-13(해석 실패 reason), BE-17(index.result reason), BE-15(ocr.failed, 최종 통합 리뷰에서야 발견). 외부 HTTP 응답 본문은 게이트웨이가 예외 메시지에 넣는다(`response.excerpt()`)이므로 **외부 호출을 하는 모든 단계의 로그가 영향권**이다.

## 규칙

- 실패 로그의 `reason`·`errorType` = **예외 종류 사슬만** — 원인 포함 최대 5개 `javaClass.simpleName` (`A <- B <- C`).
- 금지: `exception.message`·`localizedMessage`·`toString()`·stderr·HTTP 응답 본문·`excerpt`·content-type 등 **외부에서 들어온 가변 값**. 로거에 `Throwable`을 인자로 넘기는 것도 금지(스택트레이스에 메시지가 실린다).
- 예외가 없는 실패(차단·검증 실패)는 **고정 분류 상수**(enum 이름)만 기록한다. 바이트 수·content-type 같은 가변 값은 싣지 않는다.
- **저장용 사유와 로그용 요약을 분리**한다 — DB·응답에 저장하는 사유(기존 계약)는 바꾸지 않고, 로그 전용 필드를 둔다.
- 로그 형식 = `event=<이름> key=value …`, 문서 본문·HTTP body·접속 정보는 싣지 않는다.
- `domain`은 `application`의 요약 헬퍼에 의존할 수 없으므로 레이어마다 같은 규칙을 구현해도 된다. 단 규칙은 이 문서가 단일 기준이다.

## 테스트 (로그를 추가·수정하는 모든 티켓)

- 실제 Gateway + 고정 HTTP 서버로 단계별 오류 응답 본문에 **식별 마커**를 넣고, WARN 로그에 마커가 없음을 단언한다.
- 마커가 예외 메시지에 **실제로 실렸음을 먼저 단언**한다(마커가 도달하지 않으면 무의미한 테스트).
- 예외 메시지 첫 줄·cause 메시지 양쪽에 마커를 넣은 경우, 7단계 원인 사슬 → 5개만 기록하는 경우를 각각 검증한다.
- 변조: 로그에 원문 reason 복귀 / 사슬 상한 제거를 단독 실행해 검출한다.

## 구현·리뷰 체크 (착수 시 + 머지 전)

```
grep -rnE "logger\.(warn|error|info|debug)|log\.(warn|error|info|debug)" src/main | grep -iE "message|reason|toString|excerpt|body"
```

출력된 호출과 인자 생성 함수를 끝까지 추적한다. 신규·수정 logger 호출이 있는 티켓은 이 점검 결과를 구현 보고에 첨부한다.

## 참고 문서

- [private-code-review-criteria](./private-code-review-criteria.md) — 이 규칙 위반 = p1
- [private-be-code-convention](./private-be-code-convention.md) — 금지 패턴·테스트 레이어
