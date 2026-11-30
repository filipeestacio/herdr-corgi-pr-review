"""Run: python3 test_llm.py  (no network: subprocess.run is stubbed)."""
import json
import os
import pathlib
import subprocess
import tempfile

import llm

calls = []


def fake_run(args, **kw):
    calls.append((args, kw))
    out = {"result": "hi", "structured_output": {"answer": {"x": 1}}, "total_cost_usd": 0.0123, "usage": {"input_tokens": 10, "output_tokens": 5},
           "modelUsage": {"claude-haiku-x": {}}}
    return subprocess.CompletedProcess(args, 0, json.dumps(out), "")


real = subprocess.run
subprocess.run = fake_run
try:
    with tempfile.TemporaryDirectory() as d:
        llm.CONFIG = pathlib.Path(d) / "pr-review.config.json"

        # No settings: no ledger is written, English is the language, the context's env is applied.
        meta = {}
        got = llm.claude("Feature A", "prompt", context={"id": "red", "env": {"CLAUDE_CONFIG_DIR": "/x/.claude-red", "GONE": None}},
                         schema={"type": "object"}, meta=meta)
        assert got == {"x": 1}, got
        args, kw = calls[-1]
        assert args[:4] == ["claude", "-p", "--model", "sonnet"] and "--json-schema" in args and kw["input"] == "prompt"
        assert json.loads(args[args.index("--json-schema") + 1]) == {"type": "object", "required": ["answer"], "properties": {"answer": {"type": "object"}}}, "one top-level property"
        assert kw["env"]["CLAUDE_CONFIG_DIR"] == "/x/.claude-red" and "GONE" not in kw["env"]
        assert meta["cost"] == 0.0123 and meta["tokens"] == 15 and meta["model_id"] == "claude-haiku-x"
        assert meta["usage"] == {"input": 10, "output": 5, "cache_read": 0, "cache_write": 0}
        assert llm.language() == "English" and llm.ledger_dir() is None
        assert not list(pathlib.Path(d).rglob("usage-*.jsonl"))

        # A ledger folder configured: one line per call, with the feature and the context id as `account`.
        ledger = pathlib.Path(d) / "ledger"
        llm.CONFIG.write_text(json.dumps({"ledger": str(ledger), "language": "German"}))
        assert llm.claude("Feature B", "p", context={"id": "blue", "env": None}) == "hi"
        lines = [json.loads(x) for f in ledger.glob("usage-*.jsonl") for x in f.read_text().splitlines()]
        assert [(e["feature"], e["account"], e["cost"], e["tokens"], e["ok"]) for e in lines] == [("Feature B", "blue", 0.0123, 15, True)], lines
        assert llm.language() == "German"
        llm.log("Codex review", "blue", "codex", 0, 100, tool="codex")  # non-Claude tools log the same way
        assert len(next(ledger.glob("usage-*.jsonl")).read_text().splitlines()) == 2

        # No context: the account's own login is inherited, the ledger says "default".
        llm.claude("Feature C", "p")
        assert calls[-1][1]["env"].get("CLAUDE_CONFIG_DIR") == __import__("os").environ.get("CLAUDE_CONFIG_DIR")
        assert json.loads(next(ledger.glob("usage-*.jsonl")).read_text().splitlines()[-1])["account"] == "default"

        # A failed call raises with the reason, and is still in the ledger as not ok.
        subprocess.run = lambda args, **kw: subprocess.CompletedProcess(args, 1, "", "boom")
        try:
            llm.claude("Feature D", "p")
            raise AssertionError("no error")
        except RuntimeError as e:
            assert "boom" in str(e)
        assert json.loads(next(ledger.glob("usage-*.jsonl")).read_text().splitlines()[-1])["ok"] is False

    # reviewers.py: a missing slash command is recognized (the review then runs as a plain prompt).
    import reviewers
    assert reviewers.missing_command("Unknown skill: code-review") and reviewers.missing_command("Unknown slash command /x")
    assert not reviewers.missing_command("3 findings")

    # A slash command that runs as a fork: the result line says only "Command completed", the answer is the fork's
    # StructuredOutput call in the stream. It must not read as "no findings".
    line = lambda **kw: json.dumps(kw)  # noqa: E731
    said = lambda parent, *content: line(type="assistant", parent_tool_use_id=parent, message={"content": list(content)})  # noqa: E731
    finding = {"file": "./.github/a.py", "line": 2, "title": "always raises", "detail": "d", "category": "bug", "impact": "dead_path",
               "effect": "no event is published", "preconditions": [], "certainty": "derived"}
    report = {"findings": [finding], "scope": {"read": ["./a.py"], "checked": [{"area": "tests", "result": "finding"}], "skipped": ["vendored code"]}}
    done = {"type": "result", "result": "Command completed", "local_command": "code_review", "total_cost_usd": 0.07, "modelUsage": {"claude-sonnet-x": {}}}
    fork = "\n".join([line(type="system", subtype="init"), said("forked-command-code-review", {"type": "text", "text": "Looking at the diff."}),
                      said("forked-command-code-review", {"type": "tool_use", "name": "StructuredOutput", "input": {"answer": report}}),
                      said(None, {"type": "text", "text": "Command completed"}), line(**done)])
    got = llm.parse(fork)
    assert got["structured_output"] == {"answer": report} and got["text"] == "Looking at the diff." and got["total_cost_usd"] == 0.07
    assert llm.parse(json.dumps({"result": "hi", "structured_output": {"x": 1}}))["structured_output"] == {"x": 1}  # plain json as before
    assert llm.parse("not json") == {}

    outs = []
    subprocess.run = lambda args, **kw: (calls.append((args, kw)), subprocess.CompletedProcess(args, 0, outs.pop(0), ""))[1]
    req = {"kind": "claude", "model": "sonnet", "context": None, "worktree": d, "base": "feat/below", "number": 12, "level": "medium"}
    outs.append(fork)
    answer, meta = reviewers.claude_review(req, reviewers.code_review_command(req))
    args, kw = calls[-1]
    assert kw["input"] == "/code-review medium origin/feat/below...HEAD", "the PR's own range, and nothing after it: the command would review that text"
    assert "stream-json" in args and "--verbose" in args and "--disable-slash-commands" not in args
    assert "certainty" in json.loads(args[args.index("--json-schema") + 1])["properties"]["answer"]["description"], "the fork learns the fields from the schema"
    assert "`inline code`" in reviewers.ASK and "title stays one line of plain text" in reviewers.ASK, "reviewers write their texts as the analysis does"
    item = json.loads(args[args.index("--json-schema") + 1])["properties"]["answer"]["properties"]["findings"]["items"]["properties"]
    assert "no markdown" in item["title"]["description"] and "paragraphs" in item["detail"]["description"] and "fenced code" in item["suggestion"]["description"]
    found = reviewers.normalize(answer["findings"], "claude", d)
    assert len(found) == 1 and found[0]["severity"] == "high" and found[0]["impact"] == "dead_path" and found[0]["certainty"] == "derived"
    assert found[0]["file"] == ".github/a.py", "a leading ./ goes, a dot folder stays"
    assert reviewers.scope(answer["scope"], "claude") == {"read": ["a.py"], "skipped": ["vendored code"], "checked": [
        {"area": a, "result": "finding" if a == "tests" else "not_checked", "note": ""} for a in reviewers.AREAS["claude"]]}
    assert reviewers.scope(None, "claude") is None and reviewers.scope({}, "codex") is None

    # The fork wrote its review as text: a Haiku pass turns it into findings, and the run says so.
    outs += ["\n".join([said("forked-command-code-review", {"type": "text", "text": "a.py:2 always raises"}), line(**done)]),
             json.dumps({"structured_output": {"answer": {"findings": [{"file": "a.py", "line": 2, "severity": "high", "title": "always raises", "detail": "d"}]}}, "total_cost_usd": 0.01})]
    answer, meta = reviewers.claude_review(req, reviewers.code_review_command(req))
    assert meta["converted"] and abs(meta["cost"] - 0.08) < 1e-9 and "a.py:2 always raises" in calls[-1][1]["input"]
    assert calls[-1][0][:4] == ["claude", "-p", "--model", "haiku"], "reshaping prose stays on haiku"
    assert reviewers.normalize(answer["findings"], "claude", d)[0]["severity"] == "high"

    # The command wrote its review as the main answer's text, without the answer tool: that prose is turned too.
    review_text = "8 findings, most severe first: 1. `a.py:2`: `publish_overdue` always raises `ValueError` because the table forbids the move."
    outs += ["\n".join([line(**{**done, "result": review_text})]),
             json.dumps({"structured_output": {"answer": {"findings": [{"file": "a.py", "line": 2, "severity": "high", "title": "always raises", "detail": "d"}]}}, "total_cost_usd": 0.01})]
    answer, meta = reviewers.claude_review(req, reviewers.code_review_command(req))
    assert meta["converted"] and review_text in calls[-1][1]["input"] and len(answer["findings"]) == 1

    # No answer anywhere: the run fails with a reason instead of counting 0 findings.
    outs.append("\n".join([said(None, {"type": "text", "text": "Command completed"}), line(**done)]))
    try:
        reviewers.claude_review(req, reviewers.code_review_command(req))
        raise AssertionError("an empty run passed as a review")
    except RuntimeError as e:
        assert "gave no findings answer" in str(e) and "Command completed" in str(e)
