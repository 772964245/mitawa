# Mitawa

一个给产品负责人使用的 Codex Skill。你负责取舍和验收，Codex 负责调查、分工、整合和验证。交付结果集中在一张离线工作台里。

![Mitawa 内容发布审批示例](preview.png)

## 开始使用

把 [skills/mitawa](skills/mitawa) 整个目录复制到个人的 `~/.agents/skills/`，或项目的 `.agents/skills/`。重新打开 Codex 会话后试试下面的请求。

> $mitawa 只读梳理这次需求。给我看现行流程与设计提案、需要拍板的问题和验收场景。先不要改业务代码。

> $mitawa 根据我确认的范围继续交付。把进度和验证结果更新到同一个工作台，遇到业务取舍再找我。

工作台按需求生成。选中一份文档、一张设计画面或一个验收场景，可以复制带上下文的问题交给 Codex，也可以把意见和选择汇成一份交接单。导出的文件包含用户输入，请按项目资料保管。

## 离线体验

下载仓库后，在根目录执行以下命令，双击生成的 `workspace.html`。只需 Python 3.9 或更高版本，无需额外依赖。

```sh
python3 skills/mitawa/scripts/render.py skills/mitawa/assets/example.json workspace.html
```

[项目样例](skills/mitawa/assets/example.json) 展示了最小数据结构。把真实资料和生成的工作台放在本地独立目录。工作台不会联网，浏览器内的意见按项目、标题和版本隔离。重新生成并刷新页面可查看进展。更换版本或浏览器前请导出交接单。

## 验证返修流程

```sh
python3 skills/mitawa/scripts/demo.py repair
python3 -m unittest discover -s tests
```

第一条命令在临时目录打印任务记录路径。将 `--task 记录文件路径` 追加到生成命令，即可在验收中心查看演示回放。把 `repair` 换为 `drift`、`scope`、`stuck` 或 `missing`，可分别模拟基线变化、越界改动、连续失败和证据缺失。阻断时返回非零退出码。

## 能力边界

- Skill 指导 Codex 在当前授权内组织工作。子 Agent 的可用性取决于会话环境。
- 控制台是离线快照。意见需交给 Codex 处理，页面本身不会调用模型、持续监听仓库或触发发布。
- 演示程序用固定输入模拟执行者。真实项目需要接入自己的 CI、权限隔离和合并检查。项目内的决策记录不构成发布授权。

图标来自 [Lucide](https://lucide.dev/)，许可正文随模板与生成页面保留。
