#!/usr/bin/env python3
"""Standalone local analyzer. Run with --demo to see a synthetic example."""

import argparse
import csv
import html
import json
import math
from collections import Counter, defaultdict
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
    p.add_argument("--before", help="Baseline list or JSON request")
    p.add_argument(
        "--anonymous",
        action="store_true",
        help="Replace tool/server names with local aliases",
    )
    p.add_argument(
        "--status", type=int, help="Observed HTTP status for current request"
    )
    p.add_argument("--before-status", type=int)


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def sample():
    base = [
        {"name": "mcp__notes__find", "description": "Search notes"},
        {"name": "clock"},
    ]
    now = [dict(base[0], description="Find notes by phrase and optional creation date")]
    for name in ["list", "read", "update", "export"]:
        schema = {"type": "object", "properties": {"id": {"type": "string"}}}
        if name == "update":
            schema["required"] = ["item"]
        now.append({"name": "mcp__library__" + name, "inputSchema": schema})
    return base, now


def inspect(data, alias):
    check(
        isinstance(data, (list, dict)),
        "Expected array, tools, result.tools or mcpServers",
    )
    cfg = []
    if isinstance(data, dict):
        servers = data.get("mcpServers", data.get("servers", {}))
        check(isinstance(servers, dict), "Invalid server map")
        for key, val in servers.items():
            check(isinstance(val, dict), "Expected server objects")
            warnings = []
            if not any(
                isinstance(val.get(k), str) and val[k].strip()
                for k in ("command", "url", "httpUrl")
            ):
                warnings.append("Missing command or URL")
            if "args" in val and not isinstance(val["args"], list):
                warnings.append("args must be a list")
            if "env" in val and not isinstance(val["env"], dict):
                warnings.append("env must be an object")
            cfg.append(
                {
                    "server": alias("server", key),
                    "disabled": val.get("disabled") is True,
                    "issues": warnings,
                }
            )
        inner = data if "tools" in data else data.get("result", data)
        if not (isinstance(inner, dict) and "tools" in inner):
            check(
                "mcpServers" in data or "servers" in data, "No tools list or server map"
            )
            return {
                "count": None,
                "bytes": None,
                "servers": cfg,
                "groups": [],
                "issues": [],
            }, {}
        data = inner["tools"]
    check(isinstance(data, list), "tools must be an array")
    tools, issues, sizes, counts = {}, [], Counter(), Counter()
    for i, raw in enumerate(data):
        check(isinstance(raw, dict), f"Item {i} must be an object")
        obj = raw.get("function", raw)
        check(isinstance(obj, dict), f"Invalid function at index {i}")
        name = obj.get("name")
        if not isinstance(name, str) or not name.strip():
            issues.append(f"#{i} missing name")
            continue
        parts = name.split("__", 2)
        server = raw.get("server") or (
            parts[1] if len(parts) == 3 and parts[0] == "mcp" else ""
        )
        check(isinstance(server, str), f"Invalid server at index {i}")
        group = alias("server", server) if server else "(ungrouped)"
        label = alias("tool", name)
        if label in tools:
            issues.append(f"#{i} duplicate name {label}")
        size = len(canonical(raw))
        counts[group] += 1
        sizes[group] += size
        tools[label] = (group, size, raw)
        schema = next(
            (obj[k] for k in ("parameters", "inputSchema", "input_schema") if k in obj),
            {},
        )
        if not isinstance(schema, dict) or schema.get("type", "object") != "object":
            issues.append(f"{label} review root schema type")
            continue
        props, req = schema.get("properties", {}), schema.get("required", [])
        if (
            not isinstance(props, dict)
            or not isinstance(req, list)
            or not all(isinstance(x, str) for x in req)
        ):
            issues.append(f"{label} malformed properties or required")
        elif set(req) - props.keys():
            issues.append(
                f"{label} required fields absent from local properties (check references)"
            )
    groups = [
        {"server": g, "count": counts[g], "item_bytes": n}
        for g, n in sizes.most_common()
    ]
    return {
        "count": len(data),
        "bytes": len(canonical(data)),
        "servers": cfg,
        "groups": groups,
        "issues": issues,
    }, tools


