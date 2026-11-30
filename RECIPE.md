# Corgi · PR review

AI-guided pull request review for Herdr. Instead of a wall of files, you get the change as a story: grouped into layers by intent and ordered risk first, an architecture map of which components changed and how they connect, and a security blast radius of what calls into the change. In the diff, debugger-style sample values sit next to the changed lines, so you see what flows in and out of a function without running it. Comment on lines like on GitHub and submit one review, or send the findings to the agent that wrote the code.

**Hosts, providers and the AI harness.** Three axes, independent of each other. The host comes from the repository's
remote (`host.js`, `host.py`): `github.com` is GitHub and is read and written through `gh`; a `gitlab.*` host (or one
named in `pr-review.config.json`'s `host`) is GitLab and goes through `glab` (`mrs.py` for the merge request list,
diff, discussions, threads, a file at the head, visibility, and posting). Unknown hosts are neither. The models come
from a provider catalog: `providers` declares each one by name (`{baseUrl}/models`, cached as the provider returned it
for six hours), and the review picks the provider. The runner is separate: the AI runs on the active harness profile
from `harnesses` (`harness` names it; absent: the built-in `claude`), with `{model}` and `{prompt}` filled in and the
answer read as the JSON object it prints. A profile carries its own `env` and `timeout`; a config with no `providers`
keeps its `models` (a shortlist, or a `command` that prints one id per line) as the picker. A profile named `claude`
is the built-in Claude Code command, so its `env` points Claude Code at another endpoint. Setup treats the programs as
one-of groups (`gh` or `glab`, and `claude` or a profile's program), so a group blocks only when none of its members
is usable.

On the right of the window, a panel shows the diff of the focused space's
branch against its PR base (or any PR you pick) with comments on lines that go to the agent who wrote the code.
"Review" switches to a full-window layout: the AI's walkthrough of the PR in layers on the left, every diff line
on the right with suggestions, reviewer findings and comments inline, and pages for the overview, the security
blast radius, the architecture impact and fix verification. In the UI, a GitLab merge request is called MR where
GitHub's is called PR, and generic text says "the host".

![The review layout's overview of a demo PR](preview.png)

## What you see

**The panel** (`mods/pr-review`, no props; docks right, 380 px), theme colors throughout, a card with 10 px
corners and a 1 px `border`:

- Header, at least 42 px: the PR title (`#42 feat(invites): …`, semibold, up to two lines) or `vs origin/main`;
  small pills (10 px text, 4 px corners, `border`, `muted` text, `foreground` on hover): `↻`, `GitHub ↗`; then the
  one filled button (`solid`, 26 px, 12 px semibold): `Review`, or `Resume` once this PR's review was started.
- A red-tinted banner (`ansi1` at ~11 % alpha) "Needs gh or glab to work. [Open Setup]" when no member of a required
  group is usable, naming the group's members.
- **In progress** (11 px semibold `muted`): up to 3 started reviews, then "Show all"; each `#n title` (12.5 px),
  its risk chips (see the list below), a wrapping line like `1/10 layers · 1/17 files · 1 comment · 3 open
  findings` (11 px `muted`), a context tag when a plug-in supplies several contexts, and `Resume`. A click on the
  row shows the PR's diff. A PR shown here is not repeated in the list below.
- A yellow banner (`ansi3` ~11 %) "This PR belongs to …" with `Switch to …` and `Clear` when the picked PR's
  context is hidden by the current view.
- `PRs ▾` opens a 360 px list: source tabs `Mine` / `This repo` / `This space` / `Review requested` / `Sessions`,
  an "Open PR… URL or owner/repo#123" field, a `Triage PRs` and a `Setup` pill, then one row per PR:
  title, state (`open` `ansi2`, `draft` `muted`, `merged` `ansi5`, `closed` `ansi1`), one pill into the review
  (`Review`, or `Resume` once started; open and draft PRs only), a second line in `muted` (repo · @author · review
  decision · +/− · age, or the session's title), then chips: the risk signal from cached data (`Highest finding:
  high` in the severity's color, and a tinted `⛨ Security` chip in `ansi1` when an open finding is about security;
  nothing without a cached analysis or findings) and the triage chips (`● P1` in `ansi1`, `P2` `ansi3`, `P3`
  `muted`; "Deep review", …) with the "why" in an accent quote bar on the picked one. Merged and closed PRs are
  folded under a `▸ Merged or closed (n)` row. An empty list is one `muted` sentence that says what to do ("Open a
  space on a GitHub repo to list its PRs.").
- `Mine` is fetched, not in memory: open PRs and merge requests assigned to you or opened by you, on GitHub
  (`gh search prs --assignee=@me`, `--author=@me`) and on GitLab, merged by URL into one list cached in
  `sources.json` with a ↻. This space's repository comes first, the rest fold under `Other repos or older`. If one
  host cannot be asked, the list shows the other's and names the host that failed; it errors only when neither
  answered. `Sessions` is the old `Mine`: the PRs your Claude sessions opened (`prs.json`), read in memory and
  never reloaded, and the list that still carries the session, so comments reach the agent that wrote the code. A
  space with no remembered pick starts on `Mine` (`This space` when a branch checked out here has an open PR).
- `Review requested` is asked of both hosts, as `Mine` is: GitHub's `gh search prs --review-requested=@me` and
  GitLab's open merge requests where you are a reviewer (`mrs.py reviewer_requests`, with the username from
  `glab api user`), merged by URL into one list in `sources.json` with a ↻. If one host cannot be asked, the list
  shows the other's and names the host that failed; it errors only when neither answered.
- The file list (28 px rows, up to 200 px): folder dimmed, file name, `● n` comments in `accent`, `+/−`.
- A Diff / File toggle and `VS Code ↗` for the open file; File shows the file in a read-only editor (markdown
  rendered).
- The diff: 20 px rows in the terminal font at 11 px, line number in `dim`, added rows on `#2ea0431a`, removed on
  `#f851491a`, syntax colors from the theme's ANSI colors; comments as small cards under their last line.
- A "2 pending comments in 1 file" bar with `Discard` and a `Finish your review` pill, which opens the review
  layout with its popover of that name (a branch without a PR has `Send to agent` there instead).
- The ask box: "On: file line 12", presets `Explain` and `Look up docs`, an input, `Comment` and a solid `Ask`.
- **Walkthrough** replaces the diff with the AI analysis in reading order, one layer at a time.
- **Setup** replaces the diff with three groups (Required, Optional, Go to definition): each program with ✓ in
  `ansi2`, `missing` in `ansi1`, `not installed` in `muted` or `logged out` in `ansi3`, what it enables
  ("Go to definition and Impact in Java need jdtls"), the install command in mono, `Copy` and `Install in terminal`.

**The review layout** (`mods/pr-review/review-layout.json`, written to `layouts/` on first use): a column, no system
title bar (traffic lights at 12, 16):

- The bar (52 px, `chrome`, draggable; the mod with `{part: "bar"}`, left padding 84 px): `← Back`, `#n title`
  (14 px semibold), `owner/repo#n`, a state badge, a context tag (only with several contexts), merge risk and
  review effort badges, `Pre-merge checks ✓ n ✗ n`, `Mark done`, a round `?` (the keys popup), `Reviews ▾`,
  `Values: On`, the provider picker (only when the config declares more than one; the pick is kept per review, and
  with no pick the first declared provider is used), the model picker (the active provider's catalog: its pinned models
  first, then `All N models…`, a searchable list; each option with its price or "price not reported"; with no provider
  declared, the active profile's own models; on the built-in Claude Code profile, its own classes, Sonnet or Opus among
  them, never Haiku: it reads and judges code), the effort control beside the model when that provider's models publish
  reasoning levels: it sets the level the analysis and the reviewers run at, and the level travels inside the model id
  (PROVIDERS.md), then the shown analysis' model and cost (it truncates first when the window is narrow) and, at the
  right, GitHub's green (`#238636`) `Finish your review ▾`, with the count n while n
  comments are pending. The runner is not in this row: `harness` names the profile in `harnesses` whose `command` runs
  the call, and Setup checks its program.
- The body (`{part: "review"}`): a 420 px left column with the tabs `Files · n`, `Analysis · n`, `Comments · n`,
  `Findings · n`; a tab's help text opens under the tab row after a short rest.
  Analysis: on top the PR's pages as a small group (Overview, Architecture impact with a plain `Changed`, Security
  blast radius with a plain `⛨ n` in its worst severity's color), then `‹ Prev`, `Next ›`, `Re-analyze` (its tooltip has the run's model, cost, time and age), and
  `Layers / By focus` only when the two orders differ; a yellow "Needs your attention" box with the merge blockers
  by severity, security first, one line each (five, then "n more"), folded to its heading while a layer is open
  and, under the pages, when it would leave a short column too little room for the layers;
  the layers (number, title, the highest unresolved severity with its count such as `2 high`, `⛨` when one of them
  is a security finding, "n of m files viewed", why it matters; the current one expanded with its files, each with a
  "Viewed" tick, the explanation, check questions and flow cards). A layer shows ✓ once every file in it is ticked
  as viewed; nothing else ticks it.
  Files: "n of m files viewed", then the tree; a file row has its status letter, name, `⛨`, the highest unresolved
  severity with its count in that severity's colour, "n comments", `+n −n` and a 16 px tick whose click target is
  the row's right end.
- On the right one virtual list of 22 px rows: the step header, then each hunk with old/new line numbers,
  `+` rows tinted `#2ea043`, `−` rows `#f85149`, and inline: AI notes (one muted line, a click opens the text;
  `a` adds it as a comment, `x` hides it) and findings, one per file and line (severity badge, its sources with
  their severities, its state, `Add to review`, `Ask an agent…`, `Fix with agent…`, `Dismiss finding`).
- Commenting as on GitHub's "Files changed": hovering the line numbers shows a `+`. The composer is two list rows
  under the selection's last line (168 px and 48 px, `accent` border): "Comment on lines 13–15", a fixed-height
  textarea, then `Suggestion` (inserts a GitHub suggestion block with the selected lines), `Cancel`,
  `Add single comment` and a solid `Start a review` / `Add review comment`. A comment whose lines are outside the PR
  diff (opened context) gets the badge "not in the diff: will go into the review body". Pending comments show as
  threads under their last line: `You`, a `Pending` badge, the text, `Edit`, `Delete`. GitHub's own review
  comments on the PR show there too, read only.
- `Finish your review` opens a 460 px popover at the top right of the body: a summary textarea, radios
  `Comment` / `Approve` / `Request changes` with GitHub's descriptions, `Send to: GitHub | Agent session` (only
  when the PR has a session), a preview of what goes out ("Posts one review to owner/repo#n: Comment, 2 line
  comments, 1 in the body." and the lines), `Discard 1 pending comment…` (asks first) and a green `Submit review`.
  The findings suggest a verdict next to the choice and never pick it; `Approve` over an unresolved finding of high
  severity asks once; `Insert blockers` drafts the body from those findings; a `Dry run` chip shows `"dryRun": true`.
- **Architecture impact** and **Security blast radius**: groups as dashed frames of cards (title up to 2 lines,
  description up to 3, type, "Open ↗" to the code, a status chip: ADDED `ansi2`, CHANGED `accent`, UNCHANGED
  `muted`, REMOVED `ansi1`). Every call points left to right. Inside a group a node sits right of its caller, so a
  group can span columns. Groups whose columns overlap stack vertically (arch.js archLayout). Each call to the next
  column gets its own lane, an arrow and a numbered round badge, with a small hop where two unrelated lines cross.
  A call that would skip a column or close a cycle is a 16 px stub with a chip ("→ Target ⑭"). Hovering the chip
  highlights the target, and clicking it focuses the target. Three or more calls from one node into one group share
  one trunk that fans out in the group's left inset. Clicking a card focuses it: its lines and neighbours stay, and
  the rest drops to 25 % (hover: 55 %). A second click or Esc clears the focus. An orchestrator with `states` shows
  them as a lane in its card, and each state's call leaves at its row. An "Edges" list (blast radius: "How the
  context links to the changes", larger) has "① A → B: label" rows. Hovering a badge or row highlights that line.
  A Structural diff / Before / After toggle; the stats, legend and toggle wrap onto a second row when narrow.
- Sources: elements and intent/behavior statements may carry `source` (implemented with `evidence` file:line,
  existing in grey, spec dashed with a "spec" tag: only in the description or ticket). A legend row reads
  "Implemented · Existing · Spec only". "Check against the task" links to the spec-only elements it names.
- **Schema changes** (Architecture impact, only when the diff changes a database schema; schema.js + schema-view.js,
  no model, no database, nothing is run): a card per table that is added, changed, renamed or removed, with a row per
  column that changed (its sign, type and marks PK, FK, UQ, NN, IX, DF), the unchanged columns folded, and a line from
  a foreign key to the table it references (n to 1, 1 to 1, n to m). An unchanged table shows only when a relation
  connects it to a changed one. Read from SQL migrations (one folder is one series, in the order of the file names;
  the files the PR does not touch are the state before it, listed through safegit.py), Alembic revisions and a
  Prisma schema. Under the picture, "May be risky for live data": fixed rules worded as "may" (a dropped or renamed
  table or column, NOT NULL without a default on an existing table, a narrowed type, a new unique index, an index
  without CONCURRENTLY, a foreign key without an index, a migration without a way back). What a reader does not
  understand is "changed, details not read" or named as not read. In the Markdown: a Mermaid `erDiagram`, a table
  of the changes, the relations and the risk list.
- `↻ Refresh diagrams` (the page header) and `Refresh this view` (an expanded layer) run review.py in diagrams
  mode: one call ("Review diagrams") that redraws only the pictures for today's diff and merges them into the
  cached analysis. While it runs the button reads "Refreshing…". When it finishes, the pictures say "updated for
  <head>", or "diagrams from an older diff" when the head moved since.
- **Infrastructure changes** (Architecture impact, only when the diff has Terraform or a CloudFormation/SAM template;
  infra.js, no model and no `terraform` call): a card per resource that is added, changed, removed or may be replaced
  (dashed; only for arguments known to force a new resource, such as `name` or `function_name`), with its changed
  arguments, and an arrow to what it refers to. Unchanged resources show only when a reference connects them to a
  changed one; a removed resource that is still referenced says so. A changed backend or provider stands above the
  picture, changed variables, locals and outputs under it. A value whose name looks like a secret is never written
  out. The line under the title says it is derived from the diff, not from a plan.
- A layer can carry several `visuals`; more than two show as tabs. A `state_machine` is drawn top to bottom
  (arch.js stateLayout): a start dot, states by layer, an end ring. A choice forks into columns, and Parallel/Map
  branches sit side by side in their block. Transitions back go up a rounded return lane on the left. Self-loops
  are a small loop on the card edge. Catch/Retry are stubs to the right. Labels read "event [guard] / action".

**Added in 0.3:** the left column is resizable (560 px by default, 340 px to 65% of the window). The header has two
rows: the title and the actions (Fix selected, Run review, Finish your review), then risk, effort, checks, the model
dropdown, Values, help and a ⋯ menu. Comments are compact cards (a stripe in the source's colour, one header row, the
text, replies, Reply). The Architecture page has an Ask button, Fit, and a canvas that scrolls sideways by itself.
The Ask drawer sits at the right edge (380 px, foldable to a 28 px strip). A Comments tab sits next to Findings.
Explore shows Overview, Layers, Architecture and Files for a topic, without a diff.

## How it behaves

- Agent status isn't shown; agents are only targets: the panel's "Send to agent" (a branch without a PR) and "Ask", the review layout's
  "Submit review" sent to the agent session, and "Fix" go to the PR's session
  agent if it is live, else `claude --resume <session>` in a new tab, else this space's agent, else a new
  agent tab (the active harness profile's `agent` command when it has one, else `claude`), with the prompt as its task.
  A fix's "Main agent" is always a new tab; "Fix" only types into a session through its "This session" target. A
  harness tab's text is recorded in `pr-data/pending-tabs.json` before it waits, and any copy of the mod sends it once
  the agent is ready.
- Clicking a diff line selects it (shift-click a range); type and Enter adds a comment; `j/k` next/previous
  change, `n/p` file, `c` comment, Esc clears.
- In the review layout, a click on a line number (or `c` on the selected line) opens the composer there;
  shift-click extends it to a range. One composer at a time; focus goes into it; ⌘↩ adds the comment to the
  pending review, Esc cancels. `Add single comment` posts just that comment now. Pending comments are saved per PR
  (`pr-data/reviews.json`) and survive tab switches and restarts.
- `Submit review` to GitHub posts one review with all pending comments in a single
  `gh api -X POST repos/{owner}/{repo}/pulls/{n}/reviews --input -` (JSON on stdin, under the PR context's env):
  `commit_id` the PR head, `event` COMMENT / APPROVE / REQUEST_CHANGES, `body` the summary plus the comments outside
  the diff with their file and lines, `comments` `{path, line, side, start_line?, start_side?, body}`. Pending
  comments clear only on success; the popover then shows the review's URL with `Open`, on failure the error (with
  the line comments it tried). To the agent session the same review goes as one prompt with the verdict and
  summary. Default: the agent session when the PR came from one, else GitHub.
- `Review` switches to the review layout (and remembers the layout to come back to); `← Back` / Esc returns.
  The first time, the mod writes `review-layout.json` to `layouts/review.json`; when a `review` layout that isn't
  this mod's is already there, it uses `layouts/pr-review.json` instead. It never overwrites a file.
- The AI analysis never runs by itself: "Analyze with <the picked model's name>" starts it detached; a spinner shows
  the time and the cost cap (a harness profile has none: its command and `timeout` decide); it can take minutes.
  After a push, "Only new changes" analyses just the new commits.
- `Reviews ▾` lists Claude code review, Security review and (when installed) Codex review with their last run;
  Run starts one in the background on a checkout of the PR head; findings appear inline and under Findings. A run
  whose process ended without a result shows `stale` there, with the reason and a `Run again` button.
- `Fix with agent…` sends findings to an agent, which reports back per finding. The preview names the account's
  config folder, what the agent gets and may do, and that it cannot push (`git push` and `gh pr create` are denied).
  It offers three targets: `Sub-agent` in its own worktree, only with Claude Code installed (it runs `claude --bg`),
  `Main agent` as a new tab in the PR's checkout (the active harness profile's `agent` command when it has one, else
  Claude Code), and `This session` when the PR has a live agent and is trusted without a stranger's comment, the only
  target that types into an existing session.
  A fix that runs in the PR's checkout commits its work and pushes it to the PR's branch when it is done; a sub-agent
  fix never pushes, and `Apply to PR` brings it in.
  `Fix several…` lets you tick which findings one agent fixes together. Security findings go one at a time.
  A `Main agent` or `This session` fix works in the review's checkout of the PR head, which `worktree.py` leaves on no
  branch, so that checkout is put on the local branch `pr-review/<number>` first (a dirty checkout starts nothing, and
  the note says to commit or stash); a commit there is on a branch and not only in the reflog of a detached HEAD.
  While an agent still works in that checkout, a PR head that moves sets one note and leaves the checkout where it is,
  so the tree the agent was started on does not move under it; a later check moves the head once that fix ends, and
  detaches the tree again with the `pr-review/<number>` branch left on disk. If that folder is on a branch of someone
  else's, `worktree.py` refuses it and the Analysis tab says which branch it is on and offers `Detach checkout` (only
  for a clean tree), instead of the review reporting no local checkout at all.
  The Findings tab lists every finding in six groups: Unresolved, Fix in progress, Fix ready, In the PR, Verified and
  Won't fix. Each group follows git and the one check, not the journey. `worktree.py contains` says whether the fix
  agent's commit is in the PR head, as an ancestor or as the same change on another commit (a cherry-pick, a rebase, a
  reworded message). So Fix ready (Apply to PR, Discard) becomes In the PR (Verify) once the head carries the fix. A
  force-push that takes the change away turns it back. A fix whose agent reported nothing is judged by the commits that
  touch its file since it was sent, which is weaker than a verified fix; a report that says fixed but names no commit,
  or one this clone does not have, says exactly that on its row and offers Fix again, because there is nothing to
  apply. Verify is the only model call. It reads the PR head and moves a fixed finding to Verified, a broken one back
  to Unresolved, and leaves an unclear one as it was. A
  fix in progress, ready or in the PR keeps its finding unresolved: in the diff, counted, and a blocker when high.
  While a fix's agent works, its row offers `Go to tab` to select that tab and focus its pane, and a job recorded
  before the tab was known offers `Go to fix` to peek at its terminal.
