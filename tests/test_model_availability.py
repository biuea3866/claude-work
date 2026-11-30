#!/usr/bin/env python3
"""모델 가용성 — 계정이 실제로 받는 모델만 라우팅에 쓰는지 검증.

배경 (2026-11-26 관측): codex 카탈로그(models_cache.json)는 gpt-6.1-sol 을 선택 가능으로
보여 주지만 ChatGPT 계정은 `model_not_found` 로 거부했다. roles.json 의 `verified: true` 는
사람이 한 번 적은 값이라 이런 변화를 따라가지 못한다. 그래서:

1. tier 는 후보 모델 목록을 갖고, 가용성 기록에서 '사용 불가'로 확인된 후보는 건너뛴다.
2. `harness models probe` 가 후보마다 최소 호출을 보내 ok / unavailable / inconclusive 를 기록한다.
   크레딧·rate limit 같은 실패는 '모델 미지원'이 아니므로 inconclusive 로 남긴다.
3. `harness run new` 는 모든 노드의 모델을 미리 해석해, 후보가 전부 사용 불가인 role 이
   있으면 run 을 만들지 않는다.
4. 그래프에는 모델 이름을 적지 않는다 (_routing 주석 폐기). 어댑터 failover 모델도 tier 참조다.

실행: python3 tests/test_model_availability.py
"""
import copy
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_harness():
    path = os.path.join(ROOT, "bin", "harness")
    spec = importlib.util.spec_from_loader(
        "harness_cli", importlib.machinery.SourceFileLoader("harness_cli", path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_adapter_module():
    path = os.path.join(ROOT, "orchestration", "runner", "adapter.py")
    spec = importlib.util.spec_from_file_location("harness_adapter", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


h = load_harness()
ad = load_adapter_module()
roles = h.load("roles.json")

failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
    else:
        failures.append(name)
        print(f"  FAIL {name}" + (f" — {detail}" if detail else ""))


def fixture_roles():
    """실제 roles.json 과 무관한 최소 카탈로그 — 후보 목록 동작만 본다."""
    return {
        "runtimes": {
            "codex": {
                "level": "L1",
                "models": {"a": {"id": "m-a"}, "b": {"id": "m-b"}, "c": {"id": "m-c"}},
                "tiers": {"T0": {"model": ["a", "b"], "effort": "high"},
                          "T1": {"model": ["b", "c"], "effort": "high"},
                          "T2": {"model": "c", "effort": "medium"},
                          "T3": {"model": "c", "effort": "low"}},
            },
            "claude": {
                "level": "L2",
                "models": {"big": {"id": "claude-big-9", "alias": "big"},
                           "small": {"id": "claude-small-9", "alias": "small"}},
                "tiers": {"T0": {"model": "big"}, "T1": {"model": "big"},
                          "T2": {"model": ["small", "big"]}, "T3": {"model": "small"}},
            },
        },
        "roles": {"r.write": {"agent": "w", "requires": "L1"},
                  "r.review": {"agent": "v", "requires": "L0"}},
        "bindings": {"p": {"_default": {"runtime": "claude", "tier": "T2"},
                           "r.write": {"runtime": "codex", "tier": "T1"}}},
        "active_profile": "p",
    }


def avail(**entries):
    """{"codex:m-b": "unavailable"} 형태를 가용성 기록 구조로."""
    return {"models": {k.replace("__", ":"): {"status": v} for k, v in entries.items()}}


print("── 1. tier 후보 목록 해석 ──")
fr = fixture_roles()
r = h.resolve_routing(fr, "r.write", None, "p")
check("가용성 기록 없으면 첫 후보", (r or {}).get("model") == "m-b", repr(r))
check("가용성 기록 없으면 available=True", (r or {}).get("available") is True, repr(r))
check("후보 목록이 결과에 실린다", (r or {}).get("candidates") == ["m-b", "m-c"], repr(r))

r = h.resolve_routing(fr, "r.write", None, "p", availability=avail(codex__m_b="x"))
check("관계없는 기록은 영향 없음", (r or {}).get("model") == "m-b", repr(r))

r = h.resolve_routing(fr, "r.write", None, "p",
                      availability={"models": {"codex:m-b": {"status": "unavailable"}}})
check("사용 불가 후보는 건너뛰고 다음 후보", (r or {}).get("model") == "m-c", repr(r))
check("model_key 도 다음 후보", (r or {}).get("model_key") == "c", repr(r))
check("건너뛴 후보를 기록", (r or {}).get("skipped") == ["m-b"], repr(r))

r = h.resolve_routing(fr, "r.write", None, "p",
                      availability={"models": {"codex:m-b": {"status": "inconclusive"}}})
check("inconclusive 는 건너뛰지 않는다 (미지원 근거 아님)",
      (r or {}).get("model") == "m-b", repr(r))

r = h.resolve_routing(fr, "r.write", None, "p",
                      availability={"models": {"codex:m-b": {"status": "unavailable"},
                                               "codex:m-c": {"status": "unavailable"}}})
check("후보 전부 사용 불가면 available=False", (r or {}).get("available") is False, repr(r))
check("후보 전부 사용 불가면 model=None (추측 금지)", (r or {}).get("model") is None, repr(r))

r = h.resolve_routing(fr, "r.review", None, "p")
check("단일 문자열 tier 도 그대로 동작", (r or {}).get("model") in ("small",), repr(r))

print("\n── 2. claude 는 alias 로 호출 ──")
r = h.resolve_routing(fr, "r.review", None, "p")
check("claude 모델 값은 alias", (r or {}).get("model") == "small", repr(r))
check("전체 id 는 model_id 로 남는다", (r or {}).get("model_id") == "claude-small-9", repr(r))
r = h.resolve_routing(fr, "r.review", None, "p",
                      availability={"models": {"claude:small": {"status": "unavailable"}}})
check("claude 도 후보 건너뛰기", (r or {}).get("model") == "big", repr(r))

for role in ("prd.review", "design.review", "implement.be"):
    real = h.resolve_routing(roles, role, None, "cross-review")
    check(f"실제 roles.json {role} → alias(opus)", (real or {}).get("model") == "opus", repr(real))

print("\n── 3. probe 결과 분류 ──")
C = h.classify_probe
check("exit 0 → ok", C(0, "OK") == "ok")
check("ChatGPT 계정 미지원 → unavailable",
      C(1, "The 'gpt-6.1-sol' model is not supported when using Codex with a ChatGPT account.")
      == "unavailable")
check("model_not_found → unavailable", C(1, '{"codex_error_info":"model_not_found"}') == "unavailable")
check("존재하지 않는 모델 → unavailable",
      C(1, "The model `x` does not exist or you do not have access to it.") == "unavailable")
check("크레딧 부족 → inconclusive (모델 문제 아님)",
      C(1, "Credit balance is too low") == "inconclusive")
check("rate limit → inconclusive", C(1, "429 Too Many Requests: rate limit") == "inconclusive")
# 2026-11-30 관측: codex 0.172 (provider llm-router) 는 존재하지 않는 모델명도 exit 0 으로
# 응답한다. 유일한 신호가 이 경고다 — 실제로 어느 모델이 답했는지 모르므로 사용 불가로 본다.
check("CLI 가 모델 메타데이터를 모르면 unavailable (라우터가 다른 모델로 응답)",
      C(0, "warning: Model metadata for `gpt-nonexistent-9` not found. Defaulting to fallback "
           "metadata; this can degrade performance and cause issues.\ncodex\nOK") == "unavailable")
check("exit 0 이어도 미지원 문구면 unavailable",
      C(0, "error: model is not supported when using Codex") == "unavailable")

print("\n── 4. probe 대상 ──")
targets = h.probe_targets(fr)
keys = sorted(f"{t['runtime']}:{t['model']}" for t in targets)
check("tier 가 참조하는 후보 전부 (중복 제거)",
      keys == ["claude:big", "claude:small", "codex:m-a", "codex:m-b", "codex:m-c"], repr(keys))
fr_extra = copy.deepcopy(fr)
fr_extra["runtimes"]["codex"]["models"]["z"] = {"id": "m-z"}
check("기본은 tier 미참조 모델 제외",
      "codex:m-z" not in {f"{t['runtime']}:{t['model']}" for t in h.probe_targets(fr_extra)})
check("include_all 이면 카탈로그 전체",
      "codex:m-z" in {f"{t['runtime']}:{t['model']}"
                      for t in h.probe_targets(fr_extra, include_all=True)})
check("id 없는 host 기본 모델은 대상 아님",
      all(t["model"] for t in h.probe_targets(roles, include_all=True)))

print("\n── 5. probe 실행·기록 ──")
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "availability.json")
    seen = []

    def fake_runner(argv, timeout):
        seen.append(argv)
        joined = " ".join(argv)
        if "m-b" in joined:
            return 1, "The 'm-b' model is not supported when using Codex with a ChatGPT account."
        if "small" in joined:
            return 1, "Credit balance is too low"
        return 0, "OK"

    result = h.probe_models(fr, h.probe_targets(fr), runner=fake_runner, path=path)
    saved = json.load(open(path))
    models = saved.get("models", {})
    check("기록 파일 생성", os.path.exists(path))
    check("ok 기록", models.get("codex:m-a", {}).get("status") == "ok", repr(models))
    check("unavailable 기록", models.get("codex:m-b", {}).get("status") == "unavailable", repr(models))
    check("inconclusive 기록", models.get("claude:small", {}).get("status") == "inconclusive",
          repr(models))
    check("확인 시각 기록", bool(models.get("codex:m-a", {}).get("checked_at")))
    check("외부 응답 원문을 저장하지 않는다 (로그 안전)",
          "ChatGPT account" not in open(path).read() and "Credit balance" not in open(path).read())
    check("반환값도 같은 구조", result.get("models", {}).keys() == models.keys())
    check("codex 는 -m <id> 로 호출", any("-m" in a and "m-a" in a for a in seen), repr(seen))
    check("claude 는 --model <alias> 로 호출",
          any("--model" in a and "big" in a for a in seen), repr(seen))

    # 기존 기록은 대상 밖 모델이면 보존한다
    json.dump({"models": {"codex:old": {"status": "ok"}}}, open(path, "w"))
    h.probe_models(fr, [t for t in h.probe_targets(fr) if t["model"] == "m-a"],
                   runner=fake_runner, path=path)
    models = json.load(open(path))["models"]
    check("대상 밖 기존 기록 보존", "codex:old" in models, repr(models))

    check("load_availability 는 파일 없으면 빈 구조",
          h.load_availability(os.path.join(tmp, "none.json")) == {"models": {}})

print("\n── 6. run 시작 전 사전 점검 ──")
graph = {"nodes": [{"id": "w", "role": "r.write", "runtime": None, "tier": None},
                   {"id": "v", "role": "r.review", "runtime": None, "tier": None}]}
errs, warns = h.preflight_models(fr, graph, "p", {"models": {}})
check("기록 없으면 오류 없음", errs == [], repr(errs))
check("기록 없으면 미확인 경고", any("w" in w for w in warns), repr(warns))
all_ok = {"models": {k: {"status": "ok"} for k in
                     ("codex:m-b", "codex:m-c", "claude:small", "claude:big")}}
errs, warns = h.preflight_models(fr, graph, "p", all_ok)
check("전부 ok 면 오류·경고 없음", errs == [] and warns == [], repr((errs, warns)))
dead = {"models": {"codex:m-b": {"status": "unavailable"}, "codex:m-c": {"status": "unavailable"}}}
errs, _ = h.preflight_models(fr, graph, "p", dead)
check("후보 전부 사용 불가인 노드는 오류", any("w" in e and "r.write" in e for e in errs), repr(errs))

print("\n── 7. run new 가 사용 불가 모델이면 run 을 만들지 않는다 ──")
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "availability.json")
    codex = roles["runtimes"]["codex"]
    dead_all = {"models": {f"codex:{m['id']}": {"status": "unavailable"}
                           for m in codex["models"].values() if m.get("id")}}
    json.dump(dead_all, open(path, "w"))
    runs_before = set(os.listdir(os.path.join(ROOT, "runs"))) \
        if os.path.isdir(os.path.join(ROOT, "runs")) else set()
    env = dict(os.environ, HARNESS_MODEL_AVAILABILITY=path, HARNESS_CODEX_USAGE_PERCENT="0")
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "harness"), "run", "new",
                           "orchestration/private-feature.json", "--profile", "cross-review"],
                          capture_output=True, text=True, cwd=ROOT, env=env)
    runs_after = set(os.listdir(os.path.join(ROOT, "runs"))) \
        if os.path.isdir(os.path.join(ROOT, "runs")) else set()
    check("exit 1", proc.returncode == 1, f"{proc.returncode} {proc.stdout[-300:]}")
    check("run 디렉토리를 만들지 않는다", runs_after == runs_before, repr(runs_after - runs_before))
    check("어느 role 인지 보고", "design.be" in proc.stdout, proc.stdout[-400:])
    check("다음 행동 안내 (probe·프로파일)",
          "models probe" in proc.stdout and "--profile" in proc.stdout, proc.stdout[-400:])

