# 运行与接口约定

运行档案维护当前目标流量、抽件表、盲评回收、人工卡和活动指针。CLI 与 HTTP 共用一个档案路径。

| CLI | HTTP | 输入与结果 |
| --- | --- | --- |
| `frame PATH` | `POST /v1/frames` | 目录包含 `revision,title,actions`。每个动作含 `key,label,requests`。相同版本原值重传可返回此前目录，其他更新必须使用更高版本。目标中只统计正流量。 |
| `draws PATH` | `POST /v1/draws` | 匿名选样数组，记录 `token,action,design,chance,frame_revision`。机会字段包含整数 `hits,trials` 且 1 ≤ hits ≤ trials。新的抽件必须引用当前目录，既有抽件原样重传不限于当前目录。 |
| `reviewer-feed` | `GET /v1/reviewer-feed` | 未形成一致结果的匿名抽件标识及处理状态汇总。 |
| `ballots PATH` | `POST /v1/ballots` | 回收数组，每条记录含 `token,reviewer,sequence,mark`。意外预取 `extra`，正常 `clean`，废止此前意见 `void`。同人同一件的最大序号生效。 |
| `readout` | `GET /v1/readout` | 展示当前目标的回收计数、原始比例、缺测动作、目标流量，以及保留的目标外回收。零分母的原始比例使用 JSON null。 |
| `calibration` | `GET /v1/calibration` | 续签校正面板：只采用已决定样本，按稳定动作键给出各动作校正比例，并按当前目录的正流量权重汇总。给出可签发的覆盖段校正比例、覆盖段占比、未覆盖正流量、覆盖段对完整目标的影响及保守影响区间。没有已决定样本时 `status` 为 `unavailable`，比例与区间为 JSON null，而不是零。 |
| `publish PATH` | `POST /v1/cards` | 导入人工卡片，包含 `card_id,approver,note,exposure,actions`。有效强度有 `full,canary,hold`。停用卡动作列表为空，人工放量卡至少一个动作。卡片在签发时冻结动作键集合与强度。 |
| `cards` | `GET /v1/cards` | 从新到旧列出最近卡片，标出唯一活动卡片。 |
| `card [CARD_ID]` | `GET /v1/active-card` | 给出该卡原始签发信息，省略卡号时读取活动卡。 |
| `route ACTION EVENT` | `POST /v1/route` | 请求提供稳定动作键和匿名事件键。强度、最终布尔开关、卡号与目录代际均在响应体。路由只对活动卡冻结的动作键集合兑现强度；当前目录内但未列入卡的动作返回 `hold` 与 `outside_card_scope`，已撤下动作返回 `inactive_action`，无活动卡返回 `no_card`。 |
| `route-preview PATH` | `POST /v1/route-preview` | 至多 512 个不重复的 `{action,event}` 请求，在同一份档案上查询，返回实际路由和汇总。 |
| `history` | `GET /v1/history` | 返回提交的代际、事件类别和档案内容摘要。 |
| | `GET /healthz` 和 `GET /routes` | 服务探测与端点清单。 |

CLI 参数 `--db` 放在子命令之前。HTTP 正常返回 200。参数不合规返回 400，找不到端点返回 404，数据库故障返回 503。归档由 SQLite 管理。如果需要搬运正在运行的档案，请先使用 SQLite 的正常备份功能或停止应用后归档。
