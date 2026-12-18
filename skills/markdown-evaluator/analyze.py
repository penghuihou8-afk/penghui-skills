#!/usr/bin/env python3
"""Standalone local analyzer. Run with --demo to see a synthetic example."""

import argparse
import csv
import html
import json
import math
import re
from collections import Counter
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    p = Path(path)
    check(p.is_file() and p.stat().st_size <= 32_000_000, "Expected a file up to 32 MB")
    return p.read_text(encoding="utf-8-sig")


def load(path):
    return json.loads(
        read(path), parse_constant=lambda s: check(False, "Nonfinite JSON number")
    )


def number(value):
    check(not isinstance(value, bool), "Expected a number")
    n = float(value)
    check(math.isfinite(n), "Expected a finite number")
    return n


def esc(value):
    return html.escape(str(value), quote=True)


def table(title, headers, rows):
    cells = "".join("<th>" + esc(x) + "</th>" for x in headers)
    data = "".join(
        "<tr>" + "".join("<td>" + esc(x) + "</td>" for x in row) + "</tr>"
        for row in rows
    )
    return f'<h2>{esc(title)}</h2><div class="grid"><table><thead><tr>{cells}</tr></thead><tbody>{data}</tbody></table></div>'


def plot(label, start, length, kind=""):
    return f'<div class="row"><span>{esc(label)}</span><div class="track"><i class="{kind}" style="margin-left:{start:.4f}%;width:{length:.4f}%"></i></div></div>'


def report(title, demo, metrics, caption, content):
    cards = "".join(
        f"<div>{esc(k)}<strong>{esc(v)}</strong></div>" for k, v in metrics.items()
    )
    status = "SYNTHETIC EXAMPLE" if demo else "LOCAL ANALYSIS"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>{esc(title)}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f8;color:#142832;font:15px/1.6 system-ui,sans-serif}}
