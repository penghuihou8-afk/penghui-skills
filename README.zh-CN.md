# Penghui Skills · 数据产品工具箱

四个可独立使用的 Agent Skill。每个目录都有执行说明和 Python 脚本，支持导出 JSON 和离线 HTML 报告。演示数据由脚本生成。

[English](README.md) · [自动化测试](test_skills.py)

## 先跑一个例子

下载仓库后，在根目录执行下面的命令。MCP、Trace 和报警只需 Python 3.9 或更高版本。

```sh
python3 skills/trace-analyzer/analyze.py --demo --html timeline.html
```

在浏览器中打开 timeline.html。父任务耗时 10 秒，两个子任务分别运行 7 秒和 6 秒，重叠 4 秒。合并区间后覆盖了 9 秒，父任务剩下 1 秒没有被子任务覆盖。这 1 秒可能含等待时间。

## 用 Agent 调用

把需要的整个目录复制到客户端的技能目录。例如在 Codex 项目里，将 skills/mcp-doctor 复制到 .agents/skills/mcp-doctor，保留已有版本。需要时重新打开客户端。

| 试试这样问 | 你会得到什么 |
| --- | --- |
| [mcp-doctor](skills/mcp-doctor/) 帮我比较两份脱敏工具清单，看看哪些改动可能与 400 有关 | 新增、移除、变更、定义大小、结构疑点和下一步分组实验 |
| [trace-analyzer](skills/trace-analyzer/) 解释这条调用链哪些环节在并行 | 时间线、自身耗时、重复覆盖、显式重试和报错 |
| [markdown-evaluator](skills/markdown-evaluator/) 对比两批周报，找出新版退步的文档 | 按相对路径配对的结果、规则编号、位置和修复建议 |
| [alert-simulator](skills/alert-simulator/) 如果连续两次下降才报警，会漏掉什么 | 触发点、实际通知、漏报、发现延迟和数据缺失提示 |

## 复现示例

每条命令请使用新的输出文件名。文档检查依赖 markdown-it-py，建议在项目虚拟环境中安装。

```sh
python3 skills/mcp-doctor/analyze.py --demo --anonymous --html mcp.html
python3 skills/alert-simulator/analyze.py --demo --html alerts.html
python3 -m pip install 'markdown-it-py>=3,<5'
python3 skills/markdown-evaluator/analyze.py --demo --html docs.html
python3 -B -m unittest -v
```

- MCP 示例中清单从 75 增至 517 字节，同时存在字段定义疑点。仅凭大小无法断定失败原因。
- 文档示例中，10 篇报告有 4 篇修复、2 篇退步。总通过率从 60% 升到 80%，仍需检查退步样本。
- 报警示例中，连续两次低于 80 才触发，通知从 4 次降到 1 次，但漏掉 1 起事件，另一起晚发现 1 小时。

## 换成自己的数据

各目录的 SKILL.md 给出了字段定义和指标口径。脚本支持 --help 和 --json，单文件上限 32 MB。配置文件只做静态检查，不能证明实际发送了哪些工具。文档评测只检查结构。报警数据没有完整标签时不计算准确性指标。

脚本不发起网络请求，也不修改客户端配置。使用托管 Agent 前请先确认数据处理方式。分享报告前检查文件名、操作名和时间戳。别名只能减少直接暴露的信息。
