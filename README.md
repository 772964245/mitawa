# Mitawa

一个给产品负责人使用的 Codex Skill。你负责取舍和验收，Codex 负责调查、分工、整合和验证。可以在本机工作台里提交决策和意见、看实时进度、核对修改并验收，也可以只看离线快照。

![Mitawa 内容发布审批示例](preview.png)

## 开始使用

把 [skills/mitawa](skills/mitawa) 整个目录复制到个人的 `~/.agents/skills/`，或项目的 `.agents/skills/`。重新打开 Codex 会话后试试下面的请求。

> $mitawa 只读梳理这次需求。给我看现行流程与设计提案、需要拍板的问题和验收场景。先不要改业务代码。

> $mitawa 根据我确认的范围继续交付。把进度和验证结果更新到同一个工作台，遇到业务取舍再找我。

工作台按需求生成。选中一份文档、一张设计画面或一个验收场景，可以复制带上下文的问题交给 Codex，也可以把意见和选择汇成一份交接单。导出的文件包含用户输入，请按项目资料保管。

## 双向工作台

在 macOS 或 Linux 的仓库根目录，使用 Python 3.9+ 和已登录的 Codex CLI。启动本身不会调用模型。

```sh
python3 skills/mitawa/scripts/live.py skills/mitawa/assets/example.json --state "$HOME/.mitawa/content" --check skills/mitawa/scripts/example_check.py --open
```

1. 打开「设计预览」，选择「初审完成」。点击「反馈这个画面」，输入「把查看终审改成查看审批进度」，保存修改意见。在「方案决策」里选择手动发布。
2. 点击「提交执行」。执行者提交候选，本地程序检查范围与文档规则，再由新会话独立复核。运行记录每秒更新。未配置项目检查器时，业务用例保持待验证。
3. 查看「验收候选」中的前后对照，确认或继续修改。也可在任意页面点「请 AI 分析」只读追问。修改、复核和追问均使用本机 Codex 登录并消耗额度。

| 入口 | 作用 |
|---|---|
| [仓库规则](AGENTS.md) · [运行 Agent 规则](skills/mitawa/assets/AGENTS.md) | 区分维护者、执行者、分析员和复核者 |
| [本地 CI](ci.py) | 在根目录运行 `python3 ci.py`，无需模型和网络 |
| [任务 Harness](skills/mitawa/scripts/harness.py) | 限制改动范围、核对用例、处理基线变化、最多两轮自动返修 |
| [本地服务](skills/mitawa/scripts/live.py) · [Codex 执行](skills/mitawa/scripts/worker.py) | 接收任务，运行本地 CLI，保留进度与候选 |
| [接入项目检查器](skills/mitawa/references/live.md) | 指定文本文件，绑定可信检查器，核验项目证据 |

示例检查器仅验证文档约束。提交后会向 Codex 发送项目文字、意见和已选文件，使用前确认资料可以发送。状态目录包含本地入口与项目资料，请勿分享。按 Ctrl+C 结束服务。

## 离线体验

下载仓库后，在根目录执行以下命令，双击生成的 `workspace.html`。只需 Python 3.9 或更高版本，无需额外依赖。

```sh
python3 skills/mitawa/scripts/render.py skills/mitawa/assets/example.json workspace.html
```

[项目样例](skills/mitawa/assets/example.json) 展示了最小数据结构。把真实资料和生成的工作台放在本地独立目录。工作台不会联网，浏览器内的意见按项目、标题和版本隔离。重新生成并刷新页面可查看进展。更换版本或浏览器前请导出交接单。

## 验证返修流程

```sh
python3 skills/mitawa/scripts/demo.py repair
python3 ci.py
```

第一条命令在临时目录打印任务记录路径。将 `--task 记录文件路径` 追加到生成命令，即可在验收中心查看演示回放。把 `repair` 换为 `drift`、`scope`、`stuck` 或 `missing`，可分别模拟基线变化、越界改动、连续失败和证据缺失。阻断时返回非零退出码。

## 能力边界

- 双向服务通过独立的 Codex CLI 会话运行，不会接管已有聊天。默认生成文档、提议流程与设计文案的本地候选。在线状态和项目计划快照分别展示。
- 选定文件的修改只保存在本地候选中。人工验收写入状态目录的 accepted.json。不会自动写回原文件、提交或发布。
- 真实业务验证依赖可信的项目检查器。服务只跟踪明确配置的基线，不监控全部仓库。分支保护由远端负责。
- 单独打开静态 HTML 不会发送数据或执行任务。离线返修演示使用固定输入。

图标来自 [Lucide](https://lucide.dev/)，许可正文随模板与生成页面保留。