print("\n── 7b. 실행 직전에도 사용 불가 모델로 돌리지 않는다 ──")
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "availability.json")
    json.dump(dead_all, open(path, "w"))
    os.environ["HARNESS_MODEL_AVAILABILITY"] = path
    # 실제 codex 사용량이 예산 게이트를 열면 이 검사와 무관하게 dispatch 가 멈춘다 — 고정한다.
    os.environ["HARNESS_CODEX_USAGE_PERCENT"] = "0"
    graph_doc = h.load("orchestration/private-feature.json")
    run_id = "test-model-availability-0000"
    state = {"run_id": run_id, "graph": "orchestration/private-feature.json",
             "profile": "cross-review", "level": "L2", "objective": "x", "nodes": {}}
    for n in graph_doc["nodes"]:
        state["nodes"][n["id"]] = {"status": "pending", "attempts": 0, "gate": n.get("gate")}
    spec = h.build_node_spec(state, graph_doc, roles, "prd")
    check("spec 에 사용 불가 표시", bool((spec or {}).get("_model_unavailable")), repr(spec))
    check("spec 에 모델이 없다 (런타임 기본 모델로 흘리지 않음)",
          (spec or {}).get("model") is None, repr(spec))
    calls = []
    h.errors.clear()
    real_runner = h.load_runner

    real_dispatch = real_runner("dispatch")

    class FakeDispatch:
        """run_wave 만 가로챈다 — 실제 CLI 를 부르지 않는다. 나머지는 실제 모듈."""
        def __getattr__(self, name):
            return getattr(real_dispatch, name)

        @staticmethod
        def run_wave(specs, *a, **k):
            calls.append([s["id"] for s in specs])
            return []

    def fake_load_runner(name):
        return FakeDispatch() if name == "dispatch" else real_runner(name)

    h.load_runner = fake_load_runner
    try:
        h.dispatch_ready(state, graph_doc, roles, dry_run=False)
    except SystemExit:
        pass
    except Exception as exc:  # noqa: BLE001
        calls.append(f"예외 {type(exc).__name__}")
    finally:
        h.load_runner = real_runner
    check("dispatch 가 그 노드를 실행하지 않는다",
          not any("prd" in (c if isinstance(c, list) else []) for c in calls), repr(calls))
    check("dispatch 가 사유를 보고", any("prd" in e and "사용 불가" in e for e in h.errors),
          repr(h.errors))
    h.errors.clear()
    del os.environ["HARNESS_MODEL_AVAILABILITY"]
    import shutil
    shutil.rmtree(os.path.join(ROOT, "runs", run_id), ignore_errors=True)