finally:
    subprocess.run = real
# Code is read and judged by at least sonnet: an old caller's haiku is lifted, the rest passes through.
assert [llm.code_model(m) for m in ["haiku", "claude-haiku-4-5-20251001", None, "", "sonnet", "opus", "claude-fable-5-1"]] == \
    ["sonnet", "sonnet", "sonnet", "sonnet", "sonnet", "opus", "claude-fable-5-1"]
# ---- a run that gave no answer: one sentence for the person, never the CLI's result object (llm.failure)
ZERO = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


def result(**k):
    """The result object `claude -p` prints for a run that ended at once: no tokens, no cost, is_error."""
    return {"type": "result", "subtype": "success", "is_error": True, "duration_ms": 14, "duration_api_ms": 0, "num_turns": 1, "stop_reason": "stop_sequence",
            "session_id": "00000000-0000-0000-0000-000000000000", "total_cost_usd": 0, "usage": ZERO, **k}


def run_fails(code, stdout="", stderr=""):
    """llm.claude with the CLI standing in: what it raises."""
    subprocess.run = lambda args, **kw: subprocess.CompletedProcess(args, code, stdout, stderr)
    try:
        llm.claude("Explore: walkthrough", "prompt", model="opus", schema={"type": "object"})
    except llm.RunFailed as e:
        return e
    finally:
        subprocess.run = real
    raise AssertionError("a failed run gave an answer")