def run(a):
    labels = defaultdict(dict)

    def alias(kind, key):
        if not a.anonymous:
            return key
        return labels[kind].setdefault(key, f"{kind}-{len(labels[kind]) + 1}")

    if a.demo:
        check(not a.before, "Run demo without --before")
        old, new = sample()
        a.before_status, a.status = 200, 400
    else:
        old, new = load(a.before) if a.before else None, load(a.input)
        check(not a.before or old is not None, "Invalid baseline")
    before, left = inspect(old, alias) if old is not None else (None, {})
    now, right = inspect(new, alias)
    comparable = before is not None and all(
        x["count"] is not None and not any(s.startswith("#") for s in x["issues"])
        for x in [before, now]
    )
    changes = []
    if comparable:
        for k in sorted(left.keys() | right.keys()):
            x, y = left.get(k), right.get(k)
            if x and y and canonical(x[2]) == canonical(y[2]):
                continue
            state = "added" if not x else "removed" if not y else "modified"
            changes.append(
                {
                    "tool": k,
                    "status": state,
                    "delta_bytes": (y[1] if y else 0) - (x[1] if x else 0),
                }
            )
    steps = []
    if a.status in (401, 403):
        steps.append(
            "Check endpoint and credential scope locally before changing any tools. Never share tokens."
        )
    if a.status == 429:
        steps.append(
            "Check quota and backoff first. Do not repeatedly retry a rate-limited request."
        )
    if now["count"] is None:
        steps.append(
            "Configuration alone cannot establish which tools were sent. Obtain a sanitized tools snapshot."
        )
    elif now["issues"]:
        steps.append(
            "Review flagged definitions with the provider error path. Fix missing or duplicate names before comparison."
        )
    if before and not comparable:
        steps.append(
            "Diff withheld. Provide two complete lists with unique nonempty names."
        )
    candidates = [c["tool"] for c in changes if c["status"] != "removed"]
    if not comparable:
        candidates = sorted(right)
    steps.extend(
        [
            "Repeat baseline and current under identical model, prompt and client settings.",
            "Test each half of candidate changes on the same baseline, then both together. Include removed tools as a separate control.",
            "If only the combination fails, vary description length at fixed count, then count at similar byte size. Check interactions.",
        ]
    )
    mid = (len(candidates) + 1) // 2
    ranking = sorted(
        [{"tool": k, "server": v[0], "bytes": v[1]} for k, v in right.items()],
        key=lambda r: -r["bytes"],
    )
    result = dict(
        before=before,
        current=now,
        before_status=a.before_status,
        status=a.status,
        comparable=comparable,
        changes=changes,
        unique_names_ranked=ranking,
        groups_to_test=[candidates[:mid], candidates[mid:]],
        next_steps=steps,
    )
    parts = "<h2>Bytes by server</h2><article>"
    for g in now["groups"]:
        parts += plot(
            g["server"] + " · " + str(g["item_bytes"]),
            0,
            100 * g["item_bytes"] / now["bytes"],
        )
    parts += "</article>"
    if now["servers"]:
        parts += table(
            "Configuration",
            ["Server", "Disabled", "Review"],
            [
                (s["server"], s["disabled"], " / ".join(s["issues"]))
                for s in now["servers"]
            ],
        )
    parts += table(
        "Changes" if comparable else "Snapshot only",
        ["Tool", "Change", "Δ bytes"],
        [r.values() for r in changes],
    )
    parts += table(
        "Review & experiments",
        ["Observation or next action"],
        [[s] for s in now["issues"] + steps],
    )
    parts += table(
        "Largest definitions · top 30",
        ["Tool", "Server", "Bytes"],
        [r.values() for r in ranking[:30]],
    )
    delta = now["bytes"] - before["bytes"] if comparable else None
    return result, report(
        "MCP Doctor",
        a.demo,
        {
            "Tools": now["count"] if now["count"] is not None else "—",
            "Array bytes": now["bytes"] or "—",
            "Δ bytes": f"{delta:+}" if comparable else "—",
            "HTTP": a.status or "—",
        },
        "Compact UTF-8 tools array only. Group totals exclude separators. Status and size alone cannot establish cause.",
        parts,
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
