"""Policy-owned schedule. The model picks goals, never its own permissions."""
from pathlib import Path
import subprocess

from roles import DEVELOPERS, ROLES, WRITERS, Stop


def file_owners(files, configured):
    mapping = {}
    if set(configured) - set(files):
        raise ValueError("角色映射只能引用已指定的文件")
    for name in files:
        ext = Path(name).suffix.lower()
        default = ("ios" if ext in (".swift", ".m", ".mm") else
                   "web" if ext in (".tsx", ".jsx", ".js", ".css", ".ts", ".html") else
                   "h5" if ext == ".vue" else "backend")
        role = configured.get(name, default)
        if role not in DEVELOPERS:
            raise ValueError("文件负责人必须是 backend、web、h5 或 ios")
        mapping[name] = role
    return mapping


def inventory(targets, owners):
    groups = {}
    for key in targets:
        if key.startswith("file:"):
            role = owners[key[5:]]
        elif key.startswith("docs/"):
            role = "knowledge"
        elif key.startswith("designs/"):
            role = "ux"
        else:
            role = "product"
        groups.setdefault(role, []).append(key)
    return groups


def node(role, needs=(), goal=None, targets=()):
    return dict(role=role, needs=list(needs), goal=goal or ROLES[role][1],
                targets=list(targets), state="waiting", summary="", attempt=0)


def schedule(reply, available, team, checked, watched):
    assignments = {}
    for item in reply["assignments"]:
        role, keys = item["role"], item["targets"]
        if (role not in WRITERS or role in assignments or not item["goal"].strip() or
                not keys or len(set(keys)) != len(keys) or set(keys) - set(available.get(role, []))):
            raise Stop("主控分工重复、越权或缺少明确任务")
        assignments[role] = item
    if not assignments:
        raise Stop("主控没有可交付的任务")
    files = bool(set(assignments).intersection(DEVELOPERS))
    if files and not checked:
        raise Stop("代码候选必须接入项目检查")
    full = team or files or len(assignments) > 1 or watched or reply["architecture"] == "yes"
    graph = [node("lead")]
    if watched:
        graph.append(node("patrol", ["lead"]))
    if full:
        graph.append(node("investigate", [graph[-1]["role"]]))
    if files or reply["architecture"] == "yes":
        graph.append(node("architecture", [graph[-1]["role"]]))
    if full:
        graph.append(node("plan", [graph[-1]["role"]]))
    previous = graph[-1]["role"]
    for role, item in assignments.items():
        graph.append(node(role, [previous], item["goal"], item["targets"]))
    needs = list(assignments)
    if files or len(assignments) > 1:
        graph.append(node("integration", needs))
        needs = ["integration"]
    if full or checked:
        graph.append(node("testing", needs))
        needs = ["testing"]
    graph.append(node("review", needs))
    return graph


def begin(job, role):
    nodes = {n["role"]: n for n in job["flow"]}
    current = nodes.get(role)
    if (not current or current["state"] != "waiting" or
            any(nodes[r]["state"] != "done" for r in current["needs"])):
        raise Stop("缺少上游交付或重复运行角色")
    current.update(state="running", attempt=job["repairs"])
    return current


def reset_attempt(job):
    for step in job["flow"]:
        if step["role"] in (*WRITERS, "integration", "testing", "review"):
            step.update(state="waiting", summary="", attempt=job["repairs"])


def halt(job, reason):
    for step in job.get("flow", []):
        if step["state"] == "running":
            step.update(state="blocked", summary=reason)
        elif step["state"] == "waiting":
            step.update(state="held")


def git(path, *args):
    try:
        return subprocess.check_output(["git", "-C", str(path), *args], stderr=subprocess.DEVNULL,
                                       timeout=6, encoding="utf-8", errors="replace").strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("无法读取巡检仓库的本地 Git 记录") from exc


def heads(repos):
    return [git(path, "rev-parse", "--verify", "HEAD") for path in repos]


def recent(repos, revisions):
    commits = []
    for index, (repo, rev) in enumerate(zip(repos, revisions)):
        for row in git(repo, "log", "-10", "--format=%H %s", rev).splitlines():
            sha, _, title = row.partition(" ")
            files = git(repo, "diff-tree", "--root", "--no-commit-id", "--name-only",
                        "--no-renames", "-r", sha).splitlines()
            commits.append(dict(repo=index + 1, id=sha, title=title[:200], paths=files[:50]))
    return commits
