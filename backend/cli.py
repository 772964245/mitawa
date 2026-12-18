"""Local evidence board. Only the trusted adapter runs the tests."""
import argparse
import json
from pathlib import Path
import sys

from . import storage, workflow
from .evidence import record
from .impact.planning import compare_plan, plan
from .project import configure
from .serialization import dump
from .snapshot import brief, collect
from .web.render import refresh, render
from .web.server import serve


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path)
    cli.add_argument("action", choices=["serve", "scan", "configure", "record", "summary", "backup", "export", "register", "progress", "plan", "compare"])
    cli.add_argument("--directory",type=Path)
    cli.add_argument("--baseline", type=Path, help="Trusted earlier workspace copy")
    cli.add_argument("--target", action="append", metavar="REPO=FULL_SHA")
    cli.add_argument("--triage", action="store_true", help="Apply daily evidence triage even to a pinned replay")
    cli.add_argument("--advice", action="store_true", help="Read snapshot-bound suggestions on stdin")
    cli.add_argument("--freeze", action="store_true", help="Save a plan in the current SQLite workspace")
    cli.add_argument("--label", default="")
    cli.add_argument("--online", action="store_true", help="opt in to gh read requests")
    cli.add_argument("--welcome", action="store_true", help="show setup page while waiting for cases")
    cli.add_argument("--port", type=int, default=0)
    args = cli.parse_args()
    if args.action == "plan":
        print(dump(plan(args.project, baseline=args.baseline, online=args.online, freeze=args.freeze, triage=args.triage,
                        targets=dict(x.split("=", 1) for x in args.target) if args.target else None,
                        advice=json.load(sys.stdin) if args.advice else None, label=args.label)))
    elif args.action == "compare":
        print(dump(compare_plan(args.project, json.load(sys.stdin))))
    elif args.action == "serve":
        serve(args.project, args.port, args.online, 120 if args.online else 20, args.welcome)
    elif args.action == "backup":
        with storage.connect(args.project) as db:
            print(storage.backup(db, args.project / storage.NAME))
    elif args.action == "export":
        print(refresh(args.project, args.online))
    else:
        if args.action == "configure":
            obj = json.load(sys.stdin)
            configure(args.project, obj, obj.pop("_tickets",{}))
        elif args.action == "register":
            if not args.directory:
                cli.error("register requires --directory")
            workflow.register(args.project,args.directory)
        elif args.action == "progress":
            action = json.load(sys.stdin)
            if action.get("action") not in ("building","ready"):
                cli.error("progress requires building or ready")
            workflow.change(args.project,action)
        elif args.action == "record":
            record(args.project, json.load(sys.stdin), args.online)
        if args.action == "scan":
            print(render(args.project, args.online)[0])
        else:
            print(dump(brief(collect(args.project, args.online))))
