#!/usr/bin/env bash
# UserPromptSubmit hook — 파이프라인 run 에 바인딩된 세션의 사용자 프롬프트를 runs/<run-id>/FRICTION.jsonl 에 남긴다.
# 사람이 끼어든 지점 = AI 가 못 알아들었거나 컨텍스트가 없던 지점이다. 작업 정리 단계(축 B)의 입력이 된다.
# 바인딩이 없으면 아무것도 하지 않는다. stdout 은 프롬프트 컨텍스트로 주입되므로 비워 둔다. 항상 exit 0.
set -uo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/global-hook-guard.sh"
project_owns_hook "$(basename "${BASH_SOURCE[0]}")" && exit 0

python3 "$(dirname "${BASH_SOURCE[0]}")/../bin/harness-feedback" hook-prompt >/dev/null 2>&1 || true
exit 0
