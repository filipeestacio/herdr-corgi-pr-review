# PR review: the plug-in contract (version 1)

The rules every mod in the herdr-corgi set shares (announcing, requests, providers, the context hook,
versions) are in [CONVENTIONS.md](https://github.com/saefty/herdr-corgi/blob/main/CONVENTIONS.md). This page has
what is specific to this mod.

pr-review works on its own. Everything here is optional: other mods add to it through shared state only, and
pr-review never reads another mod's files. Load order doesn't matter: pr-review reads these keys each time it
renders, and a plug-in can write them whether or not pr-review is installed.

## 1. Contexts: `pr-review.contexts`

A context is an opaque grouping of PRs: a client, a profile, a GitHub account, a work/personal split. A plug-in
supplies them; pr-review only uses what the document says. Without the key there is one implicit context,
`"default"`: no tags, no filtering, no extra env, clones in the `cloneRoot` setting.

```js
setShared("pr-review.contexts", {
  default: "blue",                                     // a space or PR nothing else matches
  spaces: { "<space id>": "red" },                     // optional: context per space
  rules: [                                             // optional: first match wins
    { path: "~/code/red", context: "red" },            //   a folder and everything under it (case-insensitive)
    { remote: "github\\.com[:/]red-org/", context: "red" }, // a case-insensitive regex on the repo URL
  ],
  contexts: {
    blue: {
      label: "Blue",                                   // the tag text (tags show only with two or more contexts)
      name: "the Blue profile",                        // optional: for sentences ("This PR belongs to …")
      color: "ansi4",                                  // a theme color name or #hex
      env: { CLAUDE_CONFIG_DIR: null },                // optional: env for claude/gh/git calls; null unsets
      cloneRoot: "~/code/blue",                        // optional: where this context's clones go
      show: { key: "mymod.view", values: ["all", "blue"] }, // optional: shown while shared(key) is one of these
      reveal: { key: "mymod.view", value: "blue" },    // optional: what "Switch to Blue" sets
      tickets: false,                                  // optional: skip the Jira lookup for this context
    },
    red: { label: "Red", color: "ansi5", env: { CLAUDE_CONFIG_DIR: "~/.claude-red" }, cloneRoot: "~/code/red" },
  },
});
```

- **A PR's context**: the one it was listed with, else the rules on its folder and repo URL, else (for a repo's
  PR list) the space's, else `default`. An id the document doesn't know is ignored.
- **A space's context**: `spaces[id]`, else `default`.
- **env** prefixes every program pr-review starts for that context (`env -u X Y=v …`): new Claude tabs,
  `claude --resume`, the analysis, reviewers, triage, fix verification and clones. The Claude config folder
  (`CLAUDE_CONFIG_DIR`, else `~/.claude`) of each context is also where pr-review looks for PRs made in Claude
  sessions ("Mine").
- **show / reveal**: lists and "in progress" show only the contexts the view shows. A picked PR the view hides
  gets a banner with "Switch to <label>" (when `reveal` is set).
- **Clones**: an existing clone is looked for under every context's `cloneRoot`, the `cloneRoot` setting and the
  folder a person chose for that repository with "Choose folder…" (shared `review.cloneRoots`, newest 50 repos). A
  new clone goes into the chosen folder for that repository, else the PR's context's `cloneRoot`, else the setting.
  The configured folders stay as fallbacks.

## 2. What pr-review publishes

