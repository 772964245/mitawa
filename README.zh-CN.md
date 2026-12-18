# Mitawa

[English](README.md) · [macOS 后台运行和登录自启](#macos-后台运行和登录自启) · 本地验收工作台与 Codex Skill

在 Codex 里讨论需求，在浏览器里沿着业务流程查看验收结果。每次运行会保存当时的预期、实测结果和代码版本。代码变了，画布会标出可能需要复测的环节。

## 快速开始

### 1. 下载

[下载 ZIP](https://github.com/772964245/mitawa/archive/refs/heads/main.zip)，解压后在包含 `demo.py` 的文件夹打开终端。也可以用 Git 下载。

```sh
git clone https://github.com/772964245/mitawa.git
cd mitawa
```

准备 Python 3.9 或更高版本。接入真实代码仓库还需要 Git。示例使用 Python 标准库，无需安装依赖、登录账号或设置 API 密钥。Windows 用户可以把下文的 `python3` 换为 `py -3`。

### 2. 看懂第一张画布

```sh
python3 -B demo.py
```

复制终端打印的完整 `index.html` 路径，在浏览器打开。你会看到「阅读清单」里的一次**预设失败**。文章收藏成功，重启后列表却为空。这说明示例正常运行。示例只写临时目录，不读取你的项目。

拖动空白处平移、滚轮缩放，拖动页面可以重新摆放。按 F 查看全图，用 ⌘ K 或 Ctrl K 搜索任意节点。使用本地服务时，松手后自动将节点位置、视野中心和缩放比例保存到 SQLite。产品画布、系统总览和每层逻辑图分别保存。恢复默认布局只影响当前层。离线 HTML 可预览导出时的布局，拖动不会写回。

1. 点「离线阅读」下方的「展开逻辑」，沿离线分支查看「读取本地缓存」，再点「深入流程」。
2. 点「按用户读取索引」对照步骤证据、整条用例的输入、预期和实际结果。按 Esc 关闭详情或返回上层。
3. 打开「历史」对照旧规则与本次失败。点「初验与复验」查看未运行的用例。示意页面、测试结果和日期均为示例。

**按测试结果验收**　文件变化只影响选测。打开「待验证」看需要重新验收的数量，测试失败或验收标准改变才会计入。首次验证、受阻和手动复测另列。已有完整通过证据的用例留在「已验收」，保留原实测时间和版本。对应测试通过后更新证据。缺少步骤观测时，逻辑图保留未验证。

人工验收保留原决定和时间。后续失败优先显示，人工确认不能覆盖未解决的测试失败，也不替代客观证据。整条 PR 的 CI 成功只说明该工作流通过。请用 `board.run_case` 或 `record` 逐条关联用例、版本和检查结果。

`summary.reaccept` 列出需重新验收的用例，`summary.missing_evidence` 列出未测、证据不全或沿用原验收的用例。`current_status` 的 `manual` 表示人工已验收，`retained` 表示沿用验收，`stale` 表示标准已变。原报告和原提交始终可查。

开发侧查看 `summary.regression` 和其中尚未绑定测试的 `regression_unmapped`。按用例核对范围后，在项目的 `impact.tests` 登记固定测试 ID，详见[接入方法](README.md#acceptance-and-test-selection)。用例、平台、规则或文档变化会使绑定失效。跳过和缺失不能消除旧失败。相同提交下，改动其他文件不影响已测依赖的判断，原快照仍保留。

Mitawa 自验在仓库根目录运行 `python3 -B ci.py --browser "$CHROME" --regression "$PROJECT" --workspace "$WORKSPACE_ID"`。只有显式指定目标才会追加对应测试结果。普通 CI 和浏览器刷新均不会写入验收结论。

### 3. 安装到 Codex

如果只需要浏览器画布，可以跳过本步。在解压目录执行一次即可。

```sh
python3 -B install.py
```

脚本将运行文件复制到 `~/.agents/skills/mitawa`，不会覆盖已有目录。安装后在 Codex 输入 `$mitawa`。如果没看到它，重启 Codex。[查看 Codex Skill 安装说明](https://developers.openai.com/codex/skills/)

### 4. 在 Codex 里使用

先试这一句，确认 Skill 使用正常。

> $mitawa 只运行随附的阅读清单示例，给我画布路径并解释失败原因。不要读取或修改当前项目。

再打开自己的项目，按需要唤醒。比如你正在开发一个收藏功能，可以这样说。

> $mitawa 帮我验收收藏文章后离线重启的流程。先只读分析现有代码和测试，把验收资料放在仓库外的私有目录。告诉我会运行哪些真实组件、哪些环节要模拟。先不改代码。

普通对话不会自动启用这个 Skill。真实项目需要提供或编写测试适配器，负责启动环境、执行操作和独立检查结果。只有流程定义时，页面仍显示未运行。

### 5. 自动更新和复测

通过 `board.configure` 建立包含 `mitawa.sqlite3` 的私有验收目录后，从本工具的解压目录执行下面的命令。把路径换成你的实际目录。

```sh
python3 -B board.py "/path/to/private-board" serve
```

打开终端打印的本机地址。保持终端运行，按 Ctrl+C 停止。服务默认每 20 秒检查配置的本地 Git 仓库，发现关联文件变化时提示复测。它不会自动运行项目代码。你可以在 Codex 里说「只复测这次改动影响的场景，保留上一次结果」。

默认不访问 GitHub。显式启用 `--online` 时需要已登录的 GitHub CLI。PR 关联表示代码来源，无法证明已上线。详细配置、接入测试和限制见 [英文技术说明](README.md#use-your-own-trusted-adapter)。

## 先看方案，再开工

在已安装 Skill 的 Codex 中输入「$mitawa 给阅读清单增加批注，先把方案、边界和用例放到这个项目，等我选版再开发」。仅改错字或间距可直接在对话里处理。

1. 运行本地服务。左上角选择项目，展开模块、页面和步骤。输入关键词或按 ⌘ K / Ctrl K，按完整路径定位。点「全部流程」回到全图。首次默认 Web，可切到 H5。各端分别保存布局。旧图保留原比例，缺失的预览不会由另一端代替。
2. 点需求卡的用例，再点「版本与方案」。核对范围、逻辑和输入输出，按需展开文档。多次补充保留同一版。需要独立方案时点「另存为新版本」。浏览不算批准，点「确认按此版开发」才选定。回到 Codex 让 Agent 继续，它会重新读取决定。页面不自动唤醒模型。
3. 左侧「待推进」显示待评审、待开发和开发中。「待验证」列出失败、标准变化、首次验证、受阻和手动复测。「已验收」区分实测通过和人工决定。双方在 Codex 讨论业务修改。已确认范围发生变化时只复核有关部分。
4. 「移入回收站」会暂停整个需求，保留其版本、记录和证据，不回滚代码。恢复后需要复核。离线导出的 HTML 仅用于阅读，选版和回收站使用本机服务。

新增、修改或删除页面的共享规格原文（`document`）后，该页需要重新确认。历史证据仍可查看。重新确认后，将受影响用例标记为待验证，再按新原文复测。只涉及某一步的规则请写在对应步骤中，这样只需复核引用该步骤的用例。

### 项目速览

在左侧目录打开 **项目速览**。也可以在当前项目地址后加 `#insight`、`#insight/map` 或 `#insight/play`。离线导出使用导出时的记录。本地服务在速览打开期间发现版本变化，会提示刷新，避免打断阅读。

- **30 秒简报** 从重验、预审、受阻、最近一次变更及证据缺口中优先展示最多三项。状态计数可以展开。点击「试试 30 秒接手」自行判断能否复述重点，计时不写验收结果。
- **规则地图** 按主题、规则和用例逐层查看。可以搜索测试名，查看步骤、原始预期、历史与关联 PR。多步共用测试清单只提示抽查。复制给 Codex 时沿用现有的标识与状态摘要。
- **情景推演** 从已进入验证阶段的真实用例开始，按顺序模拟测试、人工确认和修改标准。可撤销或重置，不执行测试，不更改工作台结论。并发写入不在模拟范围内。

默认按模块和流程组织。可在项目定义顶层添加可选的 `insightGroups`，通过 `board.configure` 保存。例如

```python
cfg["insightGroups"] = [dict(question="离线还能读吗？", rules=[
    dict(name="断网后可以重新打开已下载的内容", cases=["offline-read"])
])]
```

使用本项目的实际用例 ID。重复 ID 只归入首个匹配的规则。未分组的用例自动按模块和流程补齐。回收站不计入。分组不改验收标准和选测规则。

### 开发回归

打开左侧「开发回归」。先看「选中测试」，再展开单条理由。冻结后可切到「冻结清单」或「历史回放」。选测不会改写实测结论或代替审批。

在已安装的 Skill 目录运行以下命令，项目路径换成自己的私有工作区。

```sh
PROJECT="$HOME/Library/Application Support/Mitawa/state"
python3 -B board.py "$PROJECT" plan
python3 -B board.py "$PROJECT" plan --freeze --label "验证前选测"
```

- 本地程序按各用例上次实测版本核对差异，分别计算文件归属和证据状态。直接依赖、规则变化和旧失败优先复测。新项目和缺基线需要补证。未归类文件单列，先核对归属，不自动触发整个项目。
- Codex 按需补充调用方、共享数据和相邻入口。缺少业务判断时保留候选。不能用一句建议取消必测。已登记边界或历史定位文件未变可作为建议沿用的依据，仍需抽查。系统不会在后台调用模型，也不自动生成完整调用图。
- 每次保留基础 CI 和关键冒烟，按风险运行专项验证。定期或重要发布前做独立全量对照。发现漏选失败时，先扩大相关流程验证、补齐关联，边界不清时全量回归。
- 回放时用同一工作区变更前的可信副本和固定提交，如 `plan --baseline /private/copy --target app=完整提交号 --freeze`。每个仓库都要指定目标，副本目录包含 mitawa.sqlite3。不会把当前未提交改动混入历史回放。
- 冻结后再运行验收。把含冻结编号和参考用例 ID 的 `{"id":"冻结编号","reference":["case-id"]}` 从标准输入交给 `python3 -B board.py "$PROJECT" compare`。对照人工清单漏选和实测漏掉的失败分开统计。未取证、受阻、工作区有未提交变动等情况不算通过。没有失败样本无法估算漏测率。

项目可用现有配置的 `impact` 声明直接依赖、关联用例、高风险路径、常规检查及隔离边界。详见[参数与输入示例](README.md#incremental-verification)。

**日常复测** 只处理 `plan.selected` 中的直接依赖、用例独有文件命中、显式关联的一层入口和必须补证的情况。该清单用于安排测试，选中用例不会撤销验收。页面级关注只提供线索。通过 `summary.retest` 查看清单、推迟项和忽略路径。固定目标的历史回放保留原来的保守选测口径。

**按需扩大** 在本地「开发回归」选择一个流程或「整个项目」，点击「生成复测清单」。手动范围替换上一次手动选择，与日常必测合并。只纳入可验证的用例，保存在当前项目的 SQLite。让 Codex 读取清单执行，按钮本身不会运行脚本。旧结果不抵扣，版本变更时暂停。取消只撤销手动范围。

**按项目忽略** 在可信项目配置中加上以下字段，再通过 `board.configure` 保存修订。仓库名和用例 ID 换成实际值。各项目独立配置，默认不忽略任何文件，工作台不自动读取仓库里的规则文件。

```json
{"impact":{"ignore":{"app":["/README.md","/docs/","/.editorconfig","!docs/contracts/**"]},"direct":{"checkout":{"app":["src/pay.py"]}}}}
```

按行匹配仓库相对路径，支持空行、`#` 注释、`/` 根目录、目录尾斜杠、`*`、`?`、`**` 路径段和 `!` 例外，最后命中的规则生效。语法是 Git 忽略规则的子集。仅过滤普通匹配和未归类提示，不覆盖显式直接依赖、风险路径、失败或规则变化。Git 工作区差异仍保留。

### 交付回顾

打开左侧 **交付回顾**，选择同一仓库的基线和目标。点一行看当时预期、基线结果、实测提交、人工决定和客观证据。选择 **当前工作区** 看未提交、未归类、待推进和缺少的验证。只有一个交付点或没有记录时只显示现状。可预览后手动复制单项说明给 Codex，关闭弹窗会保留原画布位置。

由可信适配器核对 GitHub 记录后，在现有 SQLite 项目修订中按时间追加 `deliveries`。保留历史项。下面使用已登记的仓库名、完整合并提交号、用例 ID 和真实的 CI 回执：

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

- 本地 Git 的合并或压缩提交标题须能核对 PR 编号，基线应是目标的祖先。行为映射使用 `feature`、`fix` 或 `change`。只有报告链接的 `details.pr` 是线索。验证过的版本、功能交付和代码行来源分别展示。
- 合并后的 CI 及可选的 `installed=dict(sha=..., at=...)` 必须有相同提交的回执。没有证据时省略。第二父提交与合并结果同树时可展示分支测试，保留其实际 SHA，不替代主线 CI 或部署。
- 人工记录写入 `details.automated=False`。仅明确依赖主观判断的用例放入项目 `judgmentCases`。客观实测缺口和失败仍会提示。回顾不修改原验收记录，不改表结构，也不自动发消息或联网。

### 登记第二个项目

在主工作区登记已经建好的独立工作区。每个目录有自己的 SQLite。后台服务的主目录通常是 `$HOME/Library/Application Support/Mitawa/state`。只登记自己信任、已授权的目录。

```sh
python3 -B board.py "/主工作区" register --directory "/第二个工作区"
python3 -B board.py "/主工作区" serve
```

已有后台服务时省略第二行。切换器只列出已登记项目，切换不会改变 Agent 的写入地址。复制同一个库会保留标识，不能作为另一个独立项目登记。升级前请先备份并同时更新 Skill 和后台运行文件。旧库的已有流程不会被自动认定为已批准的新需求。

### 复测分流

通过 board.configure 给可信项目添加分组。未设置 impact.triage 的项目保留原队列。
单次试用可执行 `plan --triage --freeze`，也可以加 --target 固定提交回放。
无需数据库迁移，不在后台调用模型。

```json
{"impact":{"triage":{
  "reading":{"cases":["open","resume"],"reason":"Reader and local cache",
    "paths":{"app":[["reader.js","function load(","function close("],"cache.js"]}},
  "release":{"cases":["main-ci"],"reason":"Verify the merge SHA","when":"merge"}
}}}
```

由 Codex 核对调用入口、共享数据和依赖函数，按行为登记分组。一个用例最多一个组，覆盖其关注的全部仓库。普通路径比较整个 Git 文件。三元组按路径、起始标记、结束标记比较原始字节，包含起始标记，不含结束标记。标记必须唯一。文件缺失、定位歧义、边界有变化或缺少分组时，交由 Codex 补测。未固定的工作区和未归类路径也会阻止共享项沿用。程序无法证明依赖登记完整。风险、失败、规则变化和手动复测优先。

打开「开发回归」查看原版本、定位和理由。selected 是日常清单，triage 分列补测、沿用、合并后核验和流程纠偏。后两项通过 when 指定 merge 或 process，需另外核实，不能当作通过。旧证据保留原版本。sample 优先抽查 priority 整数较高且实测较早的沿用项，失败则扩大到同组。先冻结再对照，快照变化重新判断。没有漏选参考项不代表没有漏掉缺陷。

## 数据存储与升级

每个私有项目目录使用一个 `mitawa.sqlite3`。Python 自带 SQLite，无需启动 Docker。旧 JSON 工作区不会被读取、迁移或删除。请用新目录重新接入源项目。配置与报告可通过标准输入传递。本机浏览器可保存布局、目录和预审决定。业务规则与实测证据通过受信任的适配器更新。

Agent 更新流程时必须沿用页面和逻辑步骤的稳定 ID。已保存的位置优先，新节点避开已有节点。同一层在其他标签页发生修改时，过期页面会提示重新载入。

```sh
python3 -B board.py "/path/to/private-board" summary
python3 -B board.py "/path/to/private-board" backup
python3 -B board.py "/path/to/private-board" export
```

这三条命令分别输出简要结果、创建数据库备份、导出离线 HTML。日常服务直接读取 SQLite。摘要里的 `current_status` 是当前判断，`status` 保留上次运行结论。数据库版本、项目修订和被测代码版本分别记录。

升级旧版 SQLite 时先备份再执行迁移，失败自动回滚。遇到更新的数据库版本或迁移校验不符会停止。恢复时先停止服务，在新目录将备份复制为 `mitawa.sqlite3`，用兼容版本运行 `summary` 核对后再启动。保留原库。

## macOS 后台运行和登录自启

如果希望关闭终端或 Codex 后还能查看画布，在解压目录运行下面这条命令。使用当前登录的普通用户，无需 `sudo`。请使用长期保留的 Python 3.9 或更高版本，解释器应放在「下载」和「文稿」目录之外。已安装新版 Skill 的用户也可以在 `~/.agents/skills/mitawa` 目录执行。

```sh
python3 -B service.py enable
```

看到 `running | login: on` 后，打开[本地工作台](http://127.0.0.1:43127/)。重启电脑后，登录当前 macOS 账号即可自动启动服务。登录时不会自动弹出浏览器。

| 命令 | 效果 |
| --- | --- |
| `python3 -B service.py start` | 立即在后台启动，保留原来的自启设置 |
| `python3 -B service.py status` | 查看服务、页面响应和自启状态 |
| `python3 -B service.py stop` | 立即停止，保留自启设置和验收记录 |
| `python3 -B service.py enable` | 立即启动，以后登录时也自动启动 |
| `python3 -B service.py disable` | 取消登录自启，当前运行的服务继续工作 |

**第一次接入项目**时，空白页会显示「复制启动提示」。点击后到 Codex 粘贴并补充需求。也可以参考[配置示例](README.md#use-your-own-trusted-adapter)，调用 `board.configure` 配置 `~/Library/Application Support/Mitawa/state` 目录中的 SQLite 工作台。该目录内的配置和报告请勿公开。服务每 20 秒检查一次，不会自动运行测试、查询 GitHub 或唤醒 Skill。

**已有验收目录**可以继续用上面的前台命令指定路径和端口。后台服务使用固定目录和端口，同一个目录只运行一个查看器。首次启动会把运行文件复制到 `~/Library/Application Support/Mitawa/runtime/`，请保留对应的 Python 解释器。登录自启配置位于 `~/Library/LaunchAgents/local.mitawa.board.plist`。服务意外退出时由 macOS 重启。请仅在可信的个人电脑上使用。

**排查和更新**时，如果端口占用，先停止占用该端口的查看器。服务不可访问时，查看 `~/Library/Application Support/Mitawa/state/service.log`，确认 Python 路径有效且 macOS 允许该登录项在后台运行。升级时先执行 `stop`，再到新版目录执行 `enable`。如果之前没有设置自启且只想临时使用，执行 `start` 即可。卸载前依次执行 `disable` 和 `stop`，删除文件前先备份验收目录。

## 维护与隐私

- 更新或卸载前，先确认安装目录里只有工具文件。把旧的 `mitawa` 文件夹移到 Skill 目录之外即可停用。更新时再运行新版本的安装脚本。
- 把 SQLite 数据库、备份、运行记录、截图、PR 资料和生成的画布保存在仓库之外。它们可能含有私有代码信息，切勿将它们公开发布。
- 仅使用你信任的适配器与验收资料。示例中的失败不会影响你的真实项目。

在下载目录执行 `python3 -B -m unittest -v` 可以验证工作台和安装器。测试只使用临时目录。

## 源码目录

- `backend/` 管理项目修订、验收证据、评审流程、SQLite 和画布快照。其中 `impact/` 负责 Git 比对和选测，`web/` 负责 HTML 渲染和本地 HTTP 服务。
- `frontend/` 按画布、工作区、交付回顾组织脚本和样式。独立页面按 `template.html` 中的顺序嵌入资源。新增运行文件时同步更新 `backend/distribution.py`，安装和后台启动共用这份清单。
- `examples/` 存放阅读清单示例，`tests/` 存放 Python 测试和浏览器交互检查。

命令仍从仓库根目录运行。适配器可用 `import board` 和 `from backend import storage, workflow`。

## 开发者检查

在源码目录执行 `python3 -B ci.py`。准备 Python 3.9+、Git 和 Node.js 20+。检查会在内存中编译 Python，运行单元测试，生成欢迎页和演示页，再检查页面里的 JavaScript 语法。普通使用无需 Node.js。测试模拟 macOS 后台管理，不会改动登录设置。

如果是可信的普通克隆，且没有自定义 Git 钩子，先确认 `.git/hooks/pre-push` 不存在，再运行 `install -m 755 hooks/pre-push .git/hooks/pre-push`。有现成钩子时请通过原有管理工具集成，避免覆盖。推送前会在临时目录检查每个待推送的分支或标签所指向的版本，并检查空白字符错误。请只对可信代码执行。本地钩子可以绕过，重新克隆后需要重新安装。

仓库公开期间，目标为 main 的 PR 和推送到 main 的变更还会在 GitHub 标准 Ubuntu 24.04 运行器上检查。工作流使用只读权限，不上传验收数据或缓存。
