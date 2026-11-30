"""자율 진행 Stop 훅 판정 — 다음 작업을 예고만 하고 턴을 끝내는 정지를 막는다.

근거: rules/00-core-directives.md §7, rules/private-pipeline-ops.md §14.
"다음은 ~합니다"로 끝난 턴은 실제 도구 호출 없이 멈춰 사용자가 "진행해"를 쳐야 재개된다
(2026-11-29 한 세션에서 0.7~3.7시간 공백 6회).
"""
import json
import re
import sys

# 다음 작업을 하겠다는 예고
CONTINUATION = re.compile(
    r"(다음은|다음으로|이어서|이어가겠|이어갑니다|진행하겠|착수하겠|계속 진행|계속하겠|시작하겠)")
# 실제로 사용자 입력·승인이 필요해 멈춰야 하는 문장
NEEDS_USER = re.compile(
    r"(결정이 필요|결정해 주|정해 주|선택해 주|골라|승인이 필요|승인하시면|허용해 주|"
    r"알려 주|알려주|확인해 주|괜찮을까|어떻게 할까|할까요|드릴까요|인가요|까요\?|\?\s*$)")
# 전체 작업이 끝났다는 선언
FINISHED = re.compile(r"(전체 작업이 끝|모든 티켓이 머지|파이프라인이 끝|전부 완료)")

REASON = ("자율 진행 지침(§7): 승인된 전체 작업은 사용자에게 묻지 않고 계속한다. "
          "방금 예고한 다음 작업을 지금 도구 호출로 실제 착수하라. "
          "정말 사용자 입력이 필요하면 그 결정과 영향받는 작업을 구체적으로 질문하고 멈춘다.")


def last_text(payload):
    text = payload.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    path = payload.get("transcript_path")
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
    except (OSError, ValueError):
        return ""
    for row in reversed(rows):
        message = row.get("message") or {}
        if row.get("type") == "assistant":
            content = message.get("content")
            if isinstance(content, list):
                return " ".join(c.get("text", "") for c in content if c.get("type") == "text")
            return content or ""
    return ""


def decide(payload):
    """계속시켜야 하면 {"decision": "block", "reason": ...}, 멈춰도 되면 None."""
    if payload.get("stop_hook_active"):
        return None  # 이미 한 번 계속시켰다 — 무한 루프 방지
    text = last_text(payload).strip()
    if not text or FINISHED.search(text) or NEEDS_USER.search(text):
        return None
    if CONTINUATION.search(text):
        return {"decision": "block", "reason": REASON}
    return None


if __name__ == "__main__":
    try:
        result = decide(json.load(sys.stdin))
    except ValueError:
        result = None
    if result:
        print(json.dumps(result, ensure_ascii=False))
