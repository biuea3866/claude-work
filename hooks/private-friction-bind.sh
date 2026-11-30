#!/usr/bin/env bash
# PostToolUse hook (Bash matcher) — 파이프라인 run 과 세션을 바인딩한다.
# `harness run new` 출력의 run-id, 또는 `harness-feedback bind <run-id>` 명령을 보고 이 세션을 그 run 에 연결한다.
# 세션 id 는 훅만 볼 수 있어서(Claude 의 Bash 는 못 받는다) 바인딩은 훅이 맡는다. 차단 없음(항상 exit 0).
set -uo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/global-hook-guard.sh"
project_owns_hook "$(basename "${BASH_SOURCE[0]}")" && exit 0

python3 "$(dirname "${BASH_SOURCE[0]}")/../bin/harness-feedback" hook-bind >/dev/null 2>&1 || true
exit 0
