#!/usr/bin/env python3
"""자율 진행 Stop 훅 판정 테스트 — 다음 작업을 예고만 하고 턴을 끝내는 정지를 막는다.

실행: python3 tests/test_autonomous_continue.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "hooks", "lib"))
from autonomous_continue import decide  # noqa: E402

failures = []


def check(name, cond):
    print(("  ok   " if cond else "  FAIL ") + name)
    if not cond:
        failures.append(name)


def payload(text, active=False):
    return {"last_assistant_message": text, "stop_hook_active": active}


STOPS = [
    "BE-141을 머지했습니다. 다음은 JPA 구성을 검증하는 작업입니다.",
    "머지했어요. 이어서 다음 티켓을 진행하겠습니다.",
    "리뷰가 끝나면 이어가겠습니다.",
]
for text in STOPS:
    check(f"다음 작업 예고로 끝나면 계속시킨다: {text[:24]}", (decide(payload(text)) or {}).get("decision") == "block")

ALLOWED = [
    "어느 쪽으로 진행할까요?",
    "사용자 결정이 필요한 항목: 신선도 Q1/Q2 우선순위를 정해 주세요.",
    "모든 티켓이 머지되어 전체 작업이 끝났습니다.",
    "승인이 필요합니다. 승인하시면 배포를 진행하겠습니다.",
]
for text in ALLOWED:
    check(f"질문·결정 요청·완료는 멈춘다: {text[:24]}", decide(payload(text)) is None)

check("이미 한 번 계속시킨 뒤에는 루프를 만들지 않고 멈춘다",
      decide(payload(STOPS[0], active=True)) is None)
check("본문이 비어 있으면 아무것도 하지 않는다", decide(payload("")) is None)
reason = decide(payload(STOPS[0]))["reason"]
check("계속 사유에 자율 진행 지침을 인용한다", "묻지" in reason and "진행" in reason)

print()
if failures:
    print(f"실패 {len(failures)}건")
    sys.exit(1)
print("전부 통과")
