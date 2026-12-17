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
3. 打开「历史」对照旧规则与本次失败。点「待核」查看未运行的用例。示意页面、测试结果和日期均为示例。

**状态范围**　页面通过只表示已关联用例全部通过。缺少步骤证据时，逻辑图保留未验证状态。修改验收条件、逻辑或命中监听文件后，旧结果留在历史中，当前状态提示待复测。画布只展示已有定义，不会自动从代码推断所有分支。配置见[画布数据说明](README.md#canvas-data)。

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

## 数据存储与升级

每个私有项目目录使用一个 `mitawa.sqlite3`。Python 自带 SQLite，无需启动 Docker。旧 JSON 工作区不会被读取、迁移或删除。请用新目录重新接入源项目。配置与报告可通过标准输入传递。浏览器只允许保存布局，不能修改业务规则或验收记录。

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

## 开发者检查

在源码目录执行 `python3 -B ci.py`。准备 Python 3.9+、Git 和 Node.js 20+。检查会在内存中编译 Python，运行单元测试，生成欢迎页和演示页，再检查页面里的 JavaScript 语法。普通使用无需 Node.js。测试模拟 macOS 后台管理，不会改动登录设置。

如果是可信的普通克隆，且没有自定义 Git 钩子，先确认 `.git/hooks/pre-push` 不存在，再运行 `install -m 755 hooks/pre-push .git/hooks/pre-push`。有现成钩子时请通过原有管理工具集成，避免覆盖。推送前会在临时目录检查每个待推送的分支或标签所指向的版本，并检查空白字符错误。请只对可信代码执行。本地钩子可以绕过，重新克隆后需要重新安装。

仓库公开期间，目标为 main 的 PR 和推送到 main 的变更还会在 GitHub 标准 Ubuntu 24.04 运行器上检查。工作流使用只读权限，不上传验收数据或缓存。
