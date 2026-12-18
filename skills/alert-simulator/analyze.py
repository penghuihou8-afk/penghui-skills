#!/usr/bin/env python3
"""Standalone local analyzer. Run with --demo to see a synthetic example."""

import argparse
import csv
import html
import json
import math
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from io import StringIO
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
    p.add_argument(
        "--rules",
        default="below:80:1,below:80:2",
        help="Comma-separated method:threshold:consecutive",
    )
    p.add_argument(
        "--as-of",
        type=float,
        help="Allowed minutes after each timestamp to receive a value",
    )
    p.add_argument("--window", type=int, default=5)
    p.add_argument(
        "--cooldown",
        type=int,
        default=0,
        help="Following rows to silence after a notification",
    )


def sample():
    values = [
        100,
        103,
        96,
        110,
        102,
        76,
        95,
        98,
        67,
        61,
        71,
        92,
        89,
        79,
        97,
        75,
        98,
        103,
    ]
    return [
        {
            "timestamp": f"2026-01-01T{i:02}:00:00Z",
            "value": str(v),
            "is_anomaly": str(int(i in [8, 9, 10, 15])),
        }
        for i, v in enumerate(values)
    ]


def stamp(s):
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return (
        dt.replace(tzinfo=timezone.utc)
        if dt.tzinfo is None
        else dt.astimezone(timezone.utc)
    )


def parse(rows):
    check(
        rows and all("timestamp" in r and "value" in r for r in rows),
        "Need timestamp,value rows",
    )
    ts = [stamp(r["timestamp"]) for r in rows]
    check(
        all(a < b for a, b in zip(ts, ts[1:])),
        "Sort rows by increasing time and remove duplicates",
    )
    values = [number(r["value"]) if r["value"].strip() else None for r in rows]
    labels = [(r.get("is_anomaly") or "").strip() for r in rows]
    check(all(v in ("0", "1", "") for v in labels), "Labels must be 0 or 1")
    warnings = []
    if len(set(b - a for a, b in zip(ts, ts[1:]))) > 1:
        warnings.append(
            "Uneven sampling. Streaks and cooldown count rows, not elapsed time."
        )
    if None in values:
        warnings.append(
            "Blank values break streaks and do not trigger. Labeled missing positives count as missed."
        )
    if "" in labels:
        warnings.append("Incomplete labels. Accuracy metrics withheld.")
    return ts, values, None if "" in labels else list(map(int, labels)), warnings


def replay(spec, ts, values, labels, window, cooldown):
    method, raw, k = spec.split(":")
    limit, k = number(raw), int(k)
    check(
        method in ["below", "above", "drop", "z"] and k > 0,
        "Use below, above, drop or z and positive streak length",
    )
    check(
        method not in ("drop", "z") or limit > 0, "drop and z need positive thresholds"
    )
    run_length, hits, pages, skipped = 0, [], [], []
    for i, x in enumerate(values):
        y = None
        if x is not None:
            if method == "below":
                y = x < limit
            elif method == "above":
                y = x > limit
            elif (
                method == "drop"
                and i
                and values[i - 1] is not None
                and values[i - 1] > 0
            ):
                y = (values[i - 1] - x) * 100 / values[i - 1] >= limit
            elif method == "z" and i >= window:
                prev = values[i - window : i]
                if None not in prev and len(set(prev)) > 1:
                    y = abs(x - statistics.mean(prev)) >= limit * statistics.pstdev(
                        prev
                    )
        if y is None:
            skipped.append(i)
        run_length = run_length + 1 if y else 0
        if run_length >= k:
            hits.append(i)
            if run_length == k and (not pages or i - pages[-1] > cooldown):
                pages.append(i)
    result = dict(rule=spec, triggered=hits, notifications=pages, unavailable=skipped)
    if labels is None:
        return result
    fired = set(hits)
    tp = sum(labels[i] for i in hits)
    positives = sum(labels)
    incidents = []
    for i, label in enumerate(labels):
        if label and (not i or not labels[i - 1]):
            incidents.append([i, i])
        if label:
            incidents[-1][1] = i
    notifications = set(pages)
    delays = []
    for start, end in incidents:
        first = next((i for i in range(start, end + 1) if i in notifications), None)
        if first is not None:
            delays.append((ts[first] - ts[start]).total_seconds())
    result.update(
        tp=tp,
        fp=len(fired) - tp,
        fn=positives - tp,
        precision=round(tp / len(hits), 4) if hits else None,
        recall=round(tp / positives, 4) if positives else None,
        incidents=len(incidents),
        notified_incidents=len(delays),
        false_pages=sum(not labels[i] for i in pages),
        median_delay_seconds=statistics.median(delays) if delays else None,
    )
    return result