def sentence(e, kind, *parts):
    text = str(e)
    assert e.kind == kind, (e.kind, text)
    assert text.startswith("Explore: walkthrough: The run"), text
    assert all(p in text for p in parts), (parts, text)
    assert not any(raw in text for raw in ('"usage"', "session_id", "duration_api_ms", "stop_reason", "{")), f"the result object is in the sentence: {text}"
    assert len(text) <= 400 and text.rstrip().endswith("."), text


# The usage limit, as the owner met it: no token, no cost, the reason only in `result`. The object itself is the detail.
limit = result(result="Claude AI usage limit reached|1794751200")
e = run_fails(1, json.dumps(limit))
sentence(e, "limit", "ended at once without an answer", "Claude AI usage limit reached", "It resets at", "Choose another model or try again later.")
assert json.loads(e.detail) == limit and "1794751200" not in str(e)
sentence(run_fails(1, json.dumps(result(result="You've hit your limit · resets 3pm (Europe/Berlin)"))), "limit", "You've hit your limit · resets 3pm", "Choose another model")
sentence(run_fails(1, json.dumps(result(result="Credit balance is too low"))), "limit", "Credit balance is too low")
# Not signed in; a model the account does not have (the CLI's sentence, and an API error with its JSON inside).
sentence(run_fails(1, json.dumps(result(result="Invalid API key · Please run /login"))), "login", "not signed in", "Run `claude` in a terminal, sign in")
sentence(run_fails(1, json.dumps(result(result="There's an issue with the selected model (claude-opus-9). It may not exist or you may not have access to it."))), "model", "the model opus is not available here", "Choose another model.")
api = llm.failure("Explore: walkthrough", 1, "", "", result(result='API Error: 404 {"type":"error","error":{"type":"not_found_error","message":"model: claude-opus-9"}}'), model="opus")
sentence(api, "model", "API Error: 404: model: claude-opus-9")
# Stopped by a signal, by the cost cap, out of turns, out of time.
sentence(run_fails(-15), "stopped", "was stopped before it answered", "Try again.")
sentence(run_fails(0, json.dumps(result(subtype="error_max_budget_usd", result="", usage={**ZERO, "input_tokens": 900}))), "budget", "stopped at its cost cap")
sentence(run_fails(0, json.dumps(result(subtype="error_max_turns", result=""))), "turns", "used all its turns")


