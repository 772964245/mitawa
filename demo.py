"""Generate a private, completely synthetic reading-list canvas."""
from base64 import b64encode
from pathlib import Path
import tempfile

import board


def artwork():
    # Original vector artwork for a fictional mobile reader. No network assets.
    return """<defs>
    <linearGradient id="sky" x2="0" y2="1"><stop stop-color="#ffbf90"/><stop offset="1" stop-color="#fff5c8"/></linearGradient>
    <linearGradient id="sea" x2="0" y2="1"><stop stop-color="#9ad1d3"/><stop offset="1" stop-color="#2b6584"/></linearGradient>
    <path id="pine" d="M0 0l-3 9 2-1-4 8 3-1-4 9 5-2v5h2v-5l5 2-4-9 3 1-4-8 2 1z"/>
    <g id="fuji">
    <rect width="210" height="128" fill="url(#sky)"/>
    <circle cx="142" cy="38" r="23" fill="#fff5d5"/>
    <path fill="#ed956e" d="M0 70L42 51 84 62 173 45 210 54V97H0"/>
    <path fill="#526797" d="M0 88L60 57 90 23 104 22 149 63 210 83V103H0"/>
    <path fill="#fff4e6" d="M61 56L90 23 104 22 139 55 110 39 115 50 99 37 96 53 89 40 77 50 82 40Z"/>
    <path fill="#788abb" d="M17 81L83 36 62 67 96 48 77 74 105 53 104 92Z"/>
    <path fill="#395279" d="M0 57L39 66 64 81 146 84 210 55V97H0"/>
    <rect y="85" width="210" height="43" fill="#efb68b"/>
    <path stroke="#fff1d2" stroke-width="2" d="M76 90h70m-33 7h65m-93 7h56m-23 6h32m-92 10h60"/>
    <path fill="#223955" d="M0 65L61 89 0 94ZM210 64L149 89H210ZM0 100L105 128H0ZM210 98L131 128H210Z"/>
    <path stroke="#704539" fill="none" d="M36 28q4-1 6 3q2-4 6-4m-21 9q4-1 6 3q2-4 6-4"/>
    </g>
    <g id="coast"><rect width="210" height="128" fill="#b9ddf4"/>
    <path fill="#f3f8ea" d="M0 0L45 13 117 20 85 23 15 18 0 25M210 27L118 38 210 35"/>
    <rect y="48" width="210" height="80" fill="url(#sea)"/>
    <path fill="#264464" d="M0 27L52 46 72 77 112 102 130 128H0"/>
    <path fill="#86b597" d="M0 22L57 43 70 66 35 60 0 87"/>
    <path fill="#fff9eb" d="M147 39V85H122Z M151 54L165 85H151Z M120 88H169L161 95H129Z"/>
    <path stroke="#c7e4f0" stroke-width="2" d="M72 55h40m62 28h20m-98 17h57m-1 7h34"/>
    </g>
    <g id="wood"><rect width="210" height="128" fill="#e1e9ce"/>
    <circle cx="135" cy="36" r="25" fill="#fffeda"/>
    <path fill="#95bba7" d="M0 12L138 70 210 29V128H0"/>
    <path fill="#477e78" d="M0 56L94 78 210 48V128H0"/>
    <path fill="#163f49" d="M0 73L93 105 210 65V128H0"/>
    """ + "".join(f'<use href="#pine" fill="#163f49" transform="translate({x} {y}) scale({z})"/>'
                  for x, y, z in [(9, 15, 4), (32, 54, 2), (54, 70, 1.5), (148, 51, 2),
                                  (169, 30, 3), (189, 4, 4), (205, 56, 2)]) + "</g></defs>"


