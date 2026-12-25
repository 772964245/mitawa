# Mitawa

一个给产品负责人使用的 Codex Skill。你负责取舍和验收，Codex 负责调查、分工、整合和验证。可以在本机工作台里提交决策和意见、看实时进度、核对修改并验收，也可以只看离线快照。

![Mitawa 内容发布审批示例](preview.png)

## 开始使用

把 [skills/mitawa](skills/mitawa) 整个目录复制到个人的 `~/.agents/skills/`，或项目的 `.agents/skills/`。重新打开 Codex 会话后试试下面的请求。

> $mitawa 只读梳理这次需求。给我看现行流程与设计提案、需要拍板的问题和验收场景。先不要改业务代码。

> $mitawa 根据我确认的范围继续交付。把进度和验证结果更新到同一个工作台，遇到业务取舍再找我。

工作台按需求生成。选中一份文档、一张设计画面或一个验收场景，可以复制带上下文的问题交给 Codex，也可以把意见和选择汇成一份交接单。导出的文件包含用户输入，请按项目资料保管。

## 和 Superpowers 一起用

> $mitawa 用现有的 Superpowers 配合推进。需要我拍板时给我看取舍，验收时展示结果和没测到的部分。

主会话按需调用原版技能。新方案先头脑风暴并确认规格，复杂实现再拆计划，缺陷先复现定位，改代码前先跑失败测试。普通文案调整直接处理。主会话启动协作模式后，工作台「团队协作」分别展示主会话回执与检查器实测。卡住时可以停止，原始文件不变。

[协作说明与证据边界](skills/mitawa/references/superpowers.md) · 需要正在跟进的 Codex 主会话。单独启动控制台不会唤醒对话。没有 Superpowers 也可独立运行 Mitawa。

## 验收原型时看什么

> $mitawa 对照这张桌面原图做一个可点击的方案。保留原图，分别演示确认和取消。给我看同尺寸对照和窄屏结果。

在「设计预览」切换交互稿和参考图，也可宽屏查看。主会话负责查看原图和真实界面、制作离线原型、核对布局与不同操作结果。只有文案时明确显示草稿。实时服务中的受限角色不能执行原型脚本，主控识别为原型任务时会停止文字交付。

[生成、检查和嵌入交互稿](skills/mitawa/references/prototype.md) · 独立检查器将原图、原型和浏览器截图与相应版本绑定。工作台分开显示脚本实测和视觉待确认状态。业务测试与用户验收仍需单独完成。

## 为什么给每个 Agent 单独写 AGENTS.md

模型能力越强，越值得把分析方法交给模型。分工仍然需要共同约定，尤其在同一需求经历多次交接和返修时。统一输入、交付物与停止条件，换一个会话仍能追溯谁检查了什么。规则太细也有代价，简单任务变慢，角色可能只会填表，旧模板还会挡住更好的方法。

## 15 个角色如何协作

在本机控制台打开「团队协作」。选择「本次分工」查看每个角色的目标、交给谁、进度与返修轮次。「全部角色」展示本次未派的成员。右上角可以切换最近 12 个任务。

![团队协作与交接过程](team.png)

主控是一次独立的 Codex 调用。它根据当前意见、已选决策和可改资源决定哪些角色需要修改哪些目标。程序检查分工并补齐强制环节。只读问答直接由业务调查员回答。每个角色可自己选择调查和实现方法。

| 角色与独立规则 | 交接内容 | 程序限制 |
|---|---|---|
| [主控](skills/mitawa/assets/roles/lead/AGENTS.md) | 每项工作的目标、负责人和可改位置 | 不能授权新资源或跳过门禁 |
| [业务调查](skills/mitawa/assets/roles/investigate/AGENTS.md) | 现状、引用和疑点 | 引文必须能按位置找到，问答不能写入 |
| [产品设计](skills/mitawa/assets/roles/product/AGENTS.md) | 业务变化与提议流程 | 只能修改分配到的摘要、变化说明与提议路径 |
| [技术设计](skills/mitawa/assets/roles/architecture/AGENTS.md) | 接口约定与风险 | 文件修改前必须交付完整约定 |
| [UI/UX 设计](skills/mitawa/assets/roles/ux/AGENTS.md) | 画面、状态文案、入口 | 只允许指定设计文本 |
| [验收设计](skills/mitawa/assets/roles/plan/AGENTS.md) | 反例和边界 | 必测编号逐一对应 |
| [后端开发](skills/mitawa/assets/roles/backend/AGENTS.md) | 服务逻辑与接口候选 | 限后端目标 |
| [Web 开发](skills/mitawa/assets/roles/web/AGENTS.md) | 桌面端候选 | 限 Web 目标 |
| [H5 开发](skills/mitawa/assets/roles/h5/AGENTS.md) | 移动网页候选 | 限 H5 目标 |
| [iOS 开发](skills/mitawa/assets/roles/ios/AGENTS.md) | 原生端候选 | 限 iOS 目标 |
| [集成](skills/mitawa/assets/roles/integration/AGENTS.md) | 核对跨端契约和组合差异 | 参与方必须齐全，版本必须匹配 |
| [测试](skills/mitawa/assets/roles/testing/AGENTS.md) | 核对实际报告和未测范围 | 无权生成检查器结果，报告编号必须一致 |
| [独立复核](skills/mitawa/assets/roles/review/AGENTS.md) | 对照原始需求检查候选 | 版本必须一致，不能直接修改 |
| [项目知识](skills/mitawa/assets/roles/knowledge/AGENTS.md) | 维护已有项目文档与决定 | 限指定文档字段 |
| [变更巡检](skills/mitawa/assets/roles/patrol/AGENTS.md) | 标记可能相关的本地提交 | 只能引用显式配置仓库的提交 |

单改按钮可由主控派 UI/UX 设计员。勾选协作时，调查与验收设计先行，再由测试和复核把关。多角色写入或任一开发角色参与时，增加集成检查。当前按依赖串行调度，每个角色使用新的 Codex 进程，实际调用数随分工和返修次数变化。返修重新生成全部相关交付物，最多两轮。

[调度策略](skills/mitawa/scripts/dispatch.py) 决定依赖与权限，[角色校验](skills/mitawa/scripts/roles.py) 拒绝不合规回执，[主控程序](skills/mitawa/scripts/harness.py) 负责组合候选、调用可信检查器和绑定验收版本。文件映射和可选本地 Git 巡检见[接入说明](skills/mitawa/references/live.md)。

这些检查能发现引文不存在、交接不全或版本串用。引文是否支持结论、业务关系是否遗漏，仍要依靠独立判断和真实用例。角色文件无法限制绕开 Mitawa 的直接提交。[GitHub CI](.github/workflows/ci.yml) 在 PR 和 main 推送时运行本地同一套检查。强制合并门禁还需仓库启用必需检查。

## 双向工作台

在 macOS 或 Linux 的仓库根目录，使用 Python 3.9+ 和已登录的 Codex CLI。启动本身不会调用模型。

```sh
python3 skills/mitawa/scripts/live.py skills/mitawa/assets/example.json --state "$HOME/.mitawa/content" --check skills/mitawa/scripts/example_check.py --open
```

1. 打开「设计预览」，选择「初审完成」。点击「反馈这个画面」，输入「把查看终审改成查看审批进度」，保存修改意见。在「方案决策」里选择手动发布。
2. 点击「提交执行」。主控先选人，协作模式调查现状、设计反例，再由专业角色提交候选，本地程序检查范围与文档规则，最后由新会话独立复核。运行记录每秒更新。未配置项目检查器时，业务用例保持待验证。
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
