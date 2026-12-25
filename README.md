# FrameTrail

**Python game QA toolkit · 游戏自动化测试与帧时间分析**

平均 60 FPS 的一轮测试，为什么还是能感觉到卡顿？FrameTrail 把每帧耗时、游戏事件和得分放在同一条时间线上。用自带的轨道拾取场景跑一次正常版本，再跑一次故障版本，就能从报告定位到需要复查的帧。

![FrameTrail 合成故障样例：平均 60 FPS，峰值 74 ms，两个异常窗口](preview.svg)

### 一分钟复现

需要 Python 3.10 或以上版本，仅使用标准库。下载仓库并解压，在项目目录中运行以下命令。

```bash
python frametrail.py --demo
python -m unittest -v
```

双击打开 [示例报告](example.html) 的本地副本，或打开新生成的 `results/report.html`。命令行显示 **FAIL** 表示检测到了演示中注入的故障。样例数据由固定随机种子生成，不能用于评价电脑或商业游戏的性能。

| 检查项 | 合成样例结果 | 如何复核 |
| --- | --- | --- |
| 单帧预算 33.33 ms | 第 218、219、455 帧超时 | 连续的两帧归为同一段，共两段 |
| P99 耗时 | 17.08 → 24.70 ms，增加 44.64% | 超过默认 10% 容差 |
| 连击计分 | 第 240 帧应为 150，实际 160 | 第三次连续命中应加 30，实际加了 40 |
| 3-NN 异常检测 | 第 211–240 和 451–480 帧 | 紫色窗口提示复查范围，判定由以上三项决定 |

### 采集自己的数据

1. 在本地浏览器打开 [runner.html](runner.html)，保持它和 [lane.js](lane.js) 在同一目录。点击「运行 600 帧」，保持标签页可见，下载 `baseline.csv`。
2. 勾选故障注入，再运行一次，下载 `run.csv`。两次运行请使用相同的窗口、刷新率和电源设置。
3. 把两份记录放到项目目录，执行下方命令。可用 `--out` 为每次分析指定不同的输出目录。

```bash
python frametrail.py run.csv --baseline baseline.csv --out comparison
python frametrail.py baseline.csv --budget 33.33 --strict --out control
```

轨道场景自动移动和拾取，每 30 帧判定一次，每第五次故意漏接。故障模式在指定帧前延迟调度，并在第 240 帧额外奖励 10 分。浏览器采集的是相邻 requestAnimationFrame 回调时间戳的差值，包含调度波动。真实采样结果会随设备变化，短时卡顿也可能不改变 P99。

### 接入其他游戏

导入同一进程、同一交换链、按时间排列的 CSV。耗时单位为毫秒，支持 `frame_ms`、`MsBetweenPresents` 或 `FrameTime` 列。仅有帧时间时自动跳过计分检查。帧号可省略，提供时需从 1 连续递增。脚本只读取导出的数据，无需连接或修改游戏进程。

```csv
frame,frame_ms,event,score
1,16.22,,0
2,16.51,hit,10
3,41.02,miss,10
4,16.09,reset,0
```

`event` 和 `score` 必须同时提供。默认规则为命中依次加 10、20、30 分，之后每次加 30，漏接断连击，重置清零，空事件保持得分。以每帧的实际得分作为下一帧起点，避免单次错分引起大量重复报警。其他计分制可修改 [replay()](telemetry.py)。

### 指标和模型

- **平均 FPS** 为 1000 除以平均帧时间。**1% low** 为 1000 除以最慢 1% 帧的平均耗时，帧数向上取整。P99 采用最近秩法。
- **3 近邻异常检测**仅用基准记录拟合。以 30 帧为一个不重叠窗口，提取中位数、P95、最大值、平均相邻绝对差。每维按基准标准差缩放，分母下限 0.25 ms。阈值取基准训练集中留一法第三近邻欧氏距离的最大值。
- 需要至少 300 帧基准、30 帧待测数据。尾部不足 30 帧仅参与常规指标。基准超过 256 个窗口时固定种子抽样。异常窗口可能对应性能改善或场景变化，受污染的基准会降低灵敏度。该模型无法推断 CPU 或 GPU 瓶颈。
- 输出目录内的同名报告会被覆盖。HTML 用于阅读，JSON 包含完整明细，SVG 可直接嵌入项目文档。默认成功生成报告返回 0，加 `--strict` 后检查失败返回 1，输入错误返回 2。

### Tests

Run `python -m unittest -v`. With Node.js on PATH the suite also runs both versions of the JavaScript scoring logic against the independent Python oracle. The browser is only needed to collect live traces. No API keys or external services are required.