| Key | Shape | When |
|---|---|---|
| `review.open` | `[{url, number, repo, title, context, status: "in-progress" \| "sent", startedAt, lastTouched, headSha, progress: {steps, stepsChecked, files, filesViewed, comments, findingsOpen, findingsInPr}, triage: {priority, why, chips}, target}]` | reviews not done, newest first; on every change. `findingsOpen` is what still needs work before the fix can be in the PR; `findingsInPr` is the fixes the PR already carries that wait on a check (an entry from before that field reads 0) |
| `review.registry` | `{at, touched: url, entries: [same, done ones too]}` | every registry change (1.5 s after the last edit); for plug-ins that mirror reviews elsewhere (a to-do list, a day plan) |
| `review.target` | a PR (`{url, repo, number, title, headSha?, context?, …}`) | the PR the review layout shows |
| `review.meta` | `{url, pending, model, busy, error, shown: {model, cost, exact, mergeRisk, effort}}` | the analysis state and the pending comment count, for the bar |
| `review.layout` | `"review"` or `"pr-review"` | the review layout's name (`"pr-review"` when another layout already had the name `review`) |
| `review.worktree` | `{url, head, path}` | the checkout of the PR head |
| `review.cloneRoots` | `{"<owner>/<repo>": "<parent folder>"}`, newest 50 repositories | a folder picked with "Choose folder…" for that repository's clone; it is the first folder the clone check searches and where the clone goes |
| `review.mini` | `{kind: "review" \| "explore", head, title, repo, url, mark: {glyph, word, color, security, words} \| null, open, inPr, run: "running" \| "done" \| "failed" \| null}` or `null` | the minimized entry as data, for a bar that draws it itself (props `headless`); written by the `mini` part when it changes. `open` counts the unresolved findings, `inPr` the fixes in the PR that wait on a check |
| `review.cleanupDay` | `"2026-11-26"`, the local day | when the panel claims the day's clone cleanup, once. `pr-data/cleanup.json` keeps the same day for a restart |
| `pr-review.setup` | `{at, os, found: {program: path \| null}, auth: {gh, claude}}` | after a Setup check |

**The clones this mod made** are recorded in `pr-data/clones.json`: `{"<owner>/<repo>": {"path": "/abs/clone", "at": 1795000000, "used": 1795600000}}`, epoch seconds, newest 200 repositories. `at` is when the clone was made, `used` when a checkout last used it, and only a clone `worktree.py` reports as `created` is added: a clone of the person's that the review found is never recorded, because only a clone this mod made may be removed. `cleanup.py check` lists what may go, with the reason for each one it keeps. `cleanup.py apply` removes them, and `apply --repo <owner/repo>` narrows to one repository. Both take the clone roots as repeated `--root` and Herdr's worktrees folder as `--worktrees`. A clone goes when it was unused for 30 days, its tree is clean, its host reports no open PR or MR, and no review worktree of that repository was used within those days.

**A frame that threw** is kept in `pr-data/render-errors.jsonl`: one JSON line per distinct failure, `{at, url, head, tab, page, step, part, props, error, stack}`, the newest 50, and a repeat of the last line with the same `part` is not written again. `part` is the copy that drew the frame (`panel` for the main copy), and `props` is that copy's `props()`, cut to 200 chars. Herdr's banner names no exception, and `herdr-app status` reports files and mods, never frames, so this is where a broken frame says what it was drawing.