print("\n── 8. 그래프에 모델 이름을 적지 않는다 ──")
graph_dir = os.path.join(ROOT, "orchestration")
model_ids = {m["id"] for rt in roles["runtimes"].values()
             for m in rt["models"].values() if m.get("id")}
for fname in sorted(os.listdir(graph_dir)):
    if not fname.endswith(".json"):
        continue
    text = open(os.path.join(graph_dir, fname)).read()
    g = json.loads(text)
    check(f"{fname}: _routing 없음", all("_routing" not in n for n in g["nodes"]))
    hits = sorted(i for i in model_ids if re.search(rf'["\s]{re.escape(i)}["\s,]', text))
    check(f"{fname}: 카탈로그 모델 id 없음", not hits, repr(hits))

with tempfile.TemporaryDirectory() as tmp:
    g = {"id": "g", "requires": "L0",
         "nodes": [{"id": "n", "role": "prd.review", "runtime": None, "tier": None,
                    "_routing": "prd.review → claude/T1 → claude-opus-5",
                    "requires": "L0", "inputs": [], "retry": {"max": 0}, "on_failure": "halt",
                    "timeout_sec": 1}]}
    h.errors.clear()
    h.lint_graph_routing_free("g.json", g)
    check("lint: _routing 이 있으면 오류", any("_routing" in e for e in h.errors), repr(h.errors))
    h.errors.clear()