def screen(i):
    def label(x, y, title, size=11, weight=500, color="#1e2739", anchor="start"):
        return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                f'font-weight="{weight}" fill="{color}">{title}</text>')

    def art(k, x, y, w, h):
        return (f'<svg x="{x}" y="{y}" width="{w}" height="{h}" viewBox="0 0 210 128" '
                f'preserveAspectRatio="xMidYMid slice"><use href="#{k}"/></svg>'
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" stroke="white" '
                'stroke-width="5" fill="none"/>')

    def row(y, k, title, info):
        return (art(k, 13, y, 72, 55) + label(94, y+21, title, 12, 650)
                + label(94, y+41, info, 9, 400, "#768097"))

    grey, blue = "#828b9d", "#395bea"
    s = ('<svg xmlns="http://www.w3.org/2000/svg" width="390" height="844" viewBox="0 0 240 519.38" '
         'font-family="-apple-system, system-ui, sans-serif"><rect width="240" height="520" fill="white"/>'
         + artwork() + label(17, 18, "9:41", 10, 650)
         + '<path stroke="#172233" stroke-width="2.5" d="M187 17v-3m4 3v-5m4 5v-7"/>'
         '<path fill="#172233" d="M199 12q6-5 12 0l-6 6z"/><rect x="213" y="11" width="12" height="6" rx="2"/>')
    if i == 0:
        s += label(16, 51, "发现", 20, 750) + label(76, 50, "关注", 13, 500, grey)
        s += '<circle cx="214" cy="42" r="6" stroke="#24304a" stroke-width="1.7" fill="none"/><path stroke="#24304a" stroke-width="2" d="M219 47l5 5"/>'
        s += art("fuji", 12, 64, 216, 128)
        s += label(16, 210, "在山与湖之间", 16, 700) + label(16, 229, "山野手记    ·    6 分钟阅读", 10, 450, grey)
        s += row(257, "coast", "去海边吹吹风", "旅行   ·   4 分钟")
        s += row(332, "wood", "深入森林的夏天", "自然   ·   8 分钟")
    elif i == 1:
        s += label(14, 48, "‹", 25) + label(201, 44, "•••", 13)
        s += art("fuji", 12, 56, 216, 117) + label(16, 200, "在山与湖之间", 19, 750)
        s += label(16, 221, "山野手记    /    6 分钟阅读", 10, 450, grey)
        for j, t in enumerate(["清晨的湖面没有风，远山的轮廓", "在雾里慢慢清晰。我们沿着湖岸", "散步，等第一缕阳光落在水面。",
                               "路旁的树影随着鸟声轻轻摇晃，", "石阶一直通向安静的湖湾。"]):
            s += label(16, 247+j*19, t, 12, 400, "#475469")
        s += '<g transform="translate(0 145)"><rect fill="#395bea" x="15" y="303" width="210" height="36" rx="9"/><path d="M77 315h9v12l-4.5-3-4.5 3z" stroke="white" stroke-width="1.4" fill="none"/>'
        s += label(96, 325, "加入收藏", 12, 650, "white") + "</g>"
    elif i == 2:
        s += label(16, 51, "我的收藏", 19, 750) + label(200, 49, "管理", 11, 500, blue)
        s += label(16, 82, "全部  3", 12, 650, blue) + label(81, 82, "已下载", 12, 500, grey)
        s += '<rect x="15" y="89" width="36" height="2" rx="1" fill="#395bea"/>'
        s += row(107, "fuji", "在山与湖之间", "已下载   ·   6 分钟")
        s += row(199, "coast", "去海边吹吹风", "旅行   ·   4 分钟")
        s += row(291, "wood", "深入森林的夏天", "自然   ·   8 分钟")
    else:
        s += label(14, 49, "‹", 25) + label(120, 47, "离线阅读", 14, 650, anchor="middle")
        s += '<g transform="translate(0 75)"><circle cx="120" cy="145" r="48" fill="#eff3ff"/><path fill="#b8c8f9" d="M86 132l28-10 11 8 29 1-5 36-26 3-29-3z"/><path fill="#617fec" d="M89 136q19-7 31 4 12-10 31-4v33q-18-5-31 4-13-9-31-4z"/><path fill="none" stroke="#fff" stroke-width="2" d="M120 140v32M96 145l16 2m-16 5 16 2m16-6 15-3m-15 10 15-3"/><circle cx="152" cy="119" r="13" fill="#fff" stroke="#dee6fb"/><path stroke="#ec6254" stroke-width="2" d="M144 111l16 16M144 117q8-7 16 0M147 121q5-4 10 0M151 125h2" fill="none"/>'
        s += label(120, 219, "暂无离线文章", 16, 700, anchor="middle")
        s += label(120, 241, "连接网络后重新加载", 11, 400, grey, "middle")
        s += '<rect fill="#eff3ff" x="72" y="263" width="96" height="34" rx="17"/>'
        s += label(120, 284, "重新加载", 12, 650, blue, "middle") + "</g>"
    if i in (0, 2):
        s += '<g transform="translate(0 155)"><path stroke="#edf0f6" d="M0 310h240"/>'
        for j, t in enumerate(["发现", "收藏", "我的"]):
            c = blue if j == i//2 else grey
            s += f'<g stroke="{c}" fill="none" stroke-width="1.7" transform="translate({40+80*j} 325)">'
            s += ['<circle r="6"/><path d="M-2 2l1-3 3-1-1 3z"/>', '<path d="M-5-6H5V6L0 3-5 6Z"/>',
                  '<circle cy="-3" r="3"/><path d="M-6 6q6-9 12 0"/>'][j] + '</g>'
            s += label(40+80*j, 345, t, 9, 550, c, "middle")
        s += "</g>"
    return "data:image/svg+xml;base64," + b64encode((s + "</svg>").encode()).decode()


