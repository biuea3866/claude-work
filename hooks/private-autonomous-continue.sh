#!/usr/bin/env bash
# Stop hook — 다음 작업을 예고만 하고 턴을 끝내는 정지를 막아 파이프라인을 자율 진행시킨다.
# 개인 프로젝트(마커 `.claude/private-project`)에서만 동작한다. 판정 본체는 lib/autonomous_continue.py.
# 사용자 결정이 필요한 질문·완료 선언·이미 한 번 계속시킨 경우는 멈추게 둔다. 항상 exit 0.
set -uo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/global-hook-guard.sh"
source "$(dirname "${BASH_SOURCE[0]}")/lib/private-project-guard.sh"
project_owns_hook "$(basename "${BASH_SOURCE[0]}")" && exit 0

input="$(cat)"
cwd="$(printf '%s' "$input" | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("cwd",""))
except Exception: print("")' 2>/dev/null)"
is_private_project "$cwd" || exit 0

printf '%s' "$input" | python3 "$(dirname "${BASH_SOURCE[0]}")/lib/autonomous_continue.py" 2>/dev/null
exit 0
