"""Run: python3 test_prs.py  (no network, no transcripts)."""
import json

import prs

use = lambda id_, name, **inp: json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": id_, "name": name, "input": inp}]}})
res = lambda id_, content: json.dumps({"type": "user", "timestamp": "2026-11-01T10:00:00Z", "cwd": "/repo",
                                       "message": {"content": [{"type": "tool_result", "tool_use_id": id_, "content": content}]}})

lines = [
    '{"type":"attachment","content":"- skill: ... then runs `gh pr create` https://github.com/a/b/pull/9"}',  # a mention, no call
    use("t1", "Bash", command="git push -u origin x && gh pr create --fill"),
    res("t1", "remote: Create a pull request for 'x' on GitHub by visiting:\nhttps://github.com/acme/api/pull/new/x\nhttps://github.com/acme/api/pull/42\n"),
    use("t2", "Bash", command="gh pr view 7"),  # not a create
    res("t2", "https://github.com/acme/api/pull/7"),
    use("t3", "Bash", command="gh pr create --fill"),
    res("t3", "Error: permission denied"),  # denied/failed: nothing created
    use("t4", "mcp__github__create_pull_request", owner="acme", repo="web"),
    res("t4", [{"type": "text", "text": '{"html_url":"https://github.com/acme/web/pull/3","url":"https://api.github.com/repos/acme/web/pulls/3"}'}]),
]
lines += [  # a shell function with one `gh pr create`, called for several repos: every URL counts, once
    use("t5", "Bash", command='pr() { gh pr create -R "$1" --fill; }; pr acme/a; pr acme/b'),
    res("t5", "https://github.com/acme/a/pull/1\nhttps://github.com/acme/b/pull/2\nhttps://github.com/acme/b/pull/2"),
    use("t6", "Bash", command="grep -rl 'gh pr create' ~/.claude/projects | xargs grep -ho 'https://github.com/[^\"]*'"),  # searching, not creating
    res("t6", "https://github.com/other/repo/pull/9"),
]
got = prs.created(lines)
assert [p["url"] for p in got] == ["https://github.com/acme/api/pull/42", "https://github.com/acme/web/pull/3",
                                   "https://github.com/acme/a/pull/1", "https://github.com/acme/b/pull/2"], got
assert got[0] == {"url": "https://github.com/acme/api/pull/42", "repo": "acme/api", "number": 42, "at": "2026-11-01T10:00:00Z", "cwd": "/repo"}

# A merge request opened with glab: the link comes from the output, with its nested group; --draft changes nothing
# here, and a merge request created beside a PR keeps both entries.
gl = [
    use("g1", "Bash", command="glab mr create --draft --source-branch feat/x --title 'Add x'"),
    res("g1", "Creating merge request for feat/x into main in g/sub/p\nhttps://gitlab.com/g/sub/p/-/merge_requests/12\n"),
]
assert prs.created(gl) == [{"url": "https://gitlab.com/g/sub/p/-/merge_requests/12", "repo": "g/sub/p", "number": 12,
                            "at": "2026-11-01T10:00:00Z", "cwd": "/repo"}], prs.created(gl)
both = gl + [use("g2", "Bash", command="gh pr create --fill"), res("g2", "https://github.com/acme/api/pull/43")]
assert [p["url"] for p in prs.created(both)] == ["https://gitlab.com/g/sub/p/-/merge_requests/12", "https://github.com/acme/api/pull/43"], prs.created(both)

# No link in the output: the branch's open MR, asked of mrs.py branches with the repo of the session's remote.
import pathlib  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
real_run, asked = prs.subprocess.run, []


def no_link(args, **kw):
    asked.append(list(args))
    if list(args[:4]) == ["git", "-C", "/repo", "remote"]:
        return subprocess.CompletedProcess(args, 0, "git@gitlab.com:g/sub/p.git\n", "")
    if str(args[1]).endswith("mrs.py") and args[2] == "branches":
        return subprocess.CompletedProcess(args, 0, json.dumps([{"number": 13, "title": "x", "url": "https://gitlab.com/g/sub/p/-/merge_requests/13", "state": "open"}]), "")
    return subprocess.CompletedProcess(args, 1, "", "no")
prs.subprocess.run = no_link
try:
    fell = prs.created([use("g3", "Bash", command="glab mr create --source-branch feat/y"), res("g3", "Creating merge request for feat/y into main\n")])
finally:
    prs.subprocess.run = real_run
assert fell == [{"url": "https://gitlab.com/g/sub/p/-/merge_requests/13", "repo": "g/sub/p", "number": 13,
                 "at": "2026-11-01T10:00:00Z", "cwd": "/repo"}], fell
assert asked[-1][-3:] == ["branches", "g/sub/p", "feat/y"], asked

