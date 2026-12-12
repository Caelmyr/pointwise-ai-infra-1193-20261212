# Blindroll · 编辑器预取放量台

## 本机运行

需要 Python 3.11，无需安装依赖。从项目根目录执行。

```bash
export PYTHONPATH=src
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 -m blindroll --db /tmp/blindroll-example.sqlite3 demo
python3 -m blindroll bench --size 2000 --repeats 9
python3 -m blindroll fuzz --seed 34 --cases 40
```

首次演示使用新的数据库路径。演示依次导入 IDE 目标流量、登记盲评抽样、回收盲评结果，再采纳值班员签过的初始卡片。终端返回 JSON。

## 放量链路

```bash
python3 -m blindroll --db release.sqlite3 frame fixtures/launch-frame.json
python3 -m blindroll --db release.sqlite3 draws fixtures/blind-draws.json
python3 -m blindroll --db release.sqlite3 reviewer-feed
python3 -m blindroll --db release.sqlite3 ballots fixtures/blind-returns.json
python3 -m blindroll --db release.sqlite3 readout
python3 -m blindroll --db release.sqlite3 publish fixtures/operator-card.json
python3 -m blindroll --db release.sqlite3 route completion id-1
python3 -m blindroll --db release.sqlite3 cards
python3 -m blindroll --db release.sqlite3 history
```

流量目录使用稳定动作键。盲审队列只显示匿名抽件标识。统计面板展示回收、冲突和缺测，运营人员用已有的人工授权入口提交卡片。接口返回当前活动卡对应的前置请求安排。

```bash
python3 -m blindroll --db release.sqlite3 serve --port 8000
curl -fsS http://127.0.0.1:8000/routes
curl -fsS -X POST http://127.0.0.1:8000/v1/route \
  -H 'Content-Type: application/json' \
  -d '{"action":"completion","event":"id-1"}'
```

流量目录使用稳定动作键。盲审队列只显示匿名抽件标识。统计面板展示回收、冲突和缺测，运营人员用已有的人工授权入口提交卡片。接口返回当前活动卡对应的前置请求安排。

## 续签校正与动作范围放量

校正面板（CLI `calibration`，HTTP `GET /v1/calibration`）只采用已决定盲评：未决与冲突保留计数但不进比例，重复回执按最大业务序号归并，不稀释比例。面板按稳定动作键给出动作校正比例，再按当前目录的正流量权重汇总覆盖段，并报告未覆盖正流量和对完整目标的保守影响区间；没有已决定样本时明确返回 `unavailable` 与 null，而不是零。

放量卡签发时冻结动作键集合和强度，`route` 严格按卡兑现：当前目录内但未列入卡的动作返回 `hold/outside_card_scope`，旧全量卡不会因目录扩容自动放行新动作，历史卡仍原样可查。

```bash
python3 scripts/renewal_regression.py --db /tmp/blindroll-renewal.sqlite3
```

回归脚本用相互独立的 CLI 进程驱动同一份档案，覆盖正常链与边界链：初始目录、抽件、评审、人工全量卡 → 扩入 `notebook` 的新目录代 → 校正面板（覆盖段校正 3/20、覆盖段占比 4/5、保守区间 3/25–8/25、未覆盖正流量 20）→ 旧卡不能放行 `notebook` 的边界检查 → 签发缩域全量卡 → 三动作正式路由 → 重开进程复核 → 历史卡原样读取。

### 策略说明：缩域全量（已交付）

目标原为 60 次 `completion`、20 次 `inline`，之后合法加入 20 次 `notebook`；盲评证据只覆盖前两个动作。同一证据下有两种合规策略，本项目实际交付**策略一：缩域全量**（`fixtures/renewal-scoped-card.json`，不提供运行时开关）：

- 已覆盖的 `completion`、`inline` 维持 `full` 全强度，保住既有线上行为；
- 无证据的 `notebook` 留在卡范围外，查路由返回 `hold/outside_card_scope`，先不获得线上观察。

备选策略二是全域小流量（三动作统一 `canary`，约一成曝光），可扩大覆盖但会让已覆盖动作退出全量。两种策略各有真实后果，系统不允许把旧全量卡与新卡合成第三张“同时全量”的卡：路由只认真实活动卡冻结的动作集合。

[输入和接口约定](docs/SPEC.md) · [组件与归档设计](docs/DESIGN.md)

## 可选 Docker Compose

```bash
docker compose up --build -d
curl -fsS http://127.0.0.1:24332/healthz
docker compose down
```

数据库存放在 Compose 的 `runtime` 数据卷。服务启动后可经 HTTP 导入运行数据。
