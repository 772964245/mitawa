"""Generate an isolated, synthetic, offline example with a visible failure."""
from pathlib import Path
import tempfile
import board

root = Path(tempfile.mkdtemp(prefix="mitawa-demo-"))
project = dict(title="阅读清单", note="演示数据 · 未连接真实应用",
               flow=[dict(name="收藏"), dict(name="离线阅读")],
               cases={"read": {"name": "重启后阅读", "node": 1,
                               "expect": "断网重启仍可读取已收藏的文章。", "watch": {}}})
board.write(root / "project.json", board.dump(project))
board.run_case(root, "read", {}, lambda key, run: (2, dict(
    status="fail", headline="重启后找不到已缓存的文章",
    input="收藏一篇文章，断开网络，再次打开。",
    checks=[["pass", "首次收藏", "文章已保存。"], ["fail", "离线重启", "列表为空。"]],
    cols=["文章数", "保存前", "保存后", "重启后"], rows=[["收藏", 0, 1, 0]])))
print(root / "index.html")
