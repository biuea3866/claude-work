#!/usr/bin/env python3
"""harness-feedback 사람 개입(friction) 수집·회고 게이트 테스트.

실행: python3 tests/test_harness_feedback_friction.py
표준 라이브러리만 사용한다. HARNESS_RUNS_DIR 로 임시 runs/ 를 가리켜 실제 runs/ 를 건드리지 않는다.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEEDBACK = os.path.join(ROOT, "bin", "harness-feedback")
RUN_ID = "private-feature-20261112-100000"

failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
    else:
        failures.append(name)
        print(f"  FAIL {name}" + (f" — {detail}" if detail else ""))


def call(runs, args, stdin=""):
    env = dict(os.environ, HARNESS_RUNS_DIR=runs)
    return subprocess.run([sys.executable, FEEDBACK, *args], input=stdin, capture_output=True,
                          text=True, env=env)


def make_run(runs, run_id=RUN_ID, journal=()):
    d = os.path.join(runs, run_id)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "state.json"), "w") as f:
        json.dump({"run_id": run_id, "nodes": {}}, f)
    with open(os.path.join(d, "journal.jsonl"), "w") as f:
        for rec in journal:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return d


def bind_payload(session, command, stdout=""):
    return json.dumps({"session_id": session, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                       "tool_input": {"command": command},
                       "tool_response": {"stdout": stdout, "stderr": "", "interrupted": False}})


def prompt_payload(session, prompt):
    return json.dumps({"session_id": session, "hook_event_name": "UserPromptSubmit", "prompt": prompt})


def binding(runs, session):
    path = os.path.join(runs, ".sessions", session)
    return open(path).read().strip() if os.path.exists(path) else None


def friction_lines(runs, run_id=RUN_ID):
    path = os.path.join(runs, run_id, "FRICTION.jsonl")
    if not os.path.exists(path):
        return []
    return [json.loads(line) for line in open(path) if line.strip()]


print("hook-bind")
with tempfile.TemporaryDirectory() as runs:
    make_run(runs)
    r = call(runs, ["hook-bind"], bind_payload(
        "sess-a", "~/.harness/bin/harness run new orchestration/private-feature.json --objective x",
        f"✔ run 생성: runs/{RUN_ID}  (그래프 private-feature, 프로파일 cross-review, 레벨 L2)\n"))
    check("run new 출력에서 run-id 를 읽어 세션을 바인딩한다", binding(runs, "sess-a") == RUN_ID,
          f"binding={binding(runs, 'sess-a')} rc={r.returncode} err={r.stderr}")
    check("훅은 항상 exit 0", r.returncode == 0)

with tempfile.TemporaryDirectory() as runs:
    make_run(runs)
    call(runs, ["hook-bind"], bind_payload("sess-b", f"~/.harness/bin/harness-feedback bind {RUN_ID}"))
    check("harness-feedback bind <run-id> 명령으로 기존 run 에 재바인딩한다", binding(runs, "sess-b") == RUN_ID)
    call(runs, ["hook-bind"], bind_payload("sess-c", "~/.harness/bin/harness-feedback bind no-such-run"))
    check("존재하지 않는 run 은 바인딩하지 않는다", binding(runs, "sess-c") is None)
    call(runs, ["hook-bind"], bind_payload("sess-d", "ls -la", f"run 생성: runs/{RUN_ID}"))
    check("harness run new·bind 가 아닌 명령은 출력에 run-id 가 있어도 무시한다", binding(runs, "sess-d") is None)
    r = call(runs, ["hook-bind"], bind_payload("../evil", f"~/.harness/bin/harness-feedback bind {RUN_ID}"))
    check("경로 문자가 든 세션 id 는 거부한다",
          not os.path.exists(os.path.join(runs, "evil")) and r.returncode == 0
          and sorted(os.listdir(os.path.join(runs, ".sessions"))) == ["sess-b"])
    r = call(runs, ["hook-bind"], "not json")
    check("깨진 입력에도 exit 0", r.returncode == 0)

print("hook-prompt")
with tempfile.TemporaryDirectory() as runs:
    make_run(runs)
    call(runs, ["hook-bind"], bind_payload("sess-a", f"harness-feedback bind {RUN_ID}"))
    r = call(runs, ["hook-prompt"], prompt_payload("sess-a", "아니 그게 아니라 API 는 v2 로 가야 해"))
    lines = friction_lines(runs)
    check("바인딩된 세션의 프롬프트를 FRICTION.jsonl 에 남긴다",
          len(lines) == 1 and lines[0]["prompt"] == "아니 그게 아니라 API 는 v2 로 가야 해"
          and lines[0]["session"] == "sess-a" and lines[0]["source"] == "prompt" and "ts" in lines[0],
          f"lines={lines} err={r.stderr}")
    check("훅은 항상 exit 0", r.returncode == 0)
    call(runs, ["hook-prompt"], prompt_payload("sess-x", "다른 세션 입력"))
    check("바인딩 없는 세션의 프롬프트는 남기지 않는다", len(friction_lines(runs)) == 1)

with tempfile.TemporaryDirectory() as runs:
    make_run(runs)
    call(runs, ["hook-bind"], bind_payload("sess-old", f"harness-feedback bind {RUN_ID}"))
    old = time.time() - 8 * 86400
    os.utime(os.path.join(runs, ".sessions", "sess-old"), (old, old))
    call(runs, ["hook-prompt"], prompt_payload("sess-old", "일주일 뒤 무관한 입력"))
    check("TTL(7일) 이 지난 바인딩은 기록하지 않고 정리한다",
          friction_lines(runs) == [] and binding(runs, "sess-old") is None)

with tempfile.TemporaryDirectory() as runs:
    make_run(runs)
    call(runs, ["hook-bind"], bind_payload("sess-a", f"harness-feedback bind {RUN_ID}"))
    call(runs, ["unbind", RUN_ID])
    call(runs, ["hook-prompt"], prompt_payload("sess-a", "종료 뒤 입력"))
    check("unbind 뒤에는 기록하지 않는다", binding(runs, "sess-a") is None and friction_lines(runs) == [])

print("friction")
with tempfile.TemporaryDirectory() as runs:
    make_run(runs, journal=[
        {"ts": "2026-11-12T10:00:00+09:00", "event": "run-created"},
        {"ts": "2026-11-12T11:00:00+09:00", "event": "gate-rejected", "node": "design-gate",
         "reason": "무중단 배포 시나리오 누락"},
    ])
    call(runs, ["hook-bind"], bind_payload("sess-a", f"harness-feedback bind {RUN_ID}"))
    call(runs, ["hook-prompt"], prompt_payload("sess-a", "PRD 범위에서 알림은 빼줘"))
    r = call(runs, ["friction", RUN_ID, "--write"])
    out = r.stdout
    check("사용자 프롬프트와 게이트 반려 사유를 F번호로 합친다",
          "F1" in out and "F2" in out and "PRD 범위에서 알림은 빼줘" in out and "무중단 배포 시나리오 누락" in out
          and "F3" not in out, out)
    check("--write 로 FRICTION.md 를 남긴다",
          os.path.exists(os.path.join(runs, RUN_ID, "FRICTION.md")))
    check("friction 은 exit 0", r.returncode == 0, r.stderr)

print("retro-check")
with tempfile.TemporaryDirectory() as runs:
    d = make_run(runs)
    call(runs, ["hook-bind"], bind_payload("sess-a", f"harness-feedback bind {RUN_ID}"))
    call(runs, ["hook-prompt"], prompt_payload("sess-a", "첫 번째 정정"))
    call(runs, ["hook-prompt"], prompt_payload("sess-a", "두 번째 정정"))
    r = call(runs, ["retro-check", RUN_ID])
    check("RETRO.md 가 없으면 실패", r.returncode == 1, f"rc={r.returncode}")

    retro = os.path.join(d, "RETRO.md")
    with open(retro, "w") as f:
        f.write("# RETRO\n\n## 축 A — 문서 드리프트\n- 드리프트 없음 — grep 0건\n\n"
                "## 축 B — 컨텍스트 갭\n| F | 입력 | 처분 | 반영 |\n|---|---|---|---|\n"
                "| F1 | 첫 번째 정정 | 하네스 수정 | abc123 |\n")
    r = call(runs, ["retro-check", RUN_ID])
    check("처분 없는 F번호가 있으면 실패하고 그 번호를 알린다", r.returncode == 1 and "F2" in r.stdout + r.stderr,
          r.stdout + r.stderr)

    with open(retro, "a") as f:
        f.write("| F2 | 두 번째 정정 | 아마도 | - |\n")
    r = call(runs, ["retro-check", RUN_ID])
    check("처분 값이 memory·하네스 수정·문서 수정·기각 외이면 실패", r.returncode == 1, r.stdout + r.stderr)

    with open(retro, "w") as f:
        f.write("# RETRO\n\n## 축 B — 컨텍스트 갭\n| F | 입력 | 처분 | 반영 |\n|---|---|---|---|\n"
                "| F1 | 첫 번째 정정 | 하네스 수정 | abc123 |\n| F2 | 두 번째 정정 | 기각 | 이번 한정 |\n")
    r = call(runs, ["retro-check", RUN_ID])
    check("축 A 섹션이 없으면 실패", r.returncode == 1, r.stdout + r.stderr)

    with open(retro, "w") as f:
        f.write("# RETRO\n\n## 축 A — 문서 드리프트\n- 드리프트 없음 — grep 0건\n\n"
                "## 축 B — 컨텍스트 갭\n| F | 입력 | 처분 | 반영 |\n|---|---|---|---|\n"
                "| F1 | 첫 번째 정정 | 하네스 수정 | abc123 |\n| F2 | 두 번째 정정 | memory | user-pref.md |\n")
    r = call(runs, ["retro-check", RUN_ID])
    check("축 A 와 모든 F번호 처분이 있으면 통과", r.returncode == 0, r.stdout + r.stderr)

with tempfile.TemporaryDirectory() as runs:
    d = make_run(runs)
    with open(os.path.join(d, "RETRO.md"), "w") as f:
        f.write("# RETRO\n\n## 축 A — 문서 드리프트\n- 드리프트 없음\n\n## 축 B — 컨텍스트 갭\n- 사람 개입 0건\n")
    r = call(runs, ["retro-check", RUN_ID])
    check("사람 개입이 0건이면 축 A 만으로 통과", r.returncode == 0, r.stdout + r.stderr)

print("hooks/*.sh 연결")


def hook(runs, script, stdin):
    env = dict(os.environ, HARNESS_RUNS_DIR=runs, CLAUDE_PROJECT_DIR="")
    return subprocess.run(["bash", os.path.join(ROOT, "hooks", script)], input=stdin, capture_output=True,
                          text=True, env=env)


with tempfile.TemporaryDirectory() as runs:
    make_run(runs)
    r1 = hook(runs, "private-friction-bind.sh", bind_payload("sess-h", f"harness-feedback bind {RUN_ID}"))
    r2 = hook(runs, "private-friction-log.sh", prompt_payload("sess-h", "훅 경유 입력"))
    check("PostToolUse 훅이 바인딩하고 UserPromptSubmit 훅이 기록한다",
          binding(runs, "sess-h") == RUN_ID and [l["prompt"] for l in friction_lines(runs)] == ["훅 경유 입력"],
          f"{r1.returncode} {r1.stderr} {r2.returncode} {r2.stderr}")
    check("두 훅 모두 exit 0 이고 stdout 이 비어 있다(프롬프트 컨텍스트 오염 금지)",
          r1.returncode == 0 and r2.returncode == 0 and r1.stdout == "" and r2.stdout == "")

print()
if failures:
    print(f"FAILED {len(failures)}: {', '.join(failures)}")
    sys.exit(1)
print("ALL PASSED")