- "Ask an agent…" pastes the finding into the live agent's terminal in a floating window without sending it (or
  into a chat mod's bubble, PROVIDERS.md); without a live agent it starts one in a new tab, in manual mode, on the
  review's checkout of the PR head. Its preview says which of these happens.
- The analysis writes in the `language` setting; prompts are English.
- Progress (checked layers, seen files, where you were) is kept per PR and restored on Resume.

**Added in 0.3:** Ask (one call, "Review: architecture question") answers with text, the cards and edges it is
about and file:line evidence; a short thread per PR is kept in pr-data/deep.json. Pin turns an answer into a private
note on its card, edge or lines; notes never go out. Show details (one call, "Review: drill down") draws a card or a
layer from the inside, cached per card path and diff head. Explore (one call, "Explore: walkthrough", read-only tools
in the repo) keeps the newest 20 explorations. Every send to an agent opens a preview first. Fix starts a sub-agent
(`hc run --parent <PR agent>`) in a worktree on fix/<pr>-<id> (in Herdr's folder for worktrees, `<worktrees.directory>/<repo>/<branch>`), started at the PR head. The sub-agent commits there and stops: it cannot
push and hands its fix to nobody. Apply to PR cherry-picks onto a clean checkout of the PR's branch (Hand over… asks the PR agent instead). The
GitHub submit posts only the ticked items. The analysis writes every hunk to its run folder with an index and splits
big PRs into cohort passes and a merge pass under one cap.

## Built from

- `mods/pr-review/review-layout.json` (installed as `layouts/review.json`): `root` column (`titlebar: "none"`,
  `traffic_lights: [12, 20]`, `resizable: false`, 1 px `border` divider) with `review-bar` (52 px, `window_drag`,
  `{mod: "pr-review", props: {part: "bar"}}`) and `review-body` (`{part: "review"}`).
- `mods/pr-review`: `main.js` (the panel; mixes in `review.js` for the layout parts and the `reviews` popup and
  `agentbar` window title), `pr.js` (pure: diff parsing, prompts, registry, triage, pre-merge checks),
  `arch.js` (pure: the diagram layout with lanes, ports, hops and badges), `stack.js` (diagram and card
  drawing), `infra.js` + `infra-view.js` (pure: resources and references read from Terraform and CloudFormation files
  of both sides of the diff; and their part of the Architecture page), `syntax.js` (highlighting), `defs.js` + `lsp_bridge.py` (go-to-definition through language
  servers kept warm by one local bridge), `impact.js` + `impact-view.js` (the Impact picture: changed functions
  and their callers, from the bridge's `/symbols` and `/references`), `context.js` (optional contexts), `setup.js` + `setup-view.js`
  (Setup), and Python helpers: `prs.py` (PRs from Claude transcripts + `gh pr view`), `worktree.py` (the PR head's
  checkout, `<worktrees.directory>/<repo>/pr-review-<number>`: one per PR, three per repository, never a folder inside
  the clone), `review.py` (the analysis), `reviewers.py`, `verify.py`, `triage.py`, `related.py`
  (related PRs, CI checks, mergeability), `llm.py` (`claude -p` with a JSON schema and a budget cap, optional
  ledger, the harness profiles) and `models.py` (the CLIs' and the providers' model catalogs).
- `herdr`: `exec`, `hc send`, `run` (`tab.new`, `tab.select`, `layout.switch`, `pane.focus`,
  `terminal.paste`), `openOverlay` (popup and window), `readTextFile` / `writeTextFile` (compare-and-swap),
  `watchFolder`, `shared` / `setShared`, `nextCommand` (`pr-review.page:arch`, `pr-review.step:n`, …).
- Programs: `git` (2.46 or later for the full push lock), `gh`, `claude`, `python3`, optionally `codex` (with
  permission profiles), `bwrap` on Linux (the probes' sandbox), `acli`, language servers, `code`.
- Data in `pr-data/` (cache bounded to 200 files / 50 MB); settings in `pr-review.config.json`.
- The Analysis tab's clone banner: when no clone is found, `worktree.py` exits 3 with the folder it would clone into.
  The banner offers "Clone to <folder>" and "Choose folder…". The picked parent is kept per repository in shared
  `review.cloneRoots` (`{ "<owner>/<repo>": "<parent folder>" }`, newest 50) and becomes the first `--root` for that
  repository. The configured `cloneRoot` folders stay as fallbacks. "Choose folder…" runs the check again without
  `--clone`, so the banner names the exact destination, and the pill still does the clone.
- A clone the mod made goes after 30 idle days, and only then if the tree is clean, the host reports no open PR or MR, and
  no review worktree of that repository was used within those days (`cleanup.py`), so an old worktree does not keep it.
  Review worktrees already go after 7 days, and a repository keeps three (`worktree.py`). The panel
  records each clone it made, and when a checkout last used it, in `pr-data/clones.json`
  (`{"<owner>/<repo>": {"path", "at", "used"}}`, epoch seconds, newest 200 repositories). It runs that pass once a
  day, on its first open, in the background: one muted sentence
  when something went, nothing otherwise. `Clean up…` on the PR list shows each clone as `repo · path · 42 days ·
  180 MB`, a `Clean up all eligible` row, and the reason for each clone that stays; a click on an eligible row
  removes that one. The panel never deletes a folder itself: both the pass and the list ask `cleanup.py`.

## Watch out

- Every exec costs 0.3–0.5 s: diffs, PR info and repo facts are memoized; diffs are cached per head.
- The analysis can run 15 minutes, longer than `exec` waits: it runs detached and writes a status file the
  layout follows.
- `hc send` always presses Enter, so drafts go through the clipboard and `terminal.paste`.
- The virtual list takes clicks by x position (one handler per list); measure the mono font's character width.
  Its rows can't hold handlers or create state: the composer's `TextareaState` is made in init, its buttons are
  placed by x, and a press in the list doesn't take the keyboard while the composer is open.
- The bar and the body are two copies of the mod: the bar's button sends `pr-review.finish`, the body draws the
  popover and publishes the pending count in `review.meta`.
- Every row height is stated up front, so the composer's textarea has a fixed height (it scrolls inside).
- Diagram text heights are estimated (29 / 38 characters per line); cards clip to 2 + 3 lines with an ellipsis
  and show the whole text as a tooltip.
- A column with more than 7 cards keeps barycentre order only (no exhaustive crossing search).
- Without the Claude `/code-review` command the Claude reviewer runs as a plain prompt.
- A frame that throws is Herdr's banner ("This view could not be re-rendered; showing the last version that worked")
  and nothing else: `herdr-app status` reports files and mods, never frames. The review writes each exception with its
  stack to `pr-data/render-errors.jsonl` (one line per distinct failure, the newest 50), so a frame that breaks can be
  read from outside.
- Nothing installs programs: Setup only pre-types commands.

- Explore trusts a folder only when it is your github.com repo or you trusted it; anything else starts in Restricted
  Mode, like other people's PRs.
- The comment cards are rows of the diff's virtual list: their clicks are placed by x, so their header buttons sit at
  fixed positions.

## Demo data

`demo/fixtures/` holds a complete example in the real formats: `repo/base` and `repo/head` (the invented
`acme/bookshelf` before and after PR #7), `analysis.json` (the analysis answer as `review.py` returns it; hunk
references are written `@<path>` and `demo/seed.mjs` turns them into aliases), `findings.json`, `related.json`,
`prs.json`, `sources.json` and `triage.json`. `demo/setup.sh` builds the repo and a Herdr home from them;
`demo/layouts/demo-panel.json` shows the panel alone. Build against them before touching real PRs.

## Done when

- `herdr-app check mods/pr-review` passes and every `test_*.mjs` / `test_*.py` passes without network.
- In the demo (`"dryRun": true`), a click on a line number opens the composer under it, the seeded pending comment
  shows as a thread, and `Submit review` writes the payload to `pr-data/review-dry-run.json` instead of posting.
- The panel shows the focused branch's diff; a comment and "Send to agent" reach the space's agent.
- `PRs ▾ → This repo` lists the repo's open PRs; `Review` opens the layout on one; `← Back` returns.
- "Analyze" produces layers, an Architecture impact page where no line runs through a card and every connection
  has its badge and legend row, and a blast radius that says "No security review yet" before one ran.
- Setup lists every program with its state and "Install in terminal" opens a tab with the command typed in, not
  run.
