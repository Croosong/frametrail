"""Self-contained report and GitHub-compatible vector preview."""
from html import escape
from math import ceil


def chart(frames, report, source):
    m = report["metrics"]
    limit = report["limit_ms"]
    n = len(frames)
    top = max(10, ceil(max(limit, m["peak"]) / 10) * 10)
    x = lambda i: 64 + 1000 * (i - 1) / max(n - 1, 1)
    y = lambda value: 425 - 205 * value / top
    mint, coral, faded = "#67e9cd", "#ff957f", "#9caec5"
    signal = mint if report["status"] == "PASS" else coral
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 520" '
             'width="1120" height="520" role="img" aria-label="Frame time in milliseconds">',
             '<rect width="1120" height="520" rx="20" fill="#0d1929"/>',
             '<g font-family="Segoe UI,Arial,sans-serif">']

    def label(xx, yy, text, size=15, color=faded, weight=500, anchor="start"):
        parts.append(f'<text x="{xx}" y="{yy}" fill="{color}" font-size="{size}" '
                     f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(text))}</text>')

    label(50, 57, "FrameTrail", 30, "#f2f6fe", 700)
    label(230, 55, source, 16)
    label(1064, 56, report["status"], 24, signal, 700, "end")
    for i, (key, value) in enumerate([
        ("AVG FPS", f'{m["fps"]:.1f}'), ("1% LOW FPS", f'{m["low"]:.1f}'),
        ("P99 / ms", f'{m["p99"]:.2f}'), ("PEAK / ms", f'{m["peak"]:.1f}'),
        ("OVER BUDGET", str(m["slow"]))]):
        label(52 + 214 * i, 112, key, 14)
        label(52 + 214 * i, 154, value, 34, "#ecf4ff", 600)
    label(52, 199, "FRAME TIME   /   ms", 14, mint, 600)
    label(1064, 199, f"Budget   {limit:g} ms", 15, coral, 600, "end")
    for j in range(5):
        value = top * j / 4
        yy = y(value)
        parts.append(f'<path d="M64 {yy}h1000" stroke="#25374d"/>')
        label(51, yy + 5, f"{value:g}", 13, anchor="end")
    for item in (report["model"] or {}).get("flagged", []):
        parts.append(f'<rect x="{x(item["start"]):.2f}" y="220" width="'
                     f'{x(item["end"])-x(item["start"]):.2f}" height="205" '
                     'fill="#a796ff" opacity=".2"/>')
    parts.append(f'<path d="M64 {y(limit)}h1000" stroke="{coral}" stroke-dasharray="6 5"/>')
    # Peak-preserving decimation keeps long recordings readable.
    step = max(1, ceil(n / 1500))
    points = []
    for start in range(0, n, step):
        i = max(range(start, min(n, start + step)), key=lambda k: frames[k].ms)
        points.append(f"{x(i+1):.2f},{y(frames[i].ms):.2f}")
    parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{mint}" '
                 'stroke-width="2" stroke-linejoin="round"/>')
    for run in sorted(report["slow_runs"], key=lambda r: -r["peak"])[:50]:
        idx = max(range(run["start"], run["end"] + 1), key=lambda k: frames[k-1].ms)
        parts.append(f'<circle cx="{x(idx):.2f}" cy="{y(run["peak"]):.2f}" r="5" fill="{coral}"/>')
    for i in sorted({1 + round(j * (n-1) / 5) for j in range(6)}):
        label(x(i), 451, i, 14, anchor="middle")
    label(64, 490, f"Frame index   /   {n:,} frames", 15)
    if report["model"]:
        count = len(report["model"]["flagged"])
        label(1064, 490, f"Shaded regions   /   {count} unusual windows (3-NN)", 15,
              "#c5b7ff", anchor="end")
    return "".join(parts) + "</g></svg>"


def page(svg, report):
    def table(title, headers, rows):
        head = "".join(f"<th>{s}</th>" for s in headers)
        body = "".join("<tr>" + "".join(f"<td>{escape(str(s))}</td>" for s in row)
                       + "</tr>" for row in rows[:50])
        if not body:
            return f"<section><h2>{title}</h2>无异常记录</section>"
        return (f"<section><h2>{title} · {len(rows)} 条</h2><table><tr>{head}</tr>"
                f"{body}</table></section>")

    html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>FrameTrail | QA report</title>
<style>body{max-width:1080px;margin:4vh auto;padding:0 3%;background:#091321;color:#e4efff;
font:16px/1.7 system-ui;font-variant-numeric:tabular-nums}svg{width:100%;height:auto}
section{border:1px solid #28384f;border-radius:16px;padding:18px 24px;margin:16px 0;overflow:auto}
h2{font-size:18px;margin:0 0 8px;color:#6ce2ce}table{width:100%;text-align:left;border-collapse:collapse}
td,th{padding:8px;border-bottom:1px solid #25374d}th,p{color:#a4b8d2}b{color:#ff957f}</style>"""
    html += svg
    names = {"frame_budget": "单帧耗时", "score_replay": "事件与得分", "p99_regression": "P99 变化"}
    html += "<section><h2>自动判定</h2>" + "　".join(
        names[key] + (" ✓" if passed else " <b>FAIL</b>") for key, passed in report["checks"].items())
    if report["baseline"]:
        html += (f'<p>基准 P99 {report["baseline"]["p99"]:.2f} ms → '
                 f'本次 {report["metrics"]["p99"]:.2f} ms（{report["p99_change_pct"]:+.2f}%），'
                 f'允许上升 {report["tolerance_pct"]:g}%。</p>')
    html += "</section>"
    html += table("超时区间", ["起始帧", "结束帧", "峰值 / ms"],
                  [(r["start"], r["end"], round(r["peak"], 3)) for r in report["slow_runs"]])
    errors = report["score_errors"]
    if errors is None:
        html += "<p>未提供事件与得分，跳过计分检查。</p>"
    else:
        html += table("计分回放", ["帧号", "事件", "预期", "实测"],
                      [(r["frame"], r["event"] or "无", r["expected"], r["actual"]) for r in errors])
    model = report["model"]
    if model:
        html += table("3-NN 异常窗口", ["起始帧", "结束帧", "距离", "参考阈值"],
                      [(r["start"], r["end"], round(r["distance"], 2), round(model["threshold"], 2))
                       for r in model["flagged"]])
    else:
        html += "<p>未运行 3-NN，需至少 300 帧基准和 30 帧待测数据。</p>"
    return html + """<p>紫色窗口仅提示帧节奏变化，不参与通过判定。红点标出最严重的 50 个超时区间峰值。
各表最多展示前 50 条，完整数据见同目录 report.json。</p></html>"""
