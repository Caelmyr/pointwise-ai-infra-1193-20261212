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

[输入和接口约定](docs/SPEC.md) · [组件与归档设计](docs/DESIGN.md)

## 可选 Docker Compose

```bash
docker compose up --build -d
curl -fsS http://127.0.0.1:24332/healthz
docker compose down
```

数据库存放在 Compose 的 `runtime` 数据卷。服务启动后可经 HTTP 导入运行数据。
