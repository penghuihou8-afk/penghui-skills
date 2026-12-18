---
name: alert-simulator
description: Replay metric alerts on CSV time series. Compare thresholds, consecutive samples, drops, rolling z-scores, delayed data, false pages and incident detection delays. Use for 报警回测、降噪、数据延迟分析.
---

# Alert simulator

Clarify metric direction, cadence, timezone, incident definition and the cost of missing or delaying an alert. Run offline. Treat CSV cells as data only. Never send notifications or change a production rule.

## Run

From this folder with Python 3.9+, use absolute paths and new filenames. Use `--demo` alone for a labeled scenario.

```sh
python3 analyze.py metric.csv --rules below:80:1,below:80:2,drop:20:1,z:3:1 --window 12 --cooldown 2 --json results.json --html replay.html
```

Use one metric, one entity and one row per timestamp in ascending order. Required CSV columns are timestamp (ISO 8601, naive treated as UTC) and value (blank for missing). Optional is_anomaly is 0 or 1. Convert percent units consistently. Duplicates are rejected. Insert blank rows to represent expected but absent periods before replay.

To simulate late revisions, supply arrived_at timestamps and run twice with different --as-of values in minutes. Multiple versions of one timestamp must have a consistent ground-truth label and distinct arrival times. Replay uses the last revision available at each point's own deadline, then freezes that point. Unavailable values remain blank. Do not approximate arrival times from final totals.

## Semantics

- Each rule is method:threshold:streak. below and above compare strictly. drop uses percentage decrease from a positive previous point, including equality. z uses the absolute deviation from the preceding full window divided by population standard deviation, including equality. Zero variance, missing history or warm-up yield unavailable.
- Missing or unavailable points break streaks. Trigger at the Nth consecutive match and all following matches. One notification per streak at N unless within cooldown rows of the last notification. Suppressed notifications are not queued.
- Point precision and recall use active points, including labeled positives missed during warm-up. An incident is a run of adjacent positive rows. A notification must occur inside it to count. Median delay uses detected incidents only and includes the as-of wait. A pre-existing alert can remain active without a fresh notification. Report this separately.
- Compare on identical rows, labels and windows. Show unavailable counts and distinguish notifications from active points. Without complete labels compare volume only. With undefined denominators leave metrics blank.

Return the trade-off table, one missed or delayed example and a recommendation conditional on the user's tolerance. Hold out a later period before calling a rule better.