print("\n── 9. 어댑터 failover 모델은 tier 참조 ──")
adapters = ad.load_adapters()
for rid, adapter in adapters.items():
    fo = adapter.get("failover") or {}
    if not fo:
        continue
    check(f"{rid}.toml: fallback_model 리터럴 없음", "fallback_model" not in fo, repr(fo))
    check(f"{rid}.toml: fallback_tier 선언", fo.get("fallback_tier") in h.TIERS, repr(fo))

node = {"id": "n", "runtime": "codex", "model": "gpt-x",
        "_fallback_models": {"claude": "sonnet"}}
adapted, notes = ad.adapt_node_for_failover(node, adapters["codex"], adapters["claude"])
check("spec 이 실어 준 대체 모델을 쓴다", adapted.get("model") == "sonnet", repr(adapted))
check("모델 전환을 기록", any("sonnet" in n for n in notes), repr(notes))

fm = h.fallback_models(roles, "codex", "cross-review", {"models": {}})
check("codex 노드의 claude 대체 모델 = claude T2 alias",
      fm.get("claude") == h.resolve_tier(roles, "claude", "T2", {"models": {}})["model"], repr(fm))

print("\n── 10. 모델 미지원도 failover 신호다 ──")
check("codex: 미지원 문구 감지",
      ad.detect_exhaustion(adapters["codex"],
                           "The 'gpt-6.1-sol' model is not supported when using Codex "
                           "with a ChatGPT account.") is not None)