def too_long(args, **kw):
    raise subprocess.TimeoutExpired(args, kw["timeout"])


subprocess.run = too_long
try:
    llm.claude("Explore: walkthrough", "prompt", timeout=180)
    raise AssertionError("a run that timed out gave an answer")
except llm.RunFailed as e:
    sentence(e, "timeout", "took longer than 180 s", "choose a faster model")
    timed = e
finally:
    subprocess.run = real
# Nothing printed; something that is no JSON; a reason on stderr only; a result object without a word.
sentence(run_fails(1), "empty", "ended without any output (exit code 1)")
broken = run_fails(1, '<html><body>502 Bad Gateway</body></html>')
assert broken.kind == "unreadable" and "could not be read" in str(broken) and "502 Bad Gateway" in str(broken) and broken.detail.startswith("<html>")
cut = run_fails(1, json.dumps(limit)[:60])  # a result cut off in the middle
assert cut.kind == "unreadable" and "could not be read" in str(cut) and len(str(cut)) < 200, str(cut)
sentence(run_fails(2, "", "error: unknown option '--foo'\n"), "other", "error: unknown option '--foo'", "Choose another model or try again.")
sentence(run_fails(1, json.dumps(result(result=""))), "other", "gave no reason (exit code 1)")
# A run that had read something before it failed did not "end at once".
late = run_fails(1, json.dumps(result(result="Overloaded", usage={**ZERO, "input_tokens": 1200})))
assert "The run failed: Overloaded." in str(late), str(late)
# What a status file keeps: the sentence, the kind and the CLI's words for "Details"; another error only its text.
kept = llm.failed(timed)
assert set(kept) == {"error", "kind", "detail"} and kept["error"] == str(timed) and kept["kind"] == "timeout"
assert llm.failed(ValueError("no such folder")) == {"error": "no such folder"}

# ---- harness profiles: named profiles with their own env, and the legacy harness object as profile "harness"
runs = []


def capture(args, **kw):
    runs.append((args, kw))
    return subprocess.CompletedProcess(args, 0, json.dumps({"answer": {"ok": True}}), "")