main{{max-width:1050px;margin:auto;padding:5vw 4vw}}header{{color:#077363;font:600 12px monospace;letter-spacing:.09em}}
h1{{font-size:clamp(30px,5vw,48px);letter-spacing:-.05em;margin:10px 0 24px;line-height:1.1}}
h2{{font-size:19px;letter-spacing:-.03em;margin:30px 0 10px}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px}}
section div,.grid,article{{background:white;border:1px solid #dce4e6;border-radius:12px}}section div{{padding:16px;font-size:13px;color:#526870}}
strong{{display:block;font:600 25px/1.6 ui-monospace,monospace;color:#142832}}p{{color:#47616f;max-width:80ch}}
.grid{{overflow:auto;max-height:520px}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
td,th{{text-align:left;padding:11px 14px;border-bottom:1px solid #e9eef1;vertical-align:top;overflow-wrap:anywhere;min-width:75px}}
th{{position:sticky;top:0;background:#e7f0ef;font-size:12px;color:#33585c}}tr:hover{{background:#f1fbfa}}
article{{padding:16px}}.row{{display:grid;grid-template-columns:30% 1fr;gap:12px;align-items:center;font:13px/1.65 monospace;margin:7px 0;overflow-wrap:anywhere}}
.track{{background:#edf1f4;border-radius:3px}}i{{background:#078c79;display:block;border-radius:3px;height:13px}}i.bad{{background:#df7042}}i.alt{{background:#526ac7}}
summary{{cursor:pointer;color:#026959;font-weight:600}}details{{margin:14px 0}}footer{{margin-top:32px;color:#607982;font-size:12px}}
@media print{{.grid{{max-height:none;overflow:visible}}tr{{break-inside:avoid}}}}
</style><main><header>PENGHUI SKILLS &nbsp; / &nbsp; {status}</header><h1>{esc(title)}</h1>
<section>{cards}</section><p>{esc(caption)}</p>{content}<footer>Generated locally · Review names and file paths before sharing.</footer></main></html>"""


def configure(p):
    p.add_argument("--before", help="Earlier file or directory")
    p.add_argument(
        "--require", action="append", default=[], help="Required heading, repeatable"
    )
    p.add_argument(
        "--ignore", action="append", default=[], help="Suppress rule ID, repeatable"
    )


RULES = {
    "heading-jump": "Insert intermediate levels or lower the heading level.",
    "missing-section": "Add a required heading, or check the document profile.",
    "empty-link": "Supply a nonempty destination.",
    "table-width": "Match the header column count. Escape literal pipes.",
    "open-fence": "Close the block with the same delimiter and sufficient length.",
    "empty": "Provide a nonempty document.",
}


def sample():
    good = "# Report\n\n## Summary\n\nAll done.\n"
    bad = [
        "# Report\n\n### Summary\n",
        "# Report\n\n## Summary\n\n[Source]()",
        "# Report\n\n## Summary\n\n~~~py\nprint(1)",
        "# Report\n\n## Summary\n\nA | B\n---|---\nx|y|z",
    ]
    names = [f"task-{n:02d}.md" for n in range(1, 11)]
    return dict(zip(names, [good] * 6 + bad)), dict(zip(names, bad[:2] + [good] * 8))


def documents(path):
    root = Path(path)
    if root.is_file():
        return {"document": read(path)}
    check(root.is_dir(), "Choose a Markdown file or directory")
    docs = {}
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root)
        if f.is_symlink() or any(p.startswith(".") for p in rel.parts):
            continue
        if f.is_file() and f.suffix.lower() in (".md", ".markdown"):
            check(f.resolve().is_relative_to(root.resolve()), "Outside input directory")
            docs[rel.as_posix()] = read(f)
    check(docs, "No Markdown files found")
    return docs


def lint(text, required, ignore):
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        raise ValueError("Install markdown-it-py >=3,<5 in a Python environment")
    tokens = MarkdownIt("commonmark").enable("table").parse(text)
    lines, headings, issues, last = text.splitlines(), set(), [], 0

    def flag(rule, line):
        if rule not in ignore:
            issues.append(dict(rule=rule, line=line, fix=RULES[rule]))

    if not text.strip():
        flag("empty", None)
    for i, tok in enumerate(tokens):
        line = tok.map[0] + 1 if tok.map else None
        if tok.type == "heading_open":
            level = int(tok.tag[1:])
            if level > last + 1:
                flag("heading-jump", line)
            last = level
            headings.add(tokens[i + 1].content.strip().casefold())
        if tok.type == "inline":
            for child in tok.children or []:
                if (child.type == "link_open" and not child.attrGet("href")) or (
                    child.type == "image" and not child.attrGet("src")
                ):
                    flag("empty-link", line)
        if tok.type == "fence":
            tail = lines[tok.map[1] - 1].strip()
            if tok.map[1] - tok.map[0] < 2 or not re.fullmatch(
                r"(?:>\s*)*"
                + re.escape(tok.markup[0])
                + "{"
                + str(len(tok.markup))
                + ",}",
                tail,
            ):
                flag("open-fence", line)
        if tok.type == "table_open":
            from markdown_it.rules_block.table import escapedSplit

            def width(s):
                cols = escapedSplit(s.strip())
                return len(cols) - (cols[0] == "") - (cols[-1] == "")

            start, end = tok.map
            for j in range(start + 2, end):
                if width(lines[j]) != width(lines[start]):
                    flag("table-width", j + 1)
    for heading in required:
        if heading.strip().casefold() not in headings:
            flag("missing-section", None)
            if "missing-section" not in ignore:
                issues[-1]["section"] = heading
    return issues


def run(a):
    check(not set(a.ignore) - RULES.keys(), "Unknown rule ID")
    if a.demo:
        check(not a.before, "Run demo without --before")
        before, current = sample()
    else:
        before = documents(a.before) if a.before else {}
        current = documents(a.input)
        if a.before:
            check(
                Path(a.before).is_file() == Path(a.input).is_file(),
                "Compare like inputs",
            )
    issues = {k: lint(v, a.require, a.ignore) for k, v in current.items()}
    old = {k: lint(v, a.require, a.ignore) for k, v in before.items()}
    paired = sorted(issues.keys() & old.keys())
    states = {
        k: ("failed" if issues[k] else "passed")
        if not old
        else "new"
        if k not in old
        else ("persistent" if issues[k] else "fixed")
        if old[k]
        else ("regressed" if issues[k] else "stable")
        for k in issues
    }
    states.update({k: "missing" for k in old.keys() - issues.keys()})
    counts = Counter(states.values())
    rules = Counter(x["rule"] for v in issues.values() for x in v)
    after = sum(not issues[k] for k in paired)
    prior = sum(not old[k] for k in paired)
    result = dict(
        counts=dict(counts),
        paired=len(paired),
        before_passed=prior,
        after_passed=after,
        delta_pp=round(100 * (after - prior) / len(paired), 2) if paired else None,
        rule_hits=dict(rules),
        states=states,
        current=issues,
        baseline=old,
        required=a.require,
        ignored=a.ignore,
    )
    metrics = {
        "Documents": len(issues),
        "Passed": sum(not v for v in issues.values()),
        "Flags": sum(rules.values()),
    }
    if old:
        metrics = {
            "Paired": len(paired),
            "Passes": f"{prior} → {after}" if paired else "—",
            "Regressed": counts["regressed"],
            "Fixed": counts["fixed"],
            "Unpaired": counts["missing"] + counts["new"],
        }
    body = "<h2>Current findings · by rule</h2><article>"
    for rule, hits in rules.most_common():
        body += plot(
            rule + " · " + str(hits), 0, 100 * hits / max(rules.values()), "bad"
        )
    body += "</article>"

    def summary(group, key):
        if key not in group:
            return "—"
        return (
            ", ".join(x["rule"] + " @ " + str(x["line"] or "doc") for x in group[key])
            or "pass"
        )

    order = sorted(states, key=lambda k: (states[k] != "regressed", k))
    body += table(
        "Document transitions",
        ["File", "State", "Before", "After"],
        [(k, states[k], summary(old, k), summary(issues, k)) for k in order],
    )
    body += table("Fixes", ["Rule", "Action"], [(r, RULES[r]) for r in rules])
    return result, report(
        "Markdown evaluation",
        a.demo,
        metrics,
        "Structural checks only. Paths align paired files. Missing and new files are excluded from paired pass counts. Locations identify the containing block.",
        body,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", help="Local input path")
    p.add_argument("--demo", action="store_true", help="Use built-in synthetic data")
    p.add_argument("--html", help="Create a new, offline HTML report")
    p.add_argument(
        "--json", help="Create a new JSON report instead of printing to stdout"
    )
    configure(p)
    a = p.parse_args()
    try:
        check(bool(a.input) != a.demo, "Supply either an input path or --demo")
        result, page = run(a)
        out = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        files = [
            (Path(path), data) for path, data in [(a.html, page), (a.json, out)] if path
        ]
        check(
            len({path.resolve() for path, _ in files}) == len(files),
            "Choose distinct output files",
        )
        check(
            all(path.parent.is_dir() and not path.exists() for path, _ in files),
            "Output needs an existing folder and a new filename",
        )
        for path, data in files:
            with path.open("x", encoding="utf-8") as f:
                f.write(data)
        if not a.json:
            print(out, end="")
    except (
        KeyError,
        IndexError,
        AttributeError,
        ValueError,
        TypeError,
        OSError,
        OverflowError,
        RecursionError,
        csv.Error,
    ) as err:
        p.error(str(err))


if __name__ == "__main__":
    main()