def desktop(i, title):
    """Synthetic wide companion screens for the same reading flow."""
    banner = ["本周推荐", "文章详情", "已保存的文章", "离线阅读"][i]
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="900" '
              'viewBox="0 0 720 450" font-family="sans-serif">', artwork(),
              '<rect width="720" height="450" fill="#fffefb"/>',
              '<rect width="145" height="450" fill="#edf4ef"/>',
              '<text x="26" y="48" font-weight="700" fill="#174638" font-size="21">拾页</text>',
              f'<text x="177" y="55" font-weight="650" fill="#203936" font-size="23">{banner}</text>']
    for idx, item in enumerate(("发现", "文章", "我的收藏", "离线阅读")):
        color = "#146a56" if idx == i else "#748680"
        pieces.append(f'<text x="26" y="{106+idx*40}" fill="{color}" font-size="15">{item}</text>')
    for idx, (art, name) in enumerate((("fuji","在山与湖之间"),("coast","沿着海岸走"),("wood","森林散步"))):
        y = 82 + idx*115
        label = ["阅读文章","收藏","已下载","打开"][i]
        pieces.extend([f'<use href="#{art}" transform="translate(177,{y}) scale(.74)"/>',
                       f'<text x="354" y="{y+38}" font-size="18" fill="#21473c">{name}</text>',
                       f'<text x="354" y="{y+70}" font-size="14" fill="#779184">{title} · 阅读清单</text>',
                       f'<text x="610" y="{y+50}" font-size="14" fill="#146a56">{label}</text>'])
    return "data:image/svg+xml;base64," + b64encode(("".join(pieces)+"</svg>").encode()).decode()


def step(key, name, desc, x, y, *edges, kind="action", children=None):
    return dict(id=key, name=name, desc=desc, x=x, y=y, next=list(edges), kind=kind, children=children or [])


