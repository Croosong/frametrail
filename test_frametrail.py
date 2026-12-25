import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from frametrail import main
from telemetry import Frame, analyze, load, metrics, novelty, replay, sample, slow_runs


class TimingTests(unittest.TestCase):
    def test_throughput_is_not_average_of_reciprocals(self):
        self.assertEqual(metrics([10, 30], 33)["fps"], 50)

    def test_tail_definition(self):
        m = metrics([10] * 99 + [20, 60], 30)
        self.assertEqual((m["low"], m["p99"]), (25, 20))

    def test_adjacent_spikes_and_last_frame(self):
        self.assertEqual(slow_runs([34, 40, 33, 44], 33),
                         [dict(start=1, end=2, peak=40), dict(start=4, end=4, peak=44)])

    def test_threshold_inclusive(self):
        report = analyze([Frame(11)], [Frame(10)], 11, 10)
        self.assertEqual(report["status"], "PASS")
        self.assertIsNone(report["score_errors"])
        self.assertIsNone(report["model"])

    def test_regression_below_budget(self):
        self.assertFalse(analyze([Frame(12)], [Frame(10)])["checks"]["p99_regression"])

    def test_no_baseline_contamination(self):
        base = list(sample())
        self.assertEqual(analyze(base, base)["model"]["flagged"], [])
        report = analyze(list(sample(True)), base)
        self.assertEqual([w["start"] for w in report["model"]["flagged"]], [211, 451])
        self.assertEqual(len(report["slow_runs"]), 2)
        self.assertEqual(report["score_errors"], [dict(frame=240, event="hit", expected=150, actual=160)])

    def test_model_does_not_fail_gate(self):
        report = analyze([Frame(8)] * 60, [Frame(10)] * 300)
        self.assertEqual(report["status"], "PASS")
        self.assertTrue(report["model"]["flagged"])

    def test_short_baseline(self):
        self.assertIsNone(novelty([16] * 299, [10] * 60))

    def test_combo_cap_miss_and_reset(self):
        events = ["hit"] * 4 + ["miss", "hit", "reset", "hit", ""]
        scores = [10, 30, 60, 90, 90, 100, 0, 10, 10]
        self.assertEqual(replay([Frame(10, e, s) for e, s in zip(events, scores)]), [])

    @unittest.skipUnless(shutil.which("node"), "optional Node.js runtime unavailable")
    def test_javascript_game_against_python_oracle(self):
        script = """
        const {tick} = require('./lane.js');
        for (const fault of [false, true]) {
          const state = {combo: 0, score: 0};
          const frames = Array.from({length:600}, (_, i) => tick(state, i+1, fault));
          console.log(JSON.stringify(frames));
        }"""
        runs = subprocess.check_output(["node", "-e", script], cwd=Path(__file__).parent,
                                       text=True).splitlines()
        for run, failures in zip(runs, [[], [240]]):
            frames = [Frame(16, r["event"], r["score"]) for r in json.loads(run)]
            self.assertEqual([i for i, f in enumerate(frames, 1) if f.event == "miss"],
                             [150, 300, 450, 600])
            self.assertEqual([item["frame"] for item in replay(frames)], failures)


class FileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def parse(self, content):
        path = self.root / "trace.csv"
        path.write_text(content, encoding="utf-8-sig")
        return load(path)

    def test_single_stream(self):
        for name in ["frame_ms", "MsBetweenPresents", "FrameTime"]:
            self.assertEqual(self.parse(name + ",ProcessID\n10.1,33\n"), [Frame(10.1)])

    def test_reject_invalid_data(self):
        for text in ["frame_ms\n", "fps\n90", "frame_ms,score\n10,5",
                     "frame_ms,frame\n12,2", "frame_ms,ProcessID\n12,1\n11,2",
                     "frame_ms,event,score\n16,bad,1", "frame_ms,frame_ms\n2,3"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.parse(text)
        for value in ["0", "-2", "NaN", "inf", "oops"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.parse("frame_ms\n" + value)

    def test_demo_roundtrip_and_exit_codes(self):
        dest = str(self.root)
        ref = str(self.root / "baseline.csv")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--demo", "--out", dest]), 0)
            ET.parse(self.root / "preview.svg")
            self.assertIn("Synthetic demo", (self.root / "report.html").read_text(encoding="utf8"))
            self.assertEqual(main([str(self.root / "run.csv"), "--baseline", ref,
                                   "--strict", "--out", dest]), 1)
            self.assertEqual(main([ref, "--strict", "--out", dest]), 0)
            self.assertEqual(json.loads((self.root / "report.json").read_text())["status"], "PASS")

    def test_invalid_budget(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exit_code:
            main(["--demo", "--budget", "nan"])
        self.assertEqual(exit_code.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