def run(a):
    check(2 <= a.window <= 1000 and a.cooldown >= 0, "Window 2–1000, cooldown >=0")
    rows = sample() if a.demo else list(csv.DictReader(StringIO(read(a.input))))
    if a.as_of is not None:
        check(math.isfinite(a.as_of) and a.as_of >= 0, "Expected nonnegative minutes")
        snapshots = defaultdict(list)
        for row in rows:
            check("arrived_at" in row, "Need arrived_at for as-of replay")
            event, arrived = stamp(row["timestamp"]), stamp(row["arrived_at"])
            check(event <= arrived, "Arrival precedes measurement")
            snapshots[event].append((arrived, row))
        rows = []
        for event, versions in sorted(snapshots.items()):
            check(
                len({t for t, _ in versions}) == len(versions),
                "Duplicate arrival version",
            )
            check(
                len({row.get("is_anomaly") for _, row in versions}) == 1,
                "Inconsistent labels",
            )
            available = [
                v for v in versions if (v[0] - event).total_seconds() <= a.as_of * 60
            ]
            rows.append(
                max(available, key=lambda pair: pair[0])[1]
                if available
                else dict(versions[0][1], value="")
            )
    ts, values, labels, warnings = parse(rows)
    specs = a.rules.split(",")
    if a.demo and len(specs) == 2 and a.rules == "below:80:1,below:80:2":
        specs.extend(["drop:20:1", "z:3:1"])
    check(len(specs) <= 50, "Maximum 50 rules per analysis")
    results = [replay(s, ts, values, labels, a.window, a.cooldown) for s in specs]
    if a.as_of is not None:
        warnings.append(
            f"As-of window: {a.as_of:g} minutes. Delays measured from event time include the wait."
        )
        for result in results:
            if result.get("median_delay_seconds") is not None:
                result["median_delay_seconds"] += a.as_of * 60
    fields = [
        "precision",
        "recall",
        "false_pages",
        "notified_incidents",
        "median_delay_seconds",
    ]
    body = table(
        "Point scores & notification outcomes",
        [
            "Rule",
            "Hits",
            "Pages",
            "Precision",
            "Recall",
            "False pages",
            "Incidents notified",
            "Median delay (s)",
        ],
        [
            [r["rule"], len(r["triggered"]), len(r["notifications"])]
            + [r[k] if r.get(k) is not None else "—" for k in fields]
            for r in results
        ],
    )
    body += "<h2>Notification timeline · first 150 observations</h2><article>"
    for r in results:
        pages, hits = set(r["notifications"]), set(r["triggered"])
        line = "".join(
            "◆" if i in pages else "∙" if i in hits else "–"
            for i in range(min(150, len(values)))
        )
        body += (
            f'<div class="row"><span>{esc(r["rule"])}</span><span>{line}</span></div>'
        )
    body += "</article><p>◆ notification &nbsp; ∙ active &nbsp; – inactive</p>"
    if warnings:
        body += table("Caveats", ["Data quality"], [[s] for s in warnings])
    body += table(
        "Notification detail",
        ["Rule", "Time (UTC)", "Value", "Label"],
        [
            (r["rule"], ts[i].isoformat(), values[i], labels[i] if labels else "—")
            for r in results
            for i in r["notifications"][:100]
        ],
    )
    return dict(
        as_of=a.as_of,
        rules=results,
        window=a.window,
        cooldown=a.cooldown,
        observations=len(ts),
        timestamps=[t.isoformat() for t in ts],
        warnings=warnings,
    ), report(
        "Alert simulator",
        a.demo,
        {
            "Points": len(ts),
            "Rules": len(specs),
            "Incidents": results[0].get("incidents", "—"),
            "Cooldown": a.cooldown,
        },
        "A hit is an active point. Notifications fire once per streak unless silenced. Detection needs a notification inside the labeled event. Detail limited to 100 per rule.",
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
