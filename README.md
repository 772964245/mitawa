# Mitawa

[Quick Start](#quick-start) · [macOS background service](#run-in-the-background-on-macos) · [中文快速开始](README.zh-CN.md#快速开始) · [Download ZIP](https://github.com/772964245/mitawa/archive/refs/heads/main.zip)

A local acceptance board for software changes. Discuss requirements in Codex,
then inspect the workflow, test evidence, related pull requests and revision
history in your browser. The current interface is in Chinese.

## Quick Start

### 1. Download

[Download the ZIP](https://github.com/772964245/mitawa/archive/refs/heads/main.zip)
and extract it. Open a terminal in the folder containing `demo.py`.
If you prefer Git, use these commands instead.

```sh
git clone https://github.com/772964245/mitawa.git
cd mitawa
```

Use Python 3.9 or later. No pip packages, account or API keys are needed
for the demo. On Windows, replace `python3` with `py -3`.

### 2. Open your first board

```sh
python3 -B demo.py
```

Open the printed `index.html` path in your browser. The demo uses a temporary
directory and synthetic data. One check **fails on purpose**. An article
appears in the reading list but disappears after a restart. Drag the background to pan, scroll to zoom, drag a card to move it, or press F to fit. Use Cmd/Ctrl K to jump to a step. Open **展开逻辑** on **离线阅读**, then **深入流程** on **读取本地缓存**. Select a step to compare its evidence with the full case and **历史**. Esc returns one level. In the local viewer, positions and the viewport persist in SQLite across restarts. An offline HTML export includes the saved arrangement but cannot write it back.

### 3. Install the optional Codex Skill

```sh
python3 -B install.py
```

The installer copies the runtime files and instructions to
`~/.agents/skills/mitawa`. It refuses to overwrite an existing installation.
Move the installed folder outside the skills directory to uninstall or before
installing an update.

### 4. Use it in Codex

Type `$mitawa` to invoke the Skill explicitly. If it does not appear, restart
Codex. See the [Codex Skill guide](https://developers.openai.com/codex/skills/).
Start with this prompt.

> $mitawa Run the bundled reading-list demo and explain why it failed.
> Give me the board path. Leave my project untouched.

For a real project, open the repository in Codex and ask for a read-only review.

> $mitawa Inspect how this app saves articles. Propose a check for reading
> offline after restart. Identify which components must run for real.
> Keep board data outside the repository. Do not edit the app.

### 5. Watch for changes

Real checks require a trusted project adapter, and Git is needed to track changes.
After [configuring the private SQLite directory](#use-your-own-trusted-adapter),
replace the path below and start the viewer from the Mitawa source folder.

```sh
python3 -B board.py "/path/to/private-board" serve
```

Open the loopback address printed in the terminal. Stop with Ctrl+C.
The viewer highlights files that may require another check. It never starts
project tests on its own.

Run `python3 -B -m unittest -v` in the downloaded source folder to check
the board and installer. Tests use disposable directories.

## Run in the background on macOS

Use this option to keep one board available after closing Codex or Terminal.
In the downloaded folder, run the following command as the signed-in user
without `sudo`. Use a permanent Python 3.9+ installation outside Downloads
and Documents. If you already installed the updated Skill, you can also run
these commands from `~/.agents/skills/mitawa`.

```sh
python3 -B service.py enable
```

Open [the local board](http://127.0.0.1:43127/). Look for
`running | login: on` in the terminal. The agent starts when you sign in,
even after a restart. It does not open a browser window at login.

| Command | Effect |
| --- | --- |
| `python3 -B service.py start` | Start now. Leave the login setting unchanged. |
| `python3 -B service.py status` | Check the current process, local response and login setting. |
| `python3 -B service.py stop` | Stop now. Keep the login setting and all evidence. |
| `python3 -B service.py enable` | Start now and automatically at future logins. |
| `python3 -B service.py disable` | Remove login startup. Leave the current session running. |

**First project.** The empty board is ready for setup. Click **复制启动提示**
to copy a Codex prompt and add your requirement. Or use the
[configuration example](#use-your-own-trusted-adapter) with
`~/Library/Application Support/Mitawa/state`. Keep the database and
any reports private. The viewer checks every 20 seconds. It never runs tests
or queries GitHub. Ordinary Codex conversations stay independent.

**Existing boards.** This service uses one fixed state folder and port.
For other folders or ports use [foreground mode](#5-watch-for-changes).
Avoid two viewers writing to the same folder. The service copies its viewer
files to `~/Library/Application Support/Mitawa/runtime/`. Keep the Python
interpreter available. A login item is stored at
`~/Library/LaunchAgents/local.mitawa.board.plist`. macOS restarts an
unexpectedly exited viewer. Only use it on a trusted single-user Mac.

**Troubleshooting.** If the port is busy, stop the other viewer first.
If the board is unavailable, check
`~/Library/Application Support/Mitawa/state/service.log`, the Python path,
and whether macOS allows the login item to run in the background. For an
update, run `stop`, then `enable` from the new folder (or `start` for
session-only use). Before uninstalling, run `disable` and `stop`. Back up
the state folder before removing any files.

## Use your own trusted adapter

Keep a private project directory outside this source tree. Use
`board.configure(Path(project), config)` or pipe the following object to
`python3 -B board.py PROJECT configure` on standard input. Each call stores
one immutable revision when the configuration changes. Use an absolute checkout path or ~/path. Each scenario
records the SHAs of all watched repositories. The node index starts at zero.

```json
{
  "title": "Reading list",
  "note": "Local test account only",
  "repos": {
    "app": {"path": "~/projects/reader", "ref": "HEAD", "github": "example/reader"}
  },
  "flow": [{"name": "Save"}, {"name": "Read"}],
  "cases": {
    "offline": {
      "name": "Cold start", "node": 1,
      "expect": "A saved article is available after restart",
      "watch": {"app": ["src/cache/*", "requirements.txt"]},
      "anchors": {"app": [["src/cache/read.py", "def read_saved("]]}
    }
  }
}
```

The Python adapter API is `board.run_case(Path(project), key, versions, adapter)`.
The trusted callable receives a case key and run ID and returns (exit_code,
report). Pin versions to the actual fixture source before testing. The adapter
owns environment startup, cleanup, mocks, browser tests and independent assertions.
The board checks status consistency, captures adapter exceptions as blocked,
saves each run and regenerates the UI. A failing command cannot produce a pass.
Test the adapter independently. Anyone with write access to this local folder can edit the evidence. Never run commands supplied by report data.

An external runner can pipe a JSON report to
`python3 -B board.py PROJECT record` on standard input. Required fields include
case, versions (repository keys to full tested Git SHAs), headline, status
(pass/fail/blocked), checks (arrays of status/label/description, including
warn for non-blocking observations). Optional fields include input, seconds,
at, details, cols, rows, photos (label and base64 image data URL in src).
See `examples/reading_list.py`. Report import trusts the external producer. Do not import data
from untrusted sources. Versions for dirty source trees need a separate
snapshot. A commit SHA alone cannot certify uncommitted changes.

## Canvas data

The original indexed flow still works. For a branching canvas, use the example in `examples/reading_list.py` as a reference. All assets are embedded in the generated snapshot.

- Give each flow entry a unique string `id`, a `name`, optional `desc`, grid coordinates `x` and `y`, and an optional `image` data URL. Use `next: [["target-id", "label"]]` for transitions within this level. Use an empty array at a terminal. Omitting `next` keeps sequential navigation.
- Put steps in the page's `logic` array. Use unique IDs within the page, the same edge format, optional `kind: "decision"`, and nested `children` arrays. Keep each edge within its sibling list.
- A case references one zero-based `node` and may include `steps` (IDs), `layer` (evidence scope) and planned `input`. One page can have many cases. Reports may add `observations` keyed by step ID, with each value a pair such as `["pass", "Found one row"]`. A failing case does not identify a failing step on its own.
- Record decisions in project-level `events` with `node`, ISO `at`, `title`, `before` and `after`. These entries are explicit. Run history is recorded separately.
- A page pass covers only its linked cases. Warning checks, missing runs and stale results prevent an all-pass state. In the summary, `current_status` describes current evidence and `status` preserves the last reported verdict. Logic changes on the page require revalidation. Moving a node does not.

### Project overview

Open **项目速览** from the project sidebar or append `#insight`, `#insight/map` or `#insight/play` to the current project URL. An export reflects its saved snapshot. The local viewer offers a refresh if a newer snapshot arrives while the overview is open.

- **30 秒简报** prioritizes up to three topics from reacceptance, pending approvals, blocked checks, the latest change and evidence gaps. Open a count to inspect its cases. The timed reading exercise never records acceptance.
- **规则地图** connects topics, rules and cases to step observations, expectations, test names, prior runs and PRs. Shared test lists indicate where to sample the evidence. The Codex handoff uses the existing ID and status summary.
- **情景推演** starts from a real case in verification and simulates sequential events. Undo or reset without executing tests, changing approvals or saving results. Concurrent writes are outside this model.

The map uses modules and flows by default. To curate the map, add optional top-level `insightGroups` to the trusted project definition and save with `board.configure`. Use the project's own case IDs.

```python
cfg["insightGroups"] = [dict(question="Can I read offline?", rules=[
    dict(name="Reopen downloaded content after disconnecting", cases=["offline-read"])
])]
```

The first matching rule wins. Unassigned cases still appear under their module and flow. Archived cases stay out of the map. Organizing the map does not change acceptance criteria or test selection.

### Acceptance and test selection

`summary.reaccept` lists ready cases with a failed test or changed acceptance criteria. The 待验证 lane also shows first runs, blocked cases and explicit manual retests. `summary.missing_evidence` lists untested, incomplete and unmatched evidence. File matches select checks. A complete earlier pass stays in 已验收 as `retained`, with its original timestamp and version. 开发回归 shows the developer queue. Missing, skipped or blocked checks cannot clear a prior failure. Only a change to the acceptance criteria or rules produces `stale`.

A human decision (`details.automated=False`) remains visible as `manual` across file changes. Unresolved failures take priority. For objective cases the automatic evidence may still be waiting. Submit a result per case with `board.run_case` or `record`. A successful workflow alone cannot establish case coverage.

For a watched local checkout, `board.run_case` checks the tested HEAD and fingerprints staged and unstaged changes before and after the adapter. Changes during a run block the result. A local pass covers only the same snapshot. Local edits cannot provide a clean delivery or replay receipt.

Use `summary.regression` to find checks and `summary.regression_unmapped` to find missing bindings. Review the tests against every required step before saving the mapping in the private project. Use the config returned by `storage.project`.

```python
cfg.setdefault("impact", {}).setdefault("tests", {})["read"] = {
    "scope": board.test_scope(cfg, "read"),
    "tests": ["tests.test_reader.ReaderTests.test_saved_position"],
}
board.configure(root, cfg)
```

Call `board.run_regression(root, workspace_id, runner)` with a trusted zero-argument function returning a mapping of exact test IDs to `("pass", observation)` or `("fail", observation)`. Only selected cases run by default. A single failure reopens its case. A pass requires every associated check. Recheck the mapping after changing a platform, requirement, rule or specification. Never execute strings from the project. Local evidence keeps the full snapshot and fingerprints watched inputs separately so unrelated edits on the same commit do not revoke coverage.

For Mitawa self-tests only, run `python3 -B ci.py --browser "$CHROME" --regression "$PROJECT" --workspace "$WORKSPACE_ID"` to run the full suite and record all matching cases, including completed browser sections such as `Chrome:h5` when run. Ordinary CI and the viewer never write acceptance results.

### Project switcher and pre-development review

Use the local viewer for decisions. Ask Codex to prepare a draft with `$mitawa` before implementing a feature. For example, ask it to propose private article notes, show the user journey and failure cases, then wait. Keep small copy edits in chat.

Register only trusted, already configured directories. Each has an independent SQLite identity. Run the second command only if the home viewer is not already running.

```sh
python3 -B board.py "/home-board" register --directory "/other-board"
python3 -B board.py "/home-board" serve
```

Use the top-left switcher, expand a module and search for a step. Search results show full paths. Web is the initial preview. Switching to H5 preserves the selected workflow. Images keep their proportions. An absent preview stays absent. Each project remembers its own selection and layouts. A copied database retains the original ID, so it cannot impersonate a second project.

Open a requirement and choose **版本与方案**. Preview editions without changing the decision. **确认按此版开发** selects the scope for implementation. Return to Codex and ask it to continue. No model is polling in the background. Further edits stay in the same edition unless the user chooses **另存为新版本**. Changes to agreed behaviour need a fresh decision for affected cases. **移入回收站** pauses the whole requirement and retains its records. Restore requires review. The sidebar separates planning and implementation from verification and current passes. A static HTML export cannot submit decisions.

Editing, adding or removing a page’s shared `document` requires a new decision for that page. Previous results stay in history. After approval, mark affected cases ready and verify them against the new text. A change to a single step only affects cases referencing that step. Keep step-specific rules on the step.

#### Adapter contract

Set `review=True` on a new page. Optional page fields include `module`, `policy` (shared rules), `decisions`, `document` and `source`. Put step rules in logic descriptions and reference those steps in cases. Use `previews` keyed by `web` and `h5` with `src` (image data URL) and `label`. Use a separate stable case ID per required platform and set `platform` on the case. Keep the existing IDs in `storage.project(db)`. Existing pages retain their original evidence workflow.

```python
state = board.brief(board.collect(root))["reviews"][page_id]
ticket = state["ticket"]
if (state["trashed"] or state["selected"] != ticket["editionId"]
        or case_id in state["pending"] or state["removed"]):
    raise ValueError("Check the selected scope first")
workflow.change(root, dict(ticket, action="building", keys=[case_id]))
```

Read a fresh summary after each decision or progress update. Use `ready` after implementation. Capture the ticket **before** testing and include it as `report["ticket"]` when calling `board.record`. The `progress` CLI accepts the same flat ticket plus action and keys on stdin. For same-edition edits pass `tickets={page_id: ticket}` to configure or include `_tickets` in the CLI payload. Stale or mismatched tickets are rejected. The browser changes decisions only. It cannot stop an external process already running. A trusted adapter must check current authority before work and at write-back.

### Incremental verification

Open **开发回归** in the sidebar. The current view is computed locally. **历史回放** or **冻结清单** opens the latest saved selection. Expand a case for the reason, last recorded result and target commit. This is advisory. It never approves work, runs tests, disables CI or promotes historical evidence to a new pass.

Run from the installed skill directory, replacing the project path with your private workspace.

```sh
PROJECT="$HOME/Library/Application Support/Mitawa/state"
python3 -B board.py "$PROJECT" plan
python3 -B board.py "$PROJECT" plan --freeze --label "Before verification"
```

- Keep the regular build, unit tests and critical smoke checks. Use plan.selected for the daily queue. Inspect unknown files and sample a suggested reuse case. Escalate to the entire affected flow or the full suite if boundaries are unclear. A file match alone is a candidate. Missing history and incomplete comparisons need new evidence. Unclassified files are reported separately for triage. Blocked cases and unapproved work stay visible.
- A trusted project may declare optional top-level `impact` fields in its existing config. `direct` maps case IDs to repository path globs for mandatory checks. `edges` maps case IDs to lists of related case IDs. `risk` maps repositories to shared or high-risk paths. `routine` lists cases already covered by regular checks. `boundaries` maps cases to reviewed repository path globs describing their isolated implementation. Only use complete boundaries. Register the corresponding repositories in each case's `watch`. Adding new direct dependencies or changing test scope requires review. This version does not infer a complete call graph.
- Codex may submit a JSON object on stdin with `plan --advice --freeze`, for example `{"snapshot":"<plan snapshot>","items":{"case-id":{"action":"related","reason":"Shared caller also renders this panel"}}}`. Allowed actions are must, related, expand, routine and reuse. Recompute after changes. No service contacts a model in the background. Advice cannot waive a mandatory check. Reuse of a candidate requires a registered unchanged boundary or verified prior code anchors in unchanged files. These are clues, not proof of independence.
- For a historical replay use `plan --baseline /private/copy --target app=FULL_SHA --freeze` with a trusted copy of the same workspace made before the change, one pinned Git commit per repo, and the original evidence history still present in the destination. Use a disposable copy of a backup directory containing mitawa.sqlite3. Pinned targets exclude checkout changes and remote queries. For a live plan, local refs and configured working trees are used. Remote checks require explicit `--online`.
- After freezing, run verification separately. Pipe `{"id":"<frozen id>","reference":["case-id"]}` to `python3 -B board.py "$PROJECT" compare`. Review additional selections, omissions against the reference, missed failures and unresolved evidence separately. Only matching target versions and criteria are compared. Dirty snapshots do not receive a commit-only comparison. An empty failure set cannot establish a zero miss rate. Save results before starting another plan. Use periodic independent full comparisons to calibrate.

**Daily selection** includes explicit direct dependencies, exclusive case hits, one hop of declared edges and required evidence checks. Page watches provide context. Selection schedules tests independently of the acceptance lanes. Inspect `summary.retest` for selected, deferred, manual and ignored entries. Pinned historical replay preserves the conservative selection algorithm.

**Manual scope** In the live 开发回归 panel choose a workflow or the entire project (整个项目), then generate the queue (生成复测清单). Only ready cases are eligible. The latest request replaces the previous manual scope and adds to daily checks. The queue lives in the project's SQLite database. Ask Codex to read the plan and run checks. The button executes no scripts. Older results do not count. A changed target pauses the request. Canceling keeps daily checks and existing evidence.

**Per-project ignores** Add rules to the trusted project definition and save a revision via `board.configure`. Replace the repository and case IDs with your own. No implicit exclusions or automatic loading of files from a checkout.

```json
{"impact":{"ignore":{"app":["/README.md","/docs/","/.editorconfig","!docs/contracts/**"]},"direct":{"checkout":{"app":["src/pay.py"]}}}}
```

Patterns use a Git-like subset with blank lines, # comments, / for root, trailing / for directories, *, ?, ** segments and ! exceptions. Last match wins. Only ordinary matches and unmapped alerts are filtered. Explicit direct and risk paths, failures, changed criteria and Git working tree evidence remain visible.

### Delivery recap

Open **交付回顾** in the sidebar. Compare two registered milestones, or choose **当前工作区** for local drift, unknown files, drafts and blocked checks. Expand a row to compare expectations with results and preview a small handoff. Copy is manual. Closing the dialog preserves your canvas. Without two comparable milestones only current evidence is available.

Trusted adapters can add project-level `deliveries` in chronological order through the existing SQLite revision API. Use your registered repo ID, full merge SHAs, verified PR and Actions run numbers and a stable case ID. Preserve older entries. For example, with two releases and a real CI receipt:

```python
cfg = storage.project(db)
cfg["deliveries"] = [
    dict(repo="app", sha=first_merge_sha, pr=10),
    dict(repo="app", sha=next_merge_sha, pr=11,
         changes=[dict(case="restore", kind="fix", intent="Restore the last page")],
         ci=dict(sha=next_merge_sha, run=run_id, result="success")),
]
board.configure(root, cfg)
```

The local Git subject must identify the PR (GitHub merge or squash format). The board compares only milestones on the same ancestry. Changes use `feature`, `fix` or `change`. CI and optional `installed=dict(sha=..., at=...)` are recorded receipts bound to the exact commit. Leave missing evidence out. Pull links supplied as `details.pr` are hints until matched against the configured repository and Git history. A tested PR is distinct from the original code line. A second parent with an identical tree can supply a head test with its own SHA, never a deployment or main CI result.

Set `details.automated=False` on a human decision. Only explicitly subjective cases listed in project `judgmentCases` can close solely by judgment. The recap keeps objective evidence gaps visible and preserves conflicting failures. The underlying reports are unchanged. No schema migration, GitHub write or model connection is needed.

### User layouts

The viewer stores positions and viewport center/zoom separately for the product overview, system overview and each nested logic graph. Dragging a node saves the surrounding arrangement. A new node yields to existing positions. Keep IDs stable across edits, renames and reordering. Never reuse IDs for unrelated elements. Recompute case indices after reordering. When IDs are omitted the configurator can reuse unique page names, but cannot infer a rename. Reset affects only the current level. A stale browser cannot overwrite another tab's saved arrangement. Layout saves do not change project revisions or evidence.

### Evidence triage

Add named groups to the trusted project via board.configure. Projects without
impact.triage keep the legacy queue. Run `plan --triage --freeze` to opt in on
a single plan, including a pinned --target replay. Existing frozen lists remain
available. No database migration or background model is needed.

```json
{"impact":{"triage":{
  "reading":{"cases":["open","resume"],"reason":"Reader and local cache",
    "paths":{"app":[["reader.js","function load(","function close("],"cache.js"]}},
  "release":{"cases":["main-ci"],"reason":"Verify the merge SHA","when":"merge"}
}}}
```

The agent maps case IDs to complete behavior boundaries including callers and
shared helpers. Each case belongs to at most one group. Include all watched
repositories. A literal file compares complete Git blobs. A [path, start, end]
entry compares exact bytes from a unique marker up to but excluding a second
unique marker. Missing, ambiguous or changed ranges require investigation.
The comparison cannot prove that a dependency map is complete. Dirty trees,
unmapped paths and missing groups block reuse of shared hits. Explicit risks,
failures, changed criteria and manual requests take precedence.

Open 开发回归 for explanations. plan.selected is the daily work queue.
triage shows shared cases routed to retest, reuse, merge or process. The latter
two require explicit when settings and independent follow-up. Neither is a
pass. Older proof stays tied to its commit. Inspect sample, ordered by higher
integer priority then oldest evidence. A failed sample widens its group.
Freeze before comparison. Changed inputs invalidate old advice. Never count
missing reference failures as proof of zero missed defects.

## Reconciliation

Run `python3 -B board.py PROJECT scan` even when no agent was used, or
`python3 -B board.py PROJECT serve` to poll Git every 20 seconds on loopback.
Stop with Ctrl+C. Offline HTML is a snapshot. The live view polls a digest.
Use `python3 -B board.py PROJECT summary` for compact agent output and
`python3 -B board.py PROJECT export` for a portable HTML snapshot.

## Storage and upgrades

Each private directory contains one SQLite database, `mitawa.sqlite3`.
The viewer renders in memory. JSON is a transport format only. Legacy file
workspaces are ignored, never rewritten. Reconfigure from source in a fresh
directory. Python includes SQLite. No additional database server is needed.

Use `python3 -B board.py PROJECT backup` to create a timestamped backup.
Before upgrading an older SQLite database, Mitawa makes an integrity-checked
backup and runs pending migrations in a transaction. Newer or incompatible
schemas are rejected. Stop the service before recovery. Copy the backup
to a fresh directory as `mitawa.sqlite3` and check its summary with a compatible
version before restarting. Keep backups private.

Contributors must append migrations in `backend/storage.py`. Keep existing statements
and checksums unchanged. Extend the pinned list and tests in `tests/test_storage.py`
for each new migration. Database schema versions, project revisions and tested
Git SHAs have separate meanings.

Watch patterns use Python fnmatchcase (asterisks include subdirectories).
An optional flow node watch maps additional files to untested pages. Commits,
tracked edits and untracked non-ignored files are compared to the last run.
Default ref is HEAD. For a different ref, set include_branch to true to include
a divergent checkout and its edits. Otherwise only matching checkouts are
inspected for edits. This is a conservative path heuristic. It cannot infer
business meaning for new files or observe every unconfigured checkout.

Unique text anchors map to first-parent blame. Conventional merge and squash
subjects yield local PR hints, not proof of responsibility or deployment.
Optional --online uses authenticated gh read requests to github.com for PRs
at record time and branch comparison at scan time (default branch name main,
customizable via branch). Online serve polls every 120 seconds. Truncated or
divergent comparisons require review. Local refs are never fetched or changed.

## Boundaries

Trust the supplied paths and adapter. The loopback server is meant for a
single-user machine. It serves the dashboard, version and an in-memory board response. Same-origin POST routes save layout, navigation and review decisions. The browser cannot supply a repository path, run code or submit test reports.
Reports, browser captures, commit metadata and filenames can contain private
information. Do not publish them. No cloud sync, production credentials,
automatic releases or user data are required.

## Source layout

- `backend/` contains project revisions, evidence, workflow, SQLite and board snapshots. `impact/` handles Git comparisons and test selection. `web/` renders HTML and serves the local viewer.
- `frontend/` groups scripts and styles by canvas, workspace and delivery recap. `template.html` sets their order in the standalone page. List new runtime files in `backend/distribution.py` for both installation and background use.
- `examples/` contains the reading-list demo. `tests/` holds the Python tests and browser checks.

Run commands from the repository root. Adapters can use `import board` and `from backend import storage, workflow`.

## Contributor checks

Run `python3 -B ci.py` from the source folder with Python 3.9+, Git and
Node.js 20+. This compiles Python in memory, runs the test suite, generates
the setup and demo pages, and checks their JavaScript syntax. Node is only
needed for contributor checks. The tests simulate launchd without changing
your login settings. Use `python3 -B ci.py --browser google-chrome` for the same headless interaction tests run on the public Ubuntu runner.

For a trusted clone with no custom Git hooks, install the optional local
gate with `install -m 755 hooks/pre-push .git/hooks/pre-push`. Check first
that no pre-push hook exists. If you use an existing hook, integrate the
script with your hook manager instead. Each pushed tip is checked in a
temporary folder, including whitespace checks. Run only on trusted code.
Local hooks can be bypassed and do not follow a clone.

Pull requests targeting main and pushes to main also run the checks on
GitHub's standard Ubuntu 24.04 runner while the repository is public.
The workflow uses a read-only token and does not upload board data or caches.
