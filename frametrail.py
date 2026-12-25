"""FrameTrail command line entry point."""
import argparse
import csv
import json
import math
from pathlib import Path

from report import chart, page
from telemetry import analyze, load, sample


def main(argv=None):
    parser = argparse.ArgumentParser(description="Replay game QA traces and compare frame pacing")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Generate a synthetic regression")
    source.add_argument("trace", type=Path, nargs="?")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--budget", type=float, default=33.33, help="Max frame time (ms)")
    parser.add_argument("--tolerance", type=float, default=10, help="Allowed p99 increase (%)")
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--strict", action="store_true", help="Exit 1 on a failed check")
    args = parser.parse_args(argv)
    if args.demo and args.baseline:
        parser.error("--demo has its own baseline")
    if not (0 < args.budget <= 3_600_000 and 0 <= args.tolerance < math.inf):
        parser.error("Budget must be positive and finite, tolerance finite and non-negative")

    out = args.out
    try:
        if args.demo:
            baseline, frames = list(sample()), list(sample(True))
            source_name = "Lane test   /   Synthetic demo"
        else:
            frames = load(args.trace)
            baseline = load(args.baseline) if args.baseline else None
            source_name = "CSV capture   /   Single stream"
        report = analyze(frames, baseline, args.budget, args.tolerance)
        report["source"] = source_name
        svg = chart(frames, report, source_name)
        out.mkdir(parents=True, exist_ok=True)
        if args.demo:
            for name, data in [("baseline.csv", baseline), ("run.csv", frames)]:
                with (out / name).open("w", encoding="utf-8", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(["frame", "frame_ms", "event", "score"])
                    writer.writerows((i, round(r.ms, 4), r.event, r.score)
                                     for i, r in enumerate(data, 1))
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (out / "preview.svg").write_text(svg, encoding="utf-8")
        (out / "report.html").write_text(page(svg, report), encoding="utf-8")
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    print(f'{report["status"]} | {report["metrics"]["fps"]:.1f} FPS | {out / "report.html"}')
    return int(args.strict and report["status"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