saved = llm.APP, llm.CONFIG
saved_env = {k: os.environ.get(k) for k in ("PR_REVIEW_TEST_KEY", "PR_REVIEW_TEST_MISSING", "ANTHROPIC_API_KEY")}
subprocess.run = capture
try:
    with tempfile.TemporaryDirectory() as d:
        llm.APP, llm.CONFIG = pathlib.Path(d), pathlib.Path(d) / "pr-review.config.json"

        # No config file: the built-in Claude profile is active, its argv runs as today, and there is no harness.
        assert llm.active() == "claude" and llm.harness() is None and llm.harness_label() == "Claude Code"
        assert llm.profile()["builtin"] is True and llm.profile()["command"] == ["claude", "-p", "--model", "{model}"]
        llm.claude("Feature", "p", model="sonnet", schema={"type": "object"})
        args, kw = runs[-1]
        assert args[:4] == ["claude", "-p", "--model", "sonnet"], args
        assert kw["env"]["GIT_TEST_DISALLOW_ABBREVIATED_OPTIONS"] == "1"

        # A broken harnesses entry is kept with what it has, and never raises.
        llm.CONFIG.write_text(json.dumps({"harnesses": {"bad": "not a profile"}}))
        assert llm.profiles()["bad"]["name"] == "bad" and llm.profiles()["bad"]["command"] is None

        # A legacy harness object with no command is no harness at all: the Claude path, exactly as 0.15 did.
        for empty in ({}, {"label": "Half"}):
            llm.CONFIG.write_text(json.dumps({"harness": empty}))
            assert llm.active() == "claude" and llm.harness() is None and "harness" not in llm.profiles(), empty
        llm.claude("Feature", "p", model="sonnet")
        assert runs[-1][0][:4] == ["claude", "-p", "--model", "sonnet"]

        # The legacy harness object is the profile named "harness": its argv runs, its timeout is used.
        llm.CONFIG.write_text(json.dumps({"harness": {"command": ["legacy", "run", "--model", "{model}"], "label": "Legacy", "timeout": 42}}))
        assert llm.active() == "harness" and llm.harness() == ["legacy", "run", "--model", "{model}"]
        assert llm.profile()["name"] == "harness" and llm.profile()["timeout"] == 42
        llm.claude("Feature", "p", model="m1", schema={"type": "object"})
        args, kw = runs[-1]
        assert args[:4] == ["legacy", "run", "--model", "m1"] and kw["timeout"] == 42, (args, kw["timeout"])

        # A named profile: its argv and env reach the run; ${VAR} reads os.environ; null unsets; the context wins.
        os.environ["PR_REVIEW_TEST_KEY"] = "secret"
        os.environ["ANTHROPIC_API_KEY"] = "from-the-window"
        llm.CONFIG.write_text(json.dumps({
            "harness": "gateway",
            "harnesses": {"gateway": {
                "label": "Gateway", "command": ["gw", "run", "--model", "{model}", "{prompt}"], "timeout": 900,
                "env": {"OPENAI_BASE_URL": "https://gateway.example/v1", "OPENAI_API_KEY": "${PR_REVIEW_TEST_KEY}",
                        "ANTHROPIC_API_KEY": None},
                "models": {"provider": "gw", "prefix": "anthropic/"}}}}))
        assert llm.active() == "gateway" and llm.harness_label() == "Gateway"
        env = llm.env_for({"id": "red", "env": {"OPENAI_BASE_URL": "https://context.example/v1"}}, profile=llm.profile())
        assert env["OPENAI_API_KEY"] == "secret" and env["OPENAI_BASE_URL"] == "https://context.example/v1", env
        assert "ANTHROPIC_API_KEY" not in env, "a null in the profile unsets it"
        llm.claude("Feature", "p", model="anthropic/x", context={"id": "red", "env": None}, schema={"type": "object"})
        args, kw = runs[-1]
        assert args[:2] == ["gw", "run"] and kw["env"]["OPENAI_API_KEY"] == "secret" and kw["timeout"] == 900
        assert "ANTHROPIC_API_KEY" not in kw["env"]

        # A ${VAR} that is not set fails the run, in a sentence that names the variable.
        os.environ.pop("PR_REVIEW_TEST_MISSING", None)
        cfg = json.loads(llm.CONFIG.read_text())
        cfg["harnesses"]["gateway"]["env"] = {"OPENAI_API_KEY": "${PR_REVIEW_TEST_MISSING}"}
        llm.CONFIG.write_text(json.dumps(cfg))
        for call in (lambda: llm.claude("Feature", "p", model="anthropic/x"),
                     lambda: llm.run_harness("Feature", "p", model="anthropic/x", profile=llm.profile())):
            try:
                call()
                raise AssertionError("a missing variable must raise")
            except llm.RunFailed as e:
                assert e.kind == "harness" and "PR_REVIEW_TEST_MISSING" in str(e) and "Gateway" in str(e), str(e)

        # A named profile with no command refuses the run: it must not send the work to another provider's CLI.
        llm.CONFIG.write_text(json.dumps({"harness": "typo", "harnesses": {"typo": {"label": "Typo"}}}))
        for call in (lambda: llm.claude("Feature", "p", model="m"),
                     lambda: llm.run_harness("Feature", "p", model="m", profile=llm.profile())):
            try:
                call()
                raise AssertionError("a named profile with no command must raise")
            except llm.RunFailed as e:
                assert e.kind == "harness" and "Typo" in str(e) and "command" in str(e), str(e)

        # A name no profile has is an error that lists the profiles it knows.
        llm.CONFIG.write_text(json.dumps({"harness": "nope", "harnesses": {"gateway": {"command": ["gw", "run"]}}}))
        try:
            llm.claude("Feature", "p")
            raise AssertionError("an unknown profile must raise")
        except llm.RunFailed as e:
            assert e.kind == "harness" and "nope" in str(e) and "gateway" in str(e) and "claude" in str(e), str(e)

        # A named claude profile with no command is still the built-in Claude Code command.
        llm.CONFIG.write_text(json.dumps({"harnesses": {"claude": {"env": {"ANTHROPIC_BASE_URL": "https://gateway.example"}}}}))
        assert llm.active() == "claude" and llm.harness() is None
        assert llm.profile()["command"] == ["claude", "-p", "--model", "{model}"]
        llm.claude("Feature", "p", model="sonnet")
        assert runs[-1][0][:4] == ["claude", "-p", "--model", "sonnet"]

        # The built-in profile named in harnesses: still `claude -p`, now with the profile's env.
        llm.CONFIG.write_text(json.dumps({"harnesses": {"claude": {
            "env": {"ANTHROPIC_BASE_URL": "https://gateway.example", "ANTHROPIC_API_KEY": "${PR_REVIEW_TEST_KEY}"},
            "models": {"provider": "gw"}}}}))
        assert llm.active() == "claude" and llm.harness() is None
        llm.claude("Feature", "p", context={"id": "x", "env": None}, model="sonnet")
        args, kw = runs[-1]
        assert args[:4] == ["claude", "-p", "--model", "sonnet"] and kw["env"]["ANTHROPIC_BASE_URL"] == "https://gateway.example"
        assert kw["env"]["ANTHROPIC_API_KEY"] == "secret"