def example(root):
    cache = [
        step("lookup", "按用户读取索引", "检查本地文章 ID 与版本。", 0, 0, ["valid", "读取"]),
        step("valid", "缓存版本一致？", "索引版本必须与正文一致。", 1, 0,
             ["load", "一致"], ["ignore", "版本不符"], kind="decision"),
        step("load", "装载本地正文", "展示原文并恢复上次阅读位置。", 2, 0),
        step("ignore", "跳过失效条目", "保留收藏，不展示过期内容。", 1, 1)]
    pages = [
        ("discover", "发现文章", "展示推荐内容，打开对应文章。", 0, 0, [["detail", "打开"]], [
            step("list", "载入推荐", "读取第一页文章。", 0, 0, ["open", "点击"]),
            step("open", "打开文章", "按文章 ID 读取标题和正文。", 1, 0)]),
        ("detail", "文章详情", "确认登录状态，再按文章 ID 去重收藏。", 1, 0,
         [["saved", "收藏"], ["login", "未登录"]], [
            step("tap", "点击收藏", "保留文章 ID。", 0, 0, ["auth", ""]),
            step("auth", "已登录？", "读取当前用户的会话。", 1, 0, ["write", "是"], ["redirect", "否"], kind="decision"),
            step("write", "写入收藏", "用户和文章组成唯一键。", 2, 0),
            step("redirect", "跳转登录", "记录原文地址，等待返回。", 1, 1)]),
        ("saved", "我的收藏", "保存索引、下载正文，支持管理收藏。", 2, 0,
         [["offline", "断网重启"], ["remove", "移除"]], [
            step("save", "保存索引", "按用户隔离收藏记录。", 0, 0, ["download", ""]),
            step("download", "下载完成？", "校验正文是否已完整写入。", 1, 0,
                 ["mark", "是"], ["retry", "否"], kind="decision"),
            step("mark", "显示已下载", "只标记可读的文章。", 2, 0),
            step("retry", "等待重试", "恢复网络后重试一次。", 1, 1)]),
        ("offline", "离线阅读", "重启后优先检查网络，再从本地恢复已下载的文章。", 3, 0, [], [
            step("start", "重新打开应用", "进程重启，内存已清空。", 0, 0, ["network", "启动"]),
            step("network", "网络可用？", "按设备网络状态选择数据源。", 1, 0,
                 ["local", "离线"], ["online", "在线"], kind="decision"),
            step("local", "读取本地缓存", "按用户与版本查找本地正文。", 2, 0,
                 ["render", "命中"], ["empty", "未命中"], children=cache),
            step("render", "展示已下载文章", "恢复文章列表和阅读位置。", 3, 0),
            step("online", "同步云端收藏", "获取最新的收藏记录。", 1, 1),
            step("empty", "显示空状态", "提示联网后重试。", 2, 1)]),
        ("login", "登录后返回", "恢复原文与收藏意图", 1, 1, [], [
            step("sign", "完成登录", "验证用户身份。", 0, 0, ["resume", "成功"]),
            step("resume", "返回原文", "还原用户的阅读位置。", 1, 0)]),
        ("remove", "移除收藏", "确认后清理离线副本", 2, 1, [], [
            step("ask", "确认移除？", "等待用户确认，不提前删除。", 0, 0, ["delete", "确认"], ["keep", "取消"], kind="decision"),
            step("delete", "清理副本", "移除索引与本地文件。", 1, 0),
            step("keep", "保留收藏", "原有记录保持不变。", 0, 1)])]
    flow = []
    for i, (key, name, desc, x, y, edges, logic) in enumerate(pages):
        node = dict(id=key, name=name, desc=desc, x=x, y=y, next=list(edges), logic=logic)
        if i < 4:
            node.update(previews={"web":dict(src=desktop(i,name), label="设计示意"),
                                  "h5":dict(src=screen(i), label="设计示意")})
        flow.append(node)
    specs = [
        ("browse", 0, "打开推荐文章", "list open", "点击推荐列表第一篇文章。", "进入《在山与湖之间》。", "标题和文章 ID 均匹配。"),
        ("add", 1, "首次收藏", "tap auth write", "登录后收藏文章 A17。", "收藏列表新增一条记录。", "列表由 2 条增至 3 条。"),
        ("repeat", 1, "连续点击收藏", "tap write", "200 毫秒内连续点击两次。", "只新增一条收藏。", "仅新增一条 A17 记录。"),
        ("guest", 1, "访客收藏", "auth redirect", "退出登录后点击收藏。", "先登录，保留原文地址。", "已跳转登录并带回原文地址。"),
        ("download", 2, "保存离线正文", "save download mark", "联网下载文章 A17。", "正文写入后显示已下载。", "索引与本地文件均已写入。"),
        ("retry", 2, "网络中断后重试", "download retry", "下载途中断网，再恢复网络。", "只重试一次，不重复保存。", None),
        ("read", 3, "断网重启后阅读", "start network local lookup valid load render", "收藏 A17 并下载正文，关闭应用，断网后重启。", "列表保留 1 篇文章，正文可打开。", "列表为空，无法打开已下载的文章。"),
        ("sync", 3, "联网重启", "start network online", "联网重新启动应用。", "显示云端的 3 条收藏。", "同步完成，共 3 条。"),
        ("missing", 3, "首次离线打开", "local empty", "新设备未下载任何内容，离线打开。", "显示空状态并提示联网。", "已显示联网提示。"),
        ("expire", 3, "缓存版本不匹配", "local valid ignore", "索引为 v2，本地正文为 v1。", "忽略过期正文，保留收藏记录。", None),
        ("return", 4, "登录返回原文", "sign resume", "在文章 A17 中登录成功。", "返回原文，不重复收藏。", "返回 A17，保留阅读位置。"),
        ("cancel", 5, "取消移除", "ask keep", "点击移除后选择取消。", "收藏和副本都保留。", None),
        ("remove", 5, "确认移除", "ask delete", "选择一篇已下载的文章并确认移除。", "删除收藏记录及离线副本。", None)]
    cases = {k: dict(name=name, node=i, input=given, expect=expect, watch={}, steps=ids.split(), layer="示例")
             for k, i, name, ids, given, expect, result in specs}
    events = [
        dict(node=3, at="2026-06-11T09:30:00+08:00", title="调整离线恢复规则",
             before="仅当前会话内可读。", after="已下载的正文在断网重启后仍可读。"),
        dict(node=2, at="2026-06-10T12:00:00+08:00", title="增加下载完成校验",
             before="收藏后即标记为离线可读。", after="验证本地正文后才展示已下载。")]
    cfg = dict(
        title="阅读清单", note="演示数据 · 页面为设计示意，结果与版本均为模拟记录。",
        demo=True, events=events, flow=flow, cases=cases)
    old = dict(cases["read"], expect="当前会话下，断网后仍能打开文章。")
    board.configure(root, dict(cfg, events=[], cases=dict(cases, read=old)))
    board.record(root, dict(case="read", status="pass", versions={}, at="2026-06-09T15:00:00+08:00",
                            input="已收藏，保持应用开启并断网。", headline="可打开已加载的文章。",
                            checks=[["pass", "当前会话", "文章可读。"]]))
    board.configure(root, cfg)
    for j, (key, i, name, _, given, _, result) in enumerate(specs):
        if result is None:
            continue
        status = "fail" if key == "read" else "pass"
        checks = [[status, name, result]]
        if key == "read":
            checks = [["pass", "重启前", "收藏 1 条，正文已下载。"],
                      ["fail", "断网重启", "期望 1 条，实际 0 条。"]]
        observations = {k: ["pass", result] for k in cases[key]["steps"]}
        if key == "read":
            observations = {
                "start": ["pass", "应用已重新启动。"],
                "network": ["pass", "已识别为离线模式。"],
                "local": ["fail", "已下载 1 篇，读取结果为 0 篇。"],
                "lookup": ["fail", "按用户读取索引，未找到 A17。"],
            }
        board.record(root, dict(case=key, status=status, headline=result, versions={}, input=given,
                                observations=observations,
                                at=f"2026-06-12T10:{j:02}:00+08:00", checks=checks))
    board.refresh(root)
    return root / "index.html"


if __name__ == "__main__":
    print(example(Path(tempfile.mkdtemp(prefix="mitawa-demo-"))))
