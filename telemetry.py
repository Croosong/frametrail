"""Frame timing, event replay and regression checks. Frame numbers start at 1."""
import csv
import math
import random
import statistics as stats
from dataclasses import dataclass


@dataclass(frozen=True)
class Frame:
    ms: float
    event: str = ""
    score: int | None = None


def load(path):
    """Read one ordered stream. Never silently discard malformed rows."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        header = rows.fieldnames or []
        key = next((k for k in ("frame_ms", "MsBetweenPresents", "FrameTime")
                    if k in header), None)
        if key is None or len(header) != len(set(header)):
            raise ValueError("Need unique headers including frame_ms, MsBetweenPresents or FrameTime")
        replay = "event" in header or "score" in header
        if replay and not {"event", "score"} <= set(header):
            raise ValueError("Replay requires both event and score")
        streams, frames = set(), []
        for row in rows:
            try:
                ms = float(row[key])
                event = row["event"] if replay else ""
                score = int(row["score"]) if replay else None
                if (not math.isfinite(ms) or not 0.0001 <= ms <= 3_600_000
                        or event not in ("", "hit", "miss", "reset") or None in row):
                    raise ValueError
                if "frame" in header and int(row["frame"]) != len(frames) + 1:
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid value or frame order at line {rows.line_num}") from exc
            streams.add(tuple(row.get(k) for k in ("Application", "ProcessID", "SwapChainAddress")))
            if len(streams) > 1:
                raise ValueError("Filter to one application, PID and swap chain before analysis")
            frames.append(Frame(ms, event, score))
    if not frames:
        raise ValueError("Empty trace")
    return frames


def sample(fault=False):
    """Seeded synthetic fixture, independent of wall time and hardware."""
    rng = random.Random(17)
    score = combo = 0
    for i in range(1, 601):
        ms = round(16.1 + rng.uniform(-1, 1), 3)
        if fault and 211 <= i <= 240:
            ms += 8
        if fault and i in (218, 219, 455):
            ms = {218: 74, 219: 46, 455: 58}[i]
        event = ""
        if i % 30 == 0:
            if i % 150 == 0:
                combo, event = 0, "miss"
            else:
                combo, event = min(combo + 1, 3), "hit"
                score += 10 * combo
                if fault and i == 240:
                    score += 10
        yield Frame(ms, event, score)


def replay(frames):
    """Verify score deltas so that one bad award doesn't cascade into 300 errors."""
    previous = streak = 0
    errors = []
    for i, frame in enumerate(frames, 1):
        if frame.score is None:
            return None
        expected = previous
        if frame.event == "hit":
            streak += 1
            expected += (10, 20, 30)[min(streak, 3) - 1]
        elif frame.event in ("miss", "reset"):
            streak = 0
            if frame.event == "reset":
                expected = 0
        if frame.score != expected:
            errors.append(dict(frame=i, event=frame.event, expected=expected, actual=frame.score))
        previous = frame.score
    return errors


def percentile(values, p):
    return sorted(values)[math.ceil(len(values) * p / 100) - 1]


def metrics(values, limit):
    worst = sorted(values, reverse=True)[:math.ceil(len(values) / 100)]
    return dict(frames=len(values), fps=1000 / stats.mean(values),
                low=1000 / stats.mean(worst), p99=percentile(values, 99),
                peak=max(values), slow=sum(t > limit for t in values))


def slow_runs(values, limit):
    runs = []
    for i, ms in enumerate(values, 1):
        if ms <= limit:
            continue
        if runs and runs[-1]["end"] == i - 1:
            run = runs[-1]
            run["end"], run["peak"] = i, max(ms, run["peak"])
        else:
            runs.append(dict(start=i, end=i, peak=ms))
    return runs


def windows(values, size=30):
    for i in range(0, len(values) - size + 1, size):
        block = values[i:i + size]
        yield (stats.median(block), percentile(block, 95), max(block),
               stats.mean(abs(b - a) for a, b in zip(block, block[1:])))


def novelty(reference, current):
    """3-NN novelty detector with leave-one-out calibration on reference windows."""
    training = list(windows(reference))
    if len(training) < 10 or len(current) < 30:
        return None
    # Limit fit cost on long captures, keeping the reference sample reproducible.
    if len(training) > 256:
        training = random.Random(7).sample(training, 256)
    scale = [max(stats.pstdev(col), 0.25) for col in zip(*training)]

    def distance(point, omit=None):
        distances = [math.hypot(*((x - y) / s for x, y, s in zip(point, row, scale)))
                     for j, row in enumerate(training) if j != omit]
        return sorted(distances)[2]

    threshold = max(distance(row, i) for i, row in enumerate(training))
    found = []
    for i, point in enumerate(windows(current)):
        d = distance(point)
        if d > threshold:
            found.append(dict(start=i * 30 + 1, end=(i + 1) * 30, distance=d))
    return dict(threshold=threshold, training_windows=len(training), flagged=found)


def analyze(frames, baseline=None, limit=33.33, tolerance=10):
    values = [f.ms for f in frames]
    result = metrics(values, limit)
    issues = replay(frames)
    checks = {"frame_budget": result["slow"] == 0}
    report = dict(metrics=result, limit_ms=limit, tolerance_pct=tolerance,
                  slow_runs=slow_runs(values, limit), score_errors=issues,
                  checks=checks, baseline=None, model=None)
    if issues is not None:
        checks["score_replay"] = not issues
    if baseline:
        reference = [f.ms for f in baseline]
        previous = metrics(reference, limit)
        delta = (result["p99"] - previous["p99"]) / previous["p99"] * 100
        report.update(baseline=previous, p99_change_pct=delta, model=novelty(reference, values))
        checks["p99_regression"] = delta <= tolerance + 1e-10
    report["status"] = "PASS" if all(checks.values()) else "FAIL"
    return report
