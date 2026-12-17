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
appears in the reading list but disappears after a restart. Click **全局画布**
for the workflow, **逻辑与证据** for expectations and **历史** for past runs.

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
Once your private directory contains [project.json](#use-your-own-trusted-adapter),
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
to copy a Codex prompt and add your requirement. Or create
`~/Library/Application Support/Mitawa/state/project.json` using the
[configuration example](#use-your-own-trusted-adapter). Keep the file and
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

Keep a private project folder outside this source tree. Put the configuration
below in project.json. Use an absolute checkout path or ~/path. Each scenario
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
Test the adapter independently. Anyone with write access to this local folder can edit the evidence. No arbitrary commands are loaded from project.json.

An external runner may instead supply a JSON report using
`python3 -B board.py PROJECT record --report FILE`. Required fields include
case, versions (repository keys to full tested Git SHAs), headline, status
(pass/fail/blocked), checks (arrays of status/label/description, including
warn for non-blocking observations). Optional fields include input, seconds,
at, details, cols, rows, photos (label and base64 image data URL in src).
See demo.py. Report import trusts the external producer. Do not import data
from untrusted sources. Versions for dirty source trees need a separate
snapshot. A commit SHA alone cannot certify uncommitted changes.

## Reconciliation

Run `python3 -B board.py PROJECT scan` even when no agent was used, or
`python3 -B board.py PROJECT serve` to poll Git every 20 seconds on loopback.
Stop with Ctrl+C. Offline HTML is a snapshot. The live view polls a digest.
summary.json is compact enough for an agent. board.json and runs/ contain full
evidence. changes/ keeps observed Git deltas. Archives grow with evidence.
Back up the private directory separately. Use one writer per project.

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
single-user machine. It serves only a dashboard, version and board.json.
Reports, browser captures, commit metadata and filenames can contain private
information. Do not publish them. No cloud sync, production credentials,
automatic releases or user data are required.

## Contributor checks

Run `python3 -B ci.py` from the source folder with Python 3.9+, Git and
Node.js 20+. This compiles Python in memory, runs the test suite, generates
the setup and demo pages, and checks their JavaScript syntax. Node is only
needed for contributor checks. The tests simulate launchd without changing
your login settings.

For a trusted clone with no custom Git hooks, install the optional local
gate with `install -m 755 hooks/pre-push .git/hooks/pre-push`. Check first
that no pre-push hook exists. If you use an existing hook, integrate the
script with your hook manager instead. Each pushed tip is checked in a
temporary folder, including whitespace checks. Run only on trusted code.
Local hooks can be bypassed and do not follow a clone.

Pull requests targeting main and pushes to main also run the checks on
GitHub's standard Ubuntu and macOS runners while the repository is public.
The workflow uses a read-only token and does not upload board data or caches.