# The scan: a session that opened an MR with glab gets its entry, and its state comes from mrs.py view, not gh.
with tempfile.TemporaryDirectory() as d:
    root = pathlib.Path(d, "claude"); proj = root / "projects" / "-repo"; proj.mkdir(parents=True)
    (proj / "12345678-1234-1234-1234-123456789abc.jsonl").write_text("\n".join([
        use("g4", "Bash", command="glab mr create --source-branch feat/x --fill"),
        res("g4", "https://gitlab.com/g/sub/p/-/merge_requests/13\n")]))
    data, cache = prs.DATA, prs.CACHE
    prs.DATA, prs.CACHE = pathlib.Path(d, "data"), pathlib.Path(d, "data", "cache")
    view = {"number": 13, "title": "feat: x", "url": "https://gitlab.com/g/sub/p/-/merge_requests/13", "state": "open", "isDraft": False,
            "headRefName": "feat/x", "headRefOid": "abc123", "baseRefName": "main", "updatedAt": "2026-11-01T10:00:00Z"}
    seen = []

    def view_only(args, **kw):
        seen.append(list(args))
        return subprocess.CompletedProcess(args, 0, json.dumps(view), "")
    prs.subprocess.run = view_only
    try:
        report = prs.run({"dirs": [{"id": "d", "dir": str(root)}]})
    finally:
        prs.subprocess.run = real_run
        prs.DATA, prs.CACHE = data, cache
    assert [(p["url"], p["repo"], p["number"], p["title"], p["state"], p["head"], p["base"]) for p in report["prs"]] == \
        [("https://gitlab.com/g/sub/p/-/merge_requests/13", "g/sub/p", 13, "feat: x", "open", "feat/x", "main")], report["prs"]
    assert report["errors"] == [] and report["asked"] == 1, report
    assert all(str(a[1]).endswith("mrs.py") and a[2] == "view" for a in seen), seen

# Contexts by the plug-in's rules, first rule wins: folder rules on the session cwd, remote rules on the repo URL.
rules = [{"path": "~/code/red", "context": "red"}, {"path": "~/code/blue", "context": "blue"},
         {"remote": "github\\.com[:/]acme/", "context": "blue"}, {"remote": "bookshelf", "context": "blue"}]
H = str(prs.HOME)
assert prs.context_for(H + "/code/red/Widget", "https://github.com/widget/widget", rules) == "red"
assert prs.context_for(H + "/code/RED/widget/", None, rules) == "red"  # case and trailing slash
assert prs.context_for(H + "/.herdr/worktrees/bookshelf/x", "https://github.com/acme/bookshelf", rules) == "blue"
assert prs.context_for(H + "/code/redder", "https://github.com/a/b", rules) is None  # a prefix is not a parent folder
assert prs.context_for(None, "https://github.com/x/bookshelf-thing", rules) == "blue"
assert prs.context_for(None, "https://github.com/x/y", [{"remote": "(", "context": "z"}]) is None  # a bad regex matches nothing
# pr.js hash() in Python, for cache names.
assert prs.fnv("") == "811c9dc5" and prs.fnv("a") == "e40c292c"
# One unreadable PR is not an outage; every asked state unread is (the panel backs off on 3).
assert [prs.exit_code(0, 5), prs.exit_code(2, 5), prs.exit_code(5, 5), prs.exit_code(0, 0)] == [0, 2, 3, 0]
print("ok")

# prune: a big diff's index and parts are one unit (counted once, dropped together)
import os, pathlib, tempfile, time
with tempfile.TemporaryDirectory() as d:
    prs.CACHE, prs.CACHE_FILES = pathlib.Path(d), 2
    for n in ["diff-aa-h1.json", "diff-aa-h1.0.txt", "diff-aa-h1.1.txt", "diff-bb-h2.json", "other.json"]:
        (prs.CACHE / n).write_text("x")
    for n, t in [("diff-bb-h2.json", 1), ("other.json", 2)]:
        os.utime(prs.CACHE / n, (t, t))
    prs.prune_cache()
    assert sorted(p.name for p in prs.CACHE.iterdir()) == ["diff-aa-h1.0.txt", "diff-aa-h1.1.txt", "diff-aa-h1.json", "other.json"]

# prune: a run folder older than RUN_KEEP goes; findings/replies of a gone or stale PR go unless a review, pending
# comments or threads still need them.
with tempfile.TemporaryDirectory() as d:
    prs.DATA = pathlib.Path(d); prs.CACHE = prs.DATA / "cache"
    for sub in ("cache/rv-aa-s.run", "cache/rv-bb-s.run", "findings", "replies"):
        (prs.DATA / sub).mkdir(parents=True)
    old = time.time() - 40 * 86400
    os.utime(prs.DATA / "cache/rv-aa-s.run", (old, old))
    urls = {k: f"https://github.com/o/r/pull/{k}" for k in (1, 2, 3, 4, 5)}
    for k, u in urls.items():
        for n in (f"findings/{prs.fnv(u)}.json", f"replies/{prs.fnv(u)}.jsonl"):
            (prs.DATA / n).write_text("{}")
            if k != 5: os.utime(prs.DATA / n, (old, old))  # 5: fresh
    (prs.DATA / "open-reviews.json").write_text(json.dumps([{"url": urls[1], "status": "in-progress"}, {"url": urls[4], "status": "done"}]))
    (prs.DATA / "reviews.json").write_text(json.dumps({urls[2]: [{"text": "x"}]}))
    (prs.DATA / "threads.json").write_text(json.dumps({urls[3]: {"at": 1, "threads": []}}))
    prs.prune_cache()
    left = sorted(p.name for p in (prs.DATA / "findings").iterdir())
    assert left == sorted(f"{prs.fnv(urls[k])}.json" for k in (1, 2, 3, 5)), left  # 4: done and stale
    assert [p.name for p in prs.CACHE.iterdir()] == ["rv-bb-s.run"]
    prs.prune_cache([urls[5]])
    assert f"{prs.fnv(urls[5])}.jsonl" not in [p.name for p in (prs.DATA / "replies").iterdir()]  # merged/closed long enough
print("ok prune")