check("codex: model_not_found 감지",
      ad.detect_exhaustion(adapters["codex"], '"codex_error_info":"model_not_found"') is not None)

print("\n── 10b. 사람이 적는 verified 는 폐기 ──")
for rt_name, rt in roles["runtimes"].items():
    stale = [k for k, m in rt["models"].items() if "verified" in m]
    check(f"{rt_name}: 카탈로그에 verified 필드 없음 (가용성은 probe 기록이 정본)", not stale,
          repr(stale))

print("\n── 11. lint 는 후보 목록을 검사한다 ──")
bad = fixture_roles()
bad["runtimes"]["codex"]["tiers"]["T1"]["model"] = ["b", "nope"]
h.errors.clear()
h.lint_tier_models("codex", bad["runtimes"]["codex"])
check("카탈로그에 없는 후보는 오류", any("nope" in e for e in h.errors), repr(h.errors))
h.errors.clear()
empty = fixture_roles()
empty["runtimes"]["codex"]["tiers"]["T1"]["model"] = []
h.lint_tier_models("codex", empty["runtimes"]["codex"])
check("빈 후보 목록은 오류", any("T1" in e for e in h.errors), repr(h.errors))
h.errors.clear()

print()
if failures:
    print(f"실패 {len(failures)}건: {failures}")
    sys.exit(1)
print("전부 통과")
