#!/usr/bin/env python3
"""Independent example checks for the sample project's written acceptance criteria only."""
import json
import sys

payload = json.load(sys.stdin)
docs = json.dumps(payload["project"]["docs"], ensure_ascii=False)
results = []
for case, phrase, label in [
    ("R01", "重复点击不重复创建任务", "文档保留防重复要求"),
    ("R02", "终审未完成时没有发布入口", "文档保留终审限制"),
]:
    found = phrase in docs
    results.append(dict(id=case, status="pass" if found else "fail",
                        actual="仅核对文档 · " + (label if found else "缺失原始约束 “" + phrase + "”")))
json.dump({"candidate": payload["candidate"], "results": results}, sys.stdout)
