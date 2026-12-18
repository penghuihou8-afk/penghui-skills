# Penghui Skills

Four Agent Skills for debugging AI tools, reading traces, evaluating documents and replaying alerts. Each runs on local files and produces JSON and a standalone HTML report.

[中文说明](README.zh-CN.md) · [Test cases](test_skills.py) · [Agent Skills specification](https://agentskills.io/specification)

| Skill | Question it answers | Input |
| --- | --- | --- |
| [MCP Doctor](skills/mcp-doctor/) | Which tool definitions changed before requests started failing? | JSON configs or tool lists |
| [Trace Analyzer](skills/trace-analyzer/) | Where did the time go when spans ran in parallel? | Span arrays or OTLP JSON |
| [Markdown Evaluator](skills/markdown-evaluator/) | Which documents got worse even as the pass rate rose? | Markdown files or folders |
| [Alert Simulator](skills/alert-simulator/) | How many incidents would a quieter rule miss? | CSV with optional revisions and labels |

## Try one in 30 seconds

Python 3.9+ is sufficient for MCP, traces and alerts. Clone or download the repository, then run from its root.

```sh
python3 skills/trace-analyzer/analyze.py --demo --html timeline.html
```

Open the generated file in a browser. Each folder is self-contained. To install one skill, copy its entire folder under your agent's skills directory. For example, in a Codex project copy `skills/trace-analyzer` to `.agents/skills/trace-analyzer`. Keep any existing version separate. Restart the client if needed.

> $trace-analyzer Explain the overlap in the built-in demo and show me what the timing cannot prove.

## What the examples reveal

All four examples use synthetic data. Run any analyzer with `--demo`. Use a fresh filename for each output.

| Example | Observation | Judgment |
| --- | --- | --- |
| MCP | Definitions grew from 75 to 517 bytes. A required field is missing from local properties. | Check the provider error path before blaming size. |
| Trace | The parent ran for 10 s. Two direct children ran for 7 s and 6 s with 4 s of overlap. | Their union covers 9 s, leaving 1 s outside the children. |
| Documents | 6 of 10 passed before, 8 after. Four improved and two regressed. | Review the two regressions before releasing. |
| Alerts | Requiring two consecutive drops below 80 cuts four notifications to one. | It misses one of two incidents and detects the other an hour later. |

## Use your own data

```sh
python3 skills/mcp-doctor/analyze.py new.json --before old.json --anonymous --html tools.html
python3 skills/trace-analyzer/analyze.py trace.json --anonymous --json trace-report.json
python3 skills/alert-simulator/analyze.py metric.csv --rules below:80:1,below:80:2,drop:20:1,z:3:1 --html replay.html
```

Markdown uses [markdown-it-py](https://github.com/executablebooks/markdown-it-py) to parse structure. Install it in your active Python environment for document checks and the full test suite.

```sh
python3 -m pip install 'markdown-it-py>=3,<5'
python3 skills/markdown-evaluator/analyze.py new/ --before old/ --require Summary --html review.html
python3 -B -m unittest -v
```

Each SKILL.md defines input fields, edge cases and interpretation limits. Each script accepts `--help`, prints JSON by default, and refuses to overwrite existing files. Individual input files are limited to 32 MB.

## Data handling

The scripts do not contact servers or change configurations. The agent hosting the skill may have its own data handling policy. Use sanitized examples. Reports can contain file names, operation names and timestamps. Name aliases do not guarantee anonymity. Review outputs before sharing.

## Reading list

[mcp-size](https://github.com/zororaka00/mcp-size) on tool overhead · [Widescope](https://github.com/soumendrak/widescope) on traces · [markdownlint](https://github.com/DavidAnson/markdownlint) on document rules · [alert-tuner](https://github.com/adiac-dev/alert-tuner) on alert trade-offs.
