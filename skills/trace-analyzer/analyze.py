#!/usr/bin/env python3
"""Standalone local analyzer. Run with --demo to see a synthetic example."""

import argparse
import csv
import html
import json
import math
from collections import defaultdict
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
    p.add_argument("--before", help="Compare against a baseline trace")
    p.add_argument(
        "--anonymous", action="store_true", help="Use local aliases for span names"
    )


def sample():
    return [
        dict(id=i, parentId=parent, name=name, startMs=s, endMs=e, status=status)
        for i, parent, name, s, e, status in [
            ("r", None, "Plan", 0, 10000, "ok"),
            ("a", "r", "Find documents", 0, 7000, "ok"),
            ("b", "r", "Call model", 3000, 9000, "ok"),
            ("c", "a", "Read", 200, 1400, "error"),
            ("d", "a", "Read", 1700, 6300, "ok"),
        ]
    ]


def normalize(data):
    if isinstance(data, dict) and "resourceSpans" in data:
        spans, traces = [], set()
        for resource in data["resourceSpans"]:
            for scope in resource["scopeSpans"]:
                for x in scope["spans"]:
                    traces.add(x["traceId"])
                    error = x.get("status", {}).get("code") in (
                        2,
                        "2",
                        "STATUS_CODE_ERROR",
                    )
                    spans.append(
                        dict(
                            id=x["spanId"],
                            parentId=x.get("parentSpanId"),
                            name=x["name"],
                            startMs=int(x["startTimeUnixNano"]) / 1e6,
                            endMs=int(x["endTimeUnixNano"]) / 1e6,
                            status="error" if error else "other",
                        )
                    )
        check(len(traces) == 1, "Export a single trace at a time")
        return spans
    return data.get("spans") if isinstance(data, dict) else data


def analyze(data, labels=None):
    spans = normalize(data)
    check(isinstance(spans, list) and spans, "Expected nonempty spans array")
    children, index = defaultdict(list), {}
    for i, x in enumerate(spans):
        check(isinstance(x, dict), f"Invalid span {i}")
        key, parent = x.get("id"), x.get("parentId")
        check(
            isinstance(key, str) and key and key not in index,
            f"Missing or duplicate ID at {i}",
        )
        if parent == "":
            parent = None
        check(parent is None or isinstance(parent, str), "Expected string parent ID")
        start, end = number(x.get("startMs")), number(x.get("endMs"))
        check(start <= end, f"Negative duration at {i}")
        name = str(x.get("name") or key)
        if labels is not None:
            name = labels.setdefault(name, f"op-{len(labels) + 1}")
        index[key] = (name, start, end, str(x.get("status", "unknown")).lower())
        children[parent].append(key)
    check(all(k is None or k in index for k in children), "Missing parent span")
    origin = min(v[1] for v in index.values())
    duration = max(v[2] for v in index.values()) - origin
    stack, rows, warnings = [], [], []

    def push(k, depth):
        stack.extend(
            (child, depth)
            for child in sorted(children[k], key=lambda c: index[c][1], reverse=True)
        )

    push(None, 0)
    if len(children[None]) > 1:
        warnings.append("Multiple roots. Wall time includes gaps.")
    while stack:
        key, depth = stack.pop()
        name, start, end, status = index[key]
        spans_here = sorted((index[c][1], index[c][2]) for c in children[key])
        cursor, covered, summed = start, 0, 0
        for s, e in spans_here:
            if s < start or e > end:
                warnings.append(
                    f"{name} has a child outside its interval. Coverage clipped."
                )
            s, e = max(s, start), min(e, end)
            if e > s:
                summed += e - s
                covered += max(0, e - max(cursor, s))
                cursor = max(cursor, e)
        rows.append(
            dict(
                name=name,
                depth=depth,
                offset=round(start - origin, 4),
                ms=round(end - start, 4),
                self_ms=round(max(0, end - start - covered), 4),
                child_union_ms=round(covered, 4),
                repeated_ms=round(summed - covered, 4),
                status=status,
            )
        )
        push(key, depth + 1)
    check(len(rows) == len(index), "Cycle in parent references")
    token_keys = ["inputTokens", "outputTokens"]
    token_totals = {}
    for key in token_keys:
        given = [x[key] for x in spans if key in x]
        check(
            all(type(v) is int and v >= 0 for v in given),
            "Token counts must be nonnegative integers",
        )
        if given:
            token_totals[key] = {"reported": sum(given), "spans": len(given)}
    retries = [x for x in spans if x.get("retryOf") is not None]
    check(
        all(x["retryOf"] in index and x["retryOf"] != x["id"] for x in retries),
        "Invalid retry reference",
    )
    return dict(
        reported_tokens=token_totals,
        explicit_retries=len(retries),
        wall_ms=round(duration, 4),
        summed_ms=round(sum(r["ms"] for r in rows), 4),
        errors=sum(r["status"] in ("failed", "error", "failure") for r in rows),
        spans=rows,
        warnings=warnings,
    )


def run(a):
    labels = {} if a.anonymous else None
    result = analyze(sample() if a.demo else load(a.input), labels)
    rows, wall = result["spans"], result["wall_ms"]
    if a.before:
        base = analyze(load(a.before), labels)
        result["baseline_wall_ms"] = base["wall_ms"]
        result["delta_ms"] = round(wall - base["wall_ms"], 4)
        result["baseline_warnings"] = base["warnings"]
    body = "<h2>Timeline · milliseconds</h2><article>"
    for r in rows[:300]:
        kind = (
            "bad"
            if r["status"] in ("error", "failed", "failure")
            else "alt"
            if r["depth"] == 0
            else ""
        )
        body += plot(
            "· " * min(8, r["depth"]) + r["name"] + "  " + str(r["ms"]),
            100 * r["offset"] / (wall or 1),
            100 * r["ms"] / (wall or 1),
            kind,
        )
    body += "</article>"
    if len(rows) > 300:
        body += "<p>First 300 spans shown. Full ordered tree in JSON.</p>"
    if result["warnings"]:
        body += table("Caveats", ["Observation"], [[s] for s in result["warnings"]])
    body += table(
        "Largest self times",
        ["Operation", "Total ms", "Self ms", "Child union", "Repeated ms", "Status"],
        [
            (
                r["name"],
                r["ms"],
                r["self_ms"],
                r["child_union_ms"],
                r["repeated_ms"],
                r["status"],
            )
            for r in sorted(rows, key=lambda r: -r["self_ms"])[:40]
        ],
    )
    metrics = {
        "Wall ms": wall,
        "Sum ms": result["summed_ms"],
        "Spans": len(rows),
        "Errors": result["errors"],
    }
    if result["reported_tokens"]:
        body += table(
            "Reported counters · verify parent rollups",
            ["Metric", "Sum", "Reporting spans"],
            [
                (key, v["reported"], v["spans"])
                for key, v in result["reported_tokens"].items()
            ],
        )
    if a.before:
        metrics["Δ wall ms"] = result["delta_ms"]
    return result, report(
        "Trace analyzer",
        a.demo,
        metrics,
        "Self time excludes the union of direct child intervals. It includes uninstrumented waits. Orange marks reported errors.",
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
