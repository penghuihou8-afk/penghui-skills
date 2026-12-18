"""Offline regression tests. Run python3 -B -m unittest -v from the repository root."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parent / "skills"


def module(skill):
    spec = importlib.util.spec_from_file_location(skill, root / skill / "analyze.py")
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


mcp, trace, md, alert = [
    module(x)
    for x in ("mcp-doctor", "trace-analyzer", "markdown-evaluator", "alert-simulator")
]


def cli(mod, *args):
    return run(
        [sys.executable, "-B", mod.__file__, *map(str, args)],
        capture_output=True,
        text=True,
    )


class Skills(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def write(self, relative, value):
        path = self.base / relative
        path.parent.mkdir(exist_ok=True)
        path.write_text(
            value if isinstance(value, str) else json.dumps(value), encoding="utf8"
        )
        return path

    def invoke(self, mod, *args):
        res = cli(mod, *args)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout)

    def test_demos(self):
        for mod in [trace, mcp, md, alert]:
            page = self.base / (mod.__name__ + ".html")
            self.invoke(mod, "--demo", "--html", page)
            self.assertIn("SYNTHETIC EXAMPLE", page.read_text())
            self.assertIn("Content-Security-Policy", page.read_text())

    def test_no_overwrite(self):
        f = self.write("file", "safe")
        self.assertEqual(cli(md, "--demo", "--html", f).returncode, 2)
        self.assertEqual(f.read_text(), "safe")

    def test_mcp_diff(self):
        old = self.write("old", [{"name": "search"}, {"name": "read"}])
        new = self.write(
            "new",
            {
                "result": {
                    "tools": [
                        {"name": "search", "description": "new"},
                        {"name": "write"},
                        {"function": {"name": "list"}},
                    ]
                }
            },
        )
        diff = self.invoke(mcp, new, "--before", old)
        self.assertEqual(
            sorted(x["status"] for x in diff["changes"]),
            ["added", "added", "modified", "removed"],
        )

    def test_key_order(self):
        one = self.write("a", [dict(name="问", description="hello")])
        two = self.write("b", [dict(description="hello", name="问")])
        result = self.invoke(mcp, one, "--before", two)
        self.assertEqual(result["changes"], [])
        self.assertEqual(
            result["current"]["bytes"],
            len('[{"name":"问","description":"hello"}]'.encode()),
        )

    def test_duplicate(self):
        f = self.write("a", [{"name": "x"}, {"name": "x"}, {}])
        r = self.invoke(mcp, f, "--before", f)
        self.assertFalse(r["comparable"])
        self.assertEqual(len(r["current"]["issues"]), 2)

    def test_config_private(self):
        f = self.write(
            "c", {"mcpServers": {"private-name": {"env": {"key": "private-content"}}}}
        )
        r = self.invoke(mcp, f, "--anonymous")
        self.assertNotIn("private", json.dumps(r))
        self.assertIsNone(r["current"]["bytes"])

    def test_malformed(self):
        r = cli(mcp, self.write("broken", '{"test":,}'))
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)

    def test_html_escape(self):
        page = self.base / "test.html"
        self.invoke(
            mcp, self.write("a", [{"name": "<script>x</script>"}]), "--html", page
        )
        self.assertNotIn("<script>", page.read_text())

    def test_overlap(self):
        result = trace.analyze(trace.sample()[:3])
        self.assertEqual((result["wall_ms"], result["summed_ms"]), (10000, 23000))
        self.assertEqual(result["spans"][0]["self_ms"], 1000)
        self.assertEqual(result["spans"][0]["repeated_ms"], 4000)

    def test_trace_bad(self):
        for fields in [
            dict(parentId="c"),
            dict(id="b"),
            dict(parentId="x"),
            dict(endMs=-1),
        ]:
            data = trace.sample()
            data[0].update(fields)
            with self.assertRaises(ValueError):
                trace.analyze(data)

    def test_otlp(self):
        x = dict(
            traceId="1",
            spanId="r",
            name="read",
            startTimeUnixNano="1000000",
            endTimeUnixNano="5000000",
            status={"code": 2},
        )
        result = trace.analyze({"resourceSpans": [{"scopeSpans": [{"spans": [x]}]}]})
        self.assertEqual((result["wall_ms"], result["errors"]), (4, 1))

    def test_tokens(self):
        data = trace.sample()
        data[4].update(retryOf="c", inputTokens=35, outputTokens=3)
        r = trace.analyze(data)
        self.assertEqual(r["explicit_retries"], 1)
        self.assertEqual(r["reported_tokens"]["outputTokens"]["reported"], 3)

    def test_markdown(self):
        r = self.invoke(md, "--demo")
        self.assertEqual(r["delta_pp"], 20)
        self.assertEqual(r["counts"]["regressed"], 2)
        self.assertEqual(r["counts"]["fixed"], 4)

    def test_fences(self):
        self.assertEqual(md.lint("# H\n\n~~~\n### h\n[x]()\n~~~", [], []), [])
        self.assertEqual(md.lint("~~~\nexample", [], [])[0]["rule"], "open-fence")

    def test_table_escaped(self):
        self.assertEqual(md.lint("A|B\n---|---\nx\\|y|z", [], []), [])
        self.assertEqual(md.lint("A|B\n---|---\nx|y|z", [], [])[0]["line"], 3)

    def test_pairs(self):
        old = self.write("a/a.md", "# A").parent
        new = self.write("b/b.md", "# A").parent
        r = self.invoke(md, new, "--before", old)
        self.assertIsNone(r["delta_pp"])
        self.assertEqual(r["counts"], dict(new=1, missing=1))

    def test_rules(self):
        self.assertEqual(
            md.lint("### x", ["Intro"], ["heading-jump"])[0]["section"], "Intro"
        )

    def test_replay(self):
        ts, _, _, _ = alert.parse(alert.sample())
        for k, expected in [(1, (2, 1, 0)), (2, (1, 0, 1))]:
            r = alert.replay(
                f"below:80:{k}", ts[:5], [100, 70, 60, 100, 75], [0, 1, 1, 0, 0], 5, 0
            )
            self.assertEqual((r["tp"], r["fp"], r["fn"]), expected)

    def test_missing(self):
        f = self.write(
            "a.csv", "timestamp,value\n2026-01-01,10\n2026-01-02,\n2026-01-03,9"
        )
        r = self.invoke(alert, f)["rules"][1]
        self.assertNotIn("precision", r)
        self.assertEqual(r["triggered"], [])

    def test_arrivals(self):
        f = self.write(
            "a.csv",
            "timestamp,arrived_at,value,is_anomaly\n2026-01-01T10:00,2026-01-01T10:00,40,0\n2026-01-01T10:00,2026-01-01T10:15,85,0",
        )

        def pages(t):
            return self.invoke(alert, f, "--as-of", t)["rules"][0]["false_pages"]

        self.assertEqual([pages(0), pages(15)], [1, 0])

    def test_rolling_no_leak(self):
        r = alert.replay("z:2:1", [], [1, 2, 3, 10], None, 3, 0)
        self.assertEqual(r["triggered"], [3])
        self.assertEqual(r["unavailable"], [0, 1, 2])

    def test_cooldown(self):
        r = alert.replay("below:2:1", [], [1, 3, 1, 3, 1], None, 5, 2)
        self.assertEqual(r["notifications"], [0, 4])


if __name__ == "__main__":
    unittest.main()
