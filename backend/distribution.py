"""Explicit file lists for the offline viewer and the installed skill."""
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]

ASSETS = (
    "canvas/canvas.css", "canvas/ui.js", "canvas/state.js", "canvas/layout.js",
    "canvas/graph.js", "canvas/navigation.js", "canvas/panel.js", "canvas/dialogs.js",
    "canvas/interactions.js",
    "workspace/workspace.css", "workspace/navigation.js", "workspace/lanes.js",
    "workspace/review.js", "workspace/actions.js", "workspace/plan.js",
    "recap/recap.css", "recap/recap.js",
    "insight/insight.css", "insight/model.js", "insight/view.js",
)

RUNTIME_FILES = (
    "board.py", "storage.py", "workflow.py",
    "backend/__init__.py", "backend/cli.py", "backend/distribution.py",
    "backend/project.py", "backend/evidence.py", "backend/snapshot.py",
    "backend/serialization.py", "backend/recap.py", "backend/storage.py", "backend/workflow.py",
    "backend/impact/__init__.py", "backend/impact/sources.py", "backend/impact/selection.py",
    "backend/impact/triage.py", "backend/impact/planning.py",
    "backend/web/__init__.py", "backend/web/render.py", "backend/web/server.py",
    "frontend/template.html", "frontend/welcome.html",
    *("frontend/" + name for name in ASSETS),
)

SKILL_FILES = RUNTIME_FILES + (
    "SKILL.md", "agents/openai.yaml", "README.md", "README.zh-CN.md",
    "service.py", "backend/service.py", "demo.py", "examples/__init__.py", "examples/reading_list.py",
)
