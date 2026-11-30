# Native Codex bridge

Plan: discover installed interface → RED native payload tests → minimal bridge → disposable native execution → checks → coordinator integration review → generate each home.

Source contract: https://learn.chatgpt.com/docs/hooks (inspected 2026-11-24); installed `codex-cli 0.171.0`, `hooks` stable/enabled, `--dangerously-bypass-hook-trust` exposed in CLI help.

The bridge receives native `Bash` / `apply_patch` command objects before execution. Patch additions become per-file Write payloads for existing secret and private convention guards. Shell commands pass existing env-read/destructive guards; literal Kotlin `!!` shell payloads get a conservative lexical denial in opted-in private projects. Hook errors inside this bridge produce explicit JSON deny, because Codex can continue after ordinary hook failure. A missing interpreter, missing bridge, timeout or native hook-loader failure remains a runtime fail-open risk.

This is a defense layer, **not guaranteed enforcement of every write or convention**. Remaining policy gates retain procedural fallbacks; no semantic TDD guarantee is claimed. Shell-generated/encoded content, arbitrary programs, interactive `write_stdin`, specialized tools that opt out, hosted tools and remote/cloud orchestration need separate controls. Existing hook no-ops, project ownership guards, missing script hazards and advisory semantics remain unchanged. Code-mode nested calls are documented as supported by Codex but this currently running surface has not been proven; do not assert automatic enforcement here.

Install only after coordinator has reviewed the tested commit and selected integration into the canonical SSOT. No active home is changed by source tests or dry builds. Source root is derived from builder location, so integrate the commit into `~/.harness` before generating production commands:

```sh
CODEX_HOME="$HOME/.codex" "$HOME/.harness/bin/harness" build --runtime codex --install
CODEX_HOME='/Users/biuea/Library/Application Support/orca/codex-accounts/e97c5078-b77f-48a6-a664-6daa54307ac3/home' "$HOME/.harness/bin/harness" build --runtime codex --install
```

Each invocation merges that home's hooks, preserves config/plugins, links missing skill/rule items individually, preserves foreign/dangling symlinks and real files, and leaves `rules/default.rules` untouched. Markdown `harness-rules` links are reference guidance, not native execution rules; generated AGENTS points to SSOT.

New/changed hooks require `/hooks` trust review before execution. Automation can explicitly use `--dangerously-bypass-hook-trust` for vetted sources; generation does not bypass trust or enable disabled hooks. Start a new session after installation; do not restart existing workers. Verify the actual effective home, enabled hooks and a positive disposable block in that launch context before relying on it. Native availability is not proof of loading in an already running app-server.

## Verification report (2026-11-24)

- RED: missing bridge failed native payload tests; missing per-item linker failed preservation test before implementation.
- GREEN: `python3 tests/test_codex_native.py` exits 0, six tests including malformed patch denial, bad/good official payloads, literal shell denial, disposable CODEX_HOME install twice and foreign configuration/link preservation.
- Actual `codex exec` with invocation-local `hooks.PreToolUse` and trust bypass: allowed patch created `NativeGood.kt`; native PreToolUse emitted **Blocked** with convention reason for `NativeBad.kt` and literal Bash write of `ShellBad.kt`; both bad paths verified absent afterward. First project-local-hook attempt did not block and is retained as negative load/trust evidence, never as acceptance.
- Raw evidence stays local: `/tmp/harness-native-e2e-explicit.txt` (native block), `/tmp/harness-native-e2e-output.txt` (negative baseline), disposable files under `/tmp/harness-native-e2e/`.
- `lint`, `score`, dry `build --runtime codex`, `doctor` exit 0; score 91/100, no FAIL areas; doctor retains eight preexisting/load/drift warnings. Latest raw summaries: `/tmp/harness-native-{lint,score,build,doctor}.txt`.
- Full `bin/harness test`: **14/15 files pass, one fails** in unchanged `test_plan_from_tickets.py` because external `_분해-DAG.md` has no BE-23 ownership row. Raw `/tmp/harness-native-test.txt`. That fixture/data issue is outside this patch; full-suite green is not claimed.
- Formal independent implementation review: **0/1 (unaffected)**. Source self-review and `git diff --check` performed; private forbidden-pattern fallback exits 0 for each owned file (extension/project scoping preserved).
- No production installs, main worktree changes, auth reads, model overrides, coordinator restarts, global role changes, generated/raw-evidence commits, or product-repo Git hooks in this patch. Product artifact commit checks remain coordinator-owned per dispatch follow-up.