finally:
    subprocess.run = real
    llm.APP, llm.CONFIG = saved
    for name, value in saved_env.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value

# ---- a reasoning level the runner does not know: one retry without it, and the level recorded for the panel
with tempfile.TemporaryDirectory() as d:
    llm.APP, llm.CONFIG = pathlib.Path(d), pathlib.Path(d) / "pr-review.config.json"
    PROF = {"name": "runner", "label": "Runner", "command": ["runner", "run", "--model", "{model}", "{prompt}"],
            "env": {}, "timeout": None, "models": {}, "builtin": False}
    BASE = "aircall-llmgateway/anthropic/claude-opus-5-5"
    seen = []

    def variant(args, **kw):
        seen.append(args)
        if len(seen) == 1:
            return subprocess.CompletedProcess(args, 1, "", f"Error: Variant unavailable for {BASE}: high\n")
        return subprocess.CompletedProcess(args, 0, json.dumps({"answer": {"ok": True}}), "")
    subprocess.run = variant
    try:
        meta = {}
        got = llm.run_harness("Review analysis", "p", model=f"{BASE}#high", profile=PROF, meta=meta)
        assert got == {"ok": True}, got
        assert len(seen) == 2 and seen[1] == ["runner", "run", "--model", BASE, "p"], seen
        assert meta["effortFallback"] == "high" and meta["model_id"] == BASE, meta

        # Another failure is no variant problem: no second call, and the sentence says what the runner said.
        seen.clear()

        def boom(args, **kw):
            seen.append(args)
            return subprocess.CompletedProcess(args, 1, "", "boom\n")
        subprocess.run = boom
        try:
            llm.run_harness("Review analysis", "p", model=f"{BASE}#high", profile=PROF)
            raise AssertionError("a failed run gave an answer")
        except llm.RunFailed as e:
            assert e.kind == "harness" and "boom" in str(e) and "Choose another model" in str(e), str(e)
        assert len(seen) == 1, "another error was retried"

        # The level is unknown on the second call too: the run fails after that one retry, with no note.
        seen.clear()

        def both(args, **kw):
            seen.append(args)
            return subprocess.CompletedProcess(args, 1, "", f"Error: Variant unavailable for {BASE}: max\n")
        subprocess.run = both
        meta = {}
        try:
            llm.run_harness("Review analysis", "p", model=f"{BASE}#max", profile=PROF, meta=meta)
            raise AssertionError("a run without a usable model gave an answer")
        except llm.RunFailed as e:
            assert "Variant unavailable" in str(e), str(e)
        assert len(seen) == 2 and "effortFallback" not in meta, (seen, meta)
    finally:
        subprocess.run = real
        llm.APP, llm.CONFIG = saved
print("ok")