**Draw the minimized entry in your own bar**: keep the `mini` part in the layout with props `{"part": "mini", "headless": true}`
in a block of 0 px (it draws nothing, but takes Go to's `pr.goto` and writes `review.mini`), draw `review.mini`, and
ask for Resume with `setShared("review.resume", { at: Date.now() })`; `setShared("review.minimized", null)` removes the entry.

**Resume a review from any mod**: `setShared("review.target", entry.target); run("layout.switch", { name: shared("review.layout") ?? "review" })`. The layout is installed into `layouts/` the first time a review is opened from the panel.

## 3. Go to (optional)

When the Go to mod is installed (`goto.api`), PR links there become "Review PR #n" and reviews in progress are
findable: pr-review registers the provider `review`, writes `goto.handlers.review` and `goto.items.review`, and
takes a handed-over PR from `pr.goto` (`{url}`). Without Go to these keys are simply unused. When pr-review's last copy
closes (removed, quit), it sets both to `null`, so Go to offers no row that nobody would take.

## 4. Chat bar (optional)

"Ask an agent…" drafts a finding for the PR's agent without sending it. When a chat mod sets
`chatbar.api = {version: 1}`, pr-review hands the draft over instead of opening its own window:

```js
setShared("chatbar.request", { action: "draft", terminal: "t7", text: "…", from: "pr-review", at: Date.now() });
```

The chat mod opens that agent's bubble with `text` in the reply field (not sent). Without `chatbar.api`,
pr-review opens the agent's terminal in a window and pastes the text there (via the clipboard), as before.

## 5. Settings: `pr-review.config.json` (in the Herdr app home)

All keys optional.

```json
{
  "language": "English",
  "cloneRoot": "~/code",
  "globalRules": "PR titles follow Conventional Commits: `type(scope): subject`.",
  "ledger": "~/.local/share/llm-usage",
  "sessionTitles": "~/path/to/titles.json",
  "harness": "opencode",
  "harnesses": {
    "opencode": {
      "label": "opencode · Gateway",
      "command": ["opencode", "run", "--model", "{model}"],
      "agent": ["aircode", "harness", "opencode"],
      "env": { "OPENAI_BASE_URL": "https://gateway.example/v1", "OPENAI_API_KEY": "${MY_GATEWAY_KEY}" },
      "timeout": 1800
    },
    "claude": { "label": "Claude Code", "env": { "ANTHROPIC_BASE_URL": "https://gateway.example" } }
  },
  "providers": {
    "gateway": {
      "label": "LLM Gateway",
      "kind": "openai",
      "baseUrl": "https://gateway.example/v1",
      "apiKeyEnv": "MY_GATEWAY_KEY",
      "headers": {},
      "timeout": 8,
      "modelId": "my-runner/{family}/{id}",
      "families": { "google": "google-ai-studio" },
      "reasoning": { "levels": ["low", "medium", "high"], "default": "high", "text": "medium", "format": "{id}#{level}" },
      "deny": ["*embedding*", "*-tts*"],
      "priceOverrides": { "catalog-id": [2, 10] }
    },
    "openrouter": { "label": "OpenRouter", "kind": "openrouter", "baseUrl": "https://openrouter.ai/api/v1" }
  }
}
```

- `language`: what the AI writes in (analysis, reviewer verdicts, fix checks) and asks your agent to answer in.
  Prompts are English either way. Default English.
- `cloneRoot`: where clones go when no context says otherwise. Default `~/code`; for example `"~/Work/Claude"`.
  A folder picked with "Choose folder…" beside "Clone to …" wins for that repository alone and is remembered in
  shared `review.cloneRoots` (`{ "<owner>/<repo>": "<parent folder>" }`, newest 50). The configured roots stay as
  fallbacks. The checkouts made from a clone (the review's, a fix agent's) are not kept there but in Herdr's folder for
  worktrees (`worktrees.directory` in Herdr's `settings.json`, default `~/.herdr/worktrees`). A fix in the review's own
  checkout is put on the local branch `pr-review/<number>` before its agent starts, and it commits and pushes to the
  PR's branch when it is done; a sub-agent fix never pushes, and `Apply to PR` brings it in. A PR head that moves while
  an agent still works in that checkout leaves the checkout where it is, with one note.
- `globalRules`: conventions every PR is checked against, next to the repo's own CLAUDE.md, AGENTS.md,
  CONTRIBUTING.md, `.github/*instructions*.md` and ADRs.
- `ledger`: a folder for a usage ledger. Each LLM call appends one line to `usage-YYYY-MM.jsonl` there:
  `{at, feature, account (the context id), model, cost, tokens, ms, ok, tool}`. The newest 24 months are kept.
  Unset: no ledger.
- `sessionTitles`: a JSON file `{<Claude session id>: {title}}` with better titles for the "Mine" list.
- `harness`: the name of the active profile in `harnesses`. Absent: the built-in `claude` profile. A string that
  names no profile fails the run, and the sentence lists the profiles it knows. The object form from 0.15 and before
  is one legacy profile named `"harness"`, and it is active:
  `{"harness": {"command": ["opencode", "run"], "timeout": 1800}}`. It keeps its own `label`, `agent` (the argv that
  opens it interactively, as under `harnesses`), `models` (an argv that prints one id per line), `modelList` and
  `prefix`; an object with none of `command`, `models` or `modelList` is ignored, so Claude Code runs.
- `harnesses`: one entry per profile, by name. `label` is what Setup and sentences show; `command` is the argv with
  `{model}` filled in and `{prompt}` optional (the prompt is appended when the command has no `{prompt}`); `timeout` is
  the seconds a run may take, in place of the caller's own limit (15 minutes for the analysis and 25 for a reviewer). A
  profile has no cost cap, so a slow CLI can be given more time. `env` values are strings, `null` unsets a variable,
  and `"${VAR}"` reads `VAR` from the environment: when it is not set the run fails with a sentence naming it. The
  context's env wins where both set the same variable. `agent` is the argv that opens the same harness interactively,
  such as `["aircode", "harness", "opencode"]`: a new agent tab for PR text (a fix, Ask, Send review) starts it in
  place of Claude Code, and the text is sent once its agent reports ready; a Claude Code tab takes the text as its
  command's last argument. The text of such a tab is recorded in `pr-data/pending-tabs.json` before the wait starts, so
  a note that another action supersedes, or a tab whose agent never reports ready, leaves it pending instead of losing
  it: any copy of the mod sends it once the agent is ready, and two copies that pass the document at the same moment
  send it once. A pending delivery is dropped after fifteen minutes or three failed sends, with one sentence. Two
  commands, two jobs: `command` is the headless call that
  runs the analysis, the reviewers, triage and fix verification and prints the answer, and `agent` is the program you
  would type to work in that harness yourself. The tab gets the context's `env`, as every program pr-review starts for
  that context does; `agent` takes no placeholders, and Setup checks `command`'s program, not `agent`'s. `agent` is
  optional: without it, a new tab is Claude Code. The legacy `harness` object takes `agent` too. A profile named
  `claude` is the built-in Claude Code profile, so its `agent` is ignored. A profile's `models` feeds the picker only
  when no `providers` are declared: a `shortlist` (`[{id, price?}]`, no request), or a `command`, an
  argv that prints one id per line, with `prefix`. A `provider` reference (with `prefix` and `deny`, globs) still fills
  the harness list from a declared catalog, but the picker lists the provider's catalog once any provider is declared.
  The built-in Claude Code profile's `env` points Claude Code at another endpoint, and its `models` only feeds the
  picker. Any other declared profile needs a `command`: without one the run fails and the sentence names the profile.
- `providers`: where the AI's model catalogs come from, by name. `label` is what sentences and the picker show; `kind`
  is `openai`, `anthropic` or `openrouter`; `baseUrl` is read with `/models` appended. `apiKeyEnv` names the variable
  that holds the key, sent as `Authorization: Bearer` for `openai` and `x-api-key` for `anthropic`; the key is never
  written to disk, and an empty variable gives a sentence and no request. `openrouter` needs no key. `headers` adds
  headers to every request; `timeout` is seconds, 8 by default.
- What the picker offers: the whole catalog, in catalog order, after two filters. A row whose
  `architecture.output_modalities` is there and holds no `text` is dropped (image, speech, embedding and decision
  models); a row without that field is kept. `prefix` keeps the catalog ids that start with it, then `deny` drops the
  ids that match its globs. `shortlist` pins ids in its own order (`[{id, price?}]`; an entry may also be the id
  alone), and its price wins on that entry; it does not hide the rest of the catalog, and an id the catalog does not
  hold is dropped, not listed.
- The model menu shows the pinned models first, then, when the catalog lists more than those, one row `All N models…`
  with N the size of the list. That row opens the whole catalog as a searchable list: the search matches the label and
  the id, a click picks a model, and Esc closes. The panel reads the pins from `models.py`'s `pinned`, the shortlisted
  catalog ids the catalog holds, in config order; an older stored listing without it means no pins, and the `All` row
  still appears whenever the catalog has more rows than the menu shows.
- `modelId` is the id the runner receives, built from the catalog id with `{id}`, `{vendor}` (its raw family) and
  `{family}` (the family with `families` applied, such as `{"google": "google-ai-studio"}`); without a `modelId`, the
  catalog id goes through unchanged.
- `reasoning` is optional: how a reasoning level travels to the runner, inside the model id. `format` is the template,
  with `{id}` the id the runner would receive and `{level}` the level (`"{id}#{level}"` gives `…/claude-opus-5-5#high`);
  without a `format` no level is encoded and the bar shows no effort control. `levels` is used for a catalog row that
  does not publish its own (`reasoning.supported_efforts`), and then only when the row's `supported_parameters` names
  `reasoning`, `reasoning_effort` or `effort`. A level the model does not list falls back to the nearest lower one, else
  the lowest it lists; a model that lists none runs without a level. `default` is the level the analysis and the
  reviewers run at, and `text` the level for the text-only passes (triage, a review turned into findings); without
  `text`, one step below `default`. A runner that answers `Variant unavailable for <model>: <level>` is called once
  more without the level, and the analysis says so where its cost stands.
- A price comes from the catalog for every `kind`: `pricing.prompt` and `pricing.completion` are per token and shown
  per million. `priceOverrides` maps a catalog id to `[input, output]` USD per million tokens and wins over the
  catalog's price.
- The catalog is cached row by row as the provider returned it for six hours in `pr-data/providers.json`; a failed
  request is retried after a minute, and the rows from before keep serving meanwhile. The entries are built from
  those rows each time the catalog is listed, so a change to `modelId`, `families`, `priceOverrides`, `prefix`, `deny`
  or `shortlist` needs no new request. Every failure is one sentence for the person, never a traceback, and it reaches
  the picker's tooltip; an empty catalog shows "No models".
- The provider is chosen per review, not in the config: the review bar shows the control when the config declares more
  than one, and keeps the pick in shared `review.provider`; with no pick, the first declared provider is used. The
  runner is separate: `harness` names the profile whose `command` runs the call, and Setup checks its program.

Feature names in the ledger: `Review analysis`, `Review analysis (since last review)`, `Code review`,
`Security review`, `Codex review`, `PR triage`, `PR fix verification`.

## 6. Programs

Setup (PRs ▾ → Setup) checks each one and offers the install command; nothing is installed without you pressing
Enter in the terminal it opens.

- Required: `git` (2.46 or later for the push lock where a remote has a push URL of its own) and `python3`, plus one
  member of each group: `gh` or `glab` (logged in), and `claude` (logged in) or a harness profile's program. Setup
  lists one row per harness profile, found by the first word of its `command` (not `agent`), and those rows share the `llm` group
  with `claude`: the group blocks only when none of them is usable, and the pane then names its members ("gh or
  glab", "claude or opencode"). A missing member of a satisfied group is listed as not installed, never as required.
- Optional: `codex` (the Codex reviewer is offered only when it is on PATH; it needs a Codex with permission
  profiles), `bwrap` on Linux (the sandbox for probes; macOS has `sandbox-exec` built in), `acli` (the Jira ticket
  a PR names).
- The reviewers run a plain prompt; the `/code-review` and `/security-review` slash commands are not used, so the
  same path works on Claude Code and on a harness profile.
- Language servers, for go-to-definition and hover in the diff (each one only turns that language on):
  `typescript-language-server` + `tsc` (TypeScript, JavaScript), `pyright-langserver` (Python), `gopls` (Go),
  `rust-analyzer` (Rust), `jdtls` (Java), `terraform-ls` (Terraform), `clangd` (C, C++). They are found on PATH
  plus `/opt/homebrew/bin`, `/usr/local/bin`, `~/.cargo/bin` and `~/go/bin`; their indexes live under
  `pr-data/` (bounded, oldest removed).
