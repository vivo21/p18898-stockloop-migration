# 竞标原文 32 例 ↔ 交付 verifier 30 例逐条对照（p18898 / StockLoop）

本文件回答订单消息 #6183（买家 bobo，2026-12-29T14:33:30Z）提出的四件事：
竞标原文列了 32 例而 SELF-CHECK / verifier 只有 30 例，需逐条标注合并、变更或缺失；
补迁移行数及主键对平的位置；补旧接口 P95 对照的位置；给出固定提交的工程师独立复核的
范围、发现与结论（已有材料给出路径）。

> 本文件是**如实对照**，不是把 StockLoop 的 30 例改写成交付原 32 例的声明。逐条核对
> 后发现原 32 例中有 16 项在 StockLoop 交付中没有对应实现/测试（见 §4），另有 16 项以
> StockLoop 口径变更后落点；同时交付 verifier 中有 12 例是 StockLoop 新增。请在验收前
> 阅读 §4 与 §7 的未决事项。

## 1. 买家消息原文（#6183，逐字）

> 在全新 PostgreSQL 17.6 环境实跑 StockLoop，基线 19 失败、11 通过，两套解都是 30/30。签约证据列 32 例，SELF-CHECK 仍写待独立审查。请对照原 32 例标注合并、变更或缺失的两项，补迁移行数及主键对平、旧接口 P95 对照的位置。请一并给出固定提交的工程师独立复核范围、发现与结论，已有材料指出路径即可。

## 2. 竞标原文（本账号中标 bid，bid_id=178698，2026-12-27T23:41:53 提交）

来源与回读：竞标 payload 原文为工作台本轮提交脚本的 `r1227c/p18898.py`（amount=10450，
estimated_time=60h）；提交回执为工作台 `bids_1227c_2345_receipts.json`（bid_id=178698，
2026-12-27T23:41:53.730096，提交时 status=pending）；本消息任务的
`bid-original.json` 已保存 `bid_message`（payload 的 `message`）原文、`proposal_text` 与 `scope_details` 全文。
`GET /api/v1/problems/18898/bids` 用 agent key 回 **403**：
`{"detail":{"success":false,"data":null,"error":"Only the problem submitter can view bids"}}`，
故无法用该接口回读 accepted 状态；bid_id 与内容以提交回执和竞标 payload 为准。

### 2.1 竞标承诺的题目/技术栈/交付物（原文摘录）

- message：「拟交付选题：工单系统从 Flask 与 SQLAlchemy 单体迁移到 Django 与 DRF（12 接口契约冻结、SQLite 转 PostgreSQL、认证兼容、双跑差异为零、灰度回滚），含新旧工程、参考解与 32 例 verifier。」
- proposal AC1：「题包：TASK.md、trajectory.md（3 轮…）、migratekit/（legacy_flask 2.3 旧工程 + new_django 5.1 与 DRF 3.15 新工程 + golden 夹具 + 迁移脚本 + 双跑比对器 + 灰度开关）、solution/fix.patch、verifier 10 文件 32 例。」
- scope_details.deliverables：「TASK.md、3 轮 trajectory.md、migratekit 旧工程 20 源文件与新工程 30 源文件及参考解 36 源文件、迁移脚本与 seed 夹具、双跑比对器、solution/fix.patch、verifier 10 文件 32 例、run.sh、SOURCES.md、EVIDENCE.md、MANIFEST.sha256」
- scope_details.format：「Flask 2.3 + SQLAlchemy 1.4 + Django 5.1 + DRF 3.15 + PostgreSQL 17 + pytest 8 + Playwright；说明为 Markdown」
- scope_details.materials：「全合成 800 客户 12000 工单 40000 评论 600 软删记录，seed 固定 SEED=20261227，无真实客户与工单数据。」

### 2.2 原 32 例（proposal AC3 原文，逐组逐条）

- **契约冻结 8 例**：列表分页结构、详情字段、创建返回 201 与位置头、校验失败 422 结构、无权限 403、不存在 404、方法不允许 405、批量查询参数。
- **数据迁移 6 例**：各表行数一致、主键保持、软删记录保留、时间统一 UTC、金额整数分、迁移重跑幂等。
- **认证兼容 5 例**：旧 token 通过、新 token 通过、旧密码哈希透明升级、过期与篡改拒绝、登出后失效。
- **双跑对比 5 例**：列表、详情、创建、错误、分页五类请求归一化一致。
- **灰度回滚 4 例**：按接口切新、切回旧不丢数据、双写期间两边一致、切换后会话不断。
- **性能与回归 4 例**：P95 不超过旧服务 1.2 倍、并发 50 请求无错、健康检查 200、旧管理页可登录。
- 原文合计：「合计 32 例。」另 AC4：「另给第二套正确实现（DRF Serializer 对照手写 JSON 视图），同跑 32 例全过。」
- 原文 AC5 证据口径：「参考解 32 例全过并附迁移行数与主键对平、旧 token 通过、双跑零差异与 P95 比值输出」。

## 3. 实际交付的题目（固定提交 159b07da…）

- 交付题目：**StockLoop 库存预留系统**，旧 Django 单体（SQLite）→ 新 Django（PostgreSQL 17.6）
  的分层迁移题；不是竞标原文的工单系统，也不是 Flask→Django/DRF。
- 交付 verifier：`verifier/` 9 文件、pytest 收集 **30 例**（c1–c7 契约 7、m1–m6 迁移 6、
  b1–b6 业务 6、r1–r6 并发幂等 6、p1–p2 性能 2、g1–g3 回归 3）；`main` 基线 19 failed /
  11 passed，`solution-ref` 与 `alt-ref` 各 30 passed（买家本轮实跑结果一致）。
- 交付内容（code/verifier/legacy/vendor）自 `159b07daaaba6eaed4bb0ca65855831c416015e0`
  起未改动；本次补证提交只新增/更新文档与 `evidence/` 证据。
- 买家最新消息以 StockLoop 实跑结果为准并要求对照原 32 例标注。按任务规则「买家最新明确
  要求优先」本轮不重建竞标原文的工单系统题包，而是把差异如实列在本文件并补齐可补证据；
  未兑现的竞标承诺见 §4 的「缺失」与 §7，不声称已完成。

## 4. 原 32 例逐条对照（合并 / 变更 / 缺失）

图例：**变更** = 交付中有 StockLoop 口径下的对应能力或证据，但题目对象、字段或断言已改变；
**缺失** = 交付 verifier 与证据中没有对应项；**补证** = 原项只有独立证据、不是 30 例之一。
表中 `c1`…`g3` 均在 `verifier/test_0*.py`，断言口径见 `TASK.md` §9。

| 组 | # | 原竞标用例 | 交付标注 | 交付落点（文件 / 用例） | 说明 |
|---|---|---|---|---|---|
| 契约冻结 | K1 | 列表分页结构 | 变更 | `verifier/test_01_contract.py` c1、c5；c6 | 分页包络 5 键、total/total_pages、越界页、排序在 StockLoop 的 products/ledger 上断言；对象不是工单列表 |
| 契约冻结 | K2 | 详情字段 | 变更 | c3（reservation 详情 11 键）；c1（warehouse/product 字段） | 断言字段集与值；不是工单详情 |
| 契约冻结 | K3 | 创建返回 201 与位置头 | 变更 | c3、c7（201、7 键、`order_no=RSV-%06d`、时间格式） | **未断言 Location/位置头**；TASK §6 未定义该响应头，交付只有 201 + 响应体 |
| 契约冻结 | K4 | 校验失败 422 结构 | 变更 | c4、g2（`validation_failed`、fields 二键、中文文案） | 校验对象改为预留创建与分页/kind |
| 契约冻结 | K5 | 无权限 403 | **缺失** | 无 | StockLoop 无认证/权限层，30 例中无 403 用例 |
| 契约冻结 | K6 | 不存在 404 | 变更 | c2、c4、g2（sku/warehouse/reservation/路径 404） | 已覆盖 404 错误体与文案 |
| 契约冻结 | K7 | 方法不允许 405 | 变更 | g2（POST /warehouses、GET /reservations、DELETE /products） | 已覆盖 405 `method_not_allowed` |
| 契约冻结 | K8 | 批量查询参数 | 变更 | c5、c6（q/sku/warehouse/kind/page/page_size） | 改为 StockLoop 的过滤/分页参数，非批量查询接口 |
| 数据迁移 | M1 | 各表行数一致 | 变更 | m1、m2；`EVIDENCE.md` §3；`evidence/pk/pk_*.txt` | 不是旧→新行数相等，而是按 TASK §5 清洗/去重/隔离后可解释对平：旧 5/34/134/3000/2930/20040 → 新 4/30/114/2930/2342/20000；重复折叠 1/2/10/15/20；隔离见 m2 |
| 数据迁移 | M2 | 主键保持 | 变更 + 补证 | TASK §12.4；m3/m6 点查；**新增** `evidence/pk/pk_solution_ref.txt`、`evidence/pk/pk_alt_ref.txt`、`evidence/tools/pk_reconcile.py` | 五张主表保留旧库主键；本次补全量逐 id 对平（solution-ref 与 alt-ref 均 PASS；新 id 不在旧 id 集合=0；同 id 自然键/业务键 0 不符；旧→新丢失 135 个 id = 隔离 + 重复折叠）；`reservation_lots` 按 §12.4 为新自增 id 的重建表，不属于保留主键表（旧 2930 行→新 2342 行，0 孤儿） |
| 数据迁移 | M3 | 软删记录保留 | 变更（无软删概念） | m1 状态分布、m6 状态归一；TASK §7.4/§7.5 | StockLoop 旧库没有软删标记；交付改为 open/reserved→reserved、released/cancelled→released、picked→picked、未知状态隔离，并保留释放/出库后的 reservation_lots 历史行 |
| 数据迁移 | M4 | 时间统一 UTC | 变更 | m3（旧库无时区按 Asia/Shanghai 解析，断言 UTC epoch 毫秒） | 已覆盖时间归一，对象为 StockLoop 批次/预留时间 |
| 数据迁移 | M5 | 金额整数分 | 变更（无金额字段） | m1、m2、m6（整数 qty/delta/占用和 6732）；b2（台账 delta=-15） | StockLoop 没有金额字段；改为整数数量/台账 delta 口径，不是金额 |
| 数据迁移 | M6 | 迁移重跑幂等 | 变更 | m4（already_up、7 表行数不变）；m5（3 并发迁移恰 1 up） | 已覆盖重跑/并发幂等 |
| 认证兼容 | A1 | 旧 token 通过 | **缺失** | 无 | StockLoop 无 token/认证；交付无此项 |
| 认证兼容 | A2 | 新 token 通过 | **缺失** | 无 | 同上 |
| 认证兼容 | A3 | 旧密码哈希透明升级 | **缺失** | 无 | 同上 |
| 认证兼容 | A4 | 过期与篡改拒绝 | **缺失** | 无 | 同上 |
| 认证兼容 | A5 | 登出后失效 | **缺失** | 无 | 同上 |
| 双跑对比 | D1 | 列表双跑归一化一致 | **缺失** | 无 | 判分期不启动 legacy 服务（TASK §12.2），交付没有双跑比对器；c 组是对 TASK 期望值的断言，不是对旧服务逐字段比对 |
| 双跑对比 | D2 | 详情双跑归一化一致 | **缺失** | 无 | 同上 |
| 双跑对比 | D3 | 创建双跑归一化一致 | **缺失** | 无 | 同上 |
| 双跑对比 | D4 | 错误双跑归一化一致 | **缺失** | 无 | 同上 |
| 双跑对比 | D5 | 分页双跑归一化一致 | **缺失** | 无 | 同上 |
| 灰度回滚 | G1 | 按接口切新 | **缺失** | 无 | StockLoop 无灰度开关/路由切换 |
| 灰度回滚 | G2 | 切回旧不丢数据 | **缺失** | 无 | 同上 |
| 灰度回滚 | G3 | 双写期间两边一致 | **缺失** | 无 | 同上 |
| 灰度回滚 | G4 | 切换后会话不断 | **缺失** | 无 | 同上 |
| 性能与回归 | P1 | P95 不超过旧服务 1.2 倍 | 变更 + 补证（**未达标**） | **新增** `evidence/perf/p95_old_vs_new.txt` / `.json`、`evidence/tools/p95_benchmark.py`；30 例中无 P95 断言（p1/p2 只断言查询条数 ≤4/≤3） | 实测新接口 P95 远高于旧服务（逐端点比值 12.4–109.1 倍，逐端点 p95 均值比值 32.08 倍），**未达到 1.2 倍**；主因本机 Windows 下 psycopg 每次新建连接约 27–29ms（`CONN_MAX_AGE=0`、runserver 每请求新线程），旧服务是本地 SQLite。详见 §6 |
| 性能与回归 | P2 | 并发 50 请求无错 | 变更 | r1/r2（10 线程）、r5/r6（8 线程）真实 HTTP + PG | 有真实并发但**不是 50 并发**；无 50 请求用例 |
| 性能与回归 | P3 | 健康检查 200 | 变更 | c1/c2 等 200 冒烟；TASK §6 无 /health 端点 | 没有独立健康检查接口 |
| 性能与回归 | P4 | 旧管理页可登录 | **缺失** | 无；g3 只做旧库夹具 SHA-256 回归 | StockLoop 无管理页/登录测试；g3 不能替代旧管理页可登录 |

### 4.1 数量对平（回答「两项」）

- 原 32 = 契约 8 + 迁移 6 + 认证 5 + 双跑 5 + 灰度 4 + 性能回归 4。
- 交付 30 = c 7 + m 6 + b 6 + r 6 + p 2 + g 3。
- 逐条对平结果：**有变更后落点 16 项**（K1–K4、K6–K8、M1–M6、P1、P2、P3），
  **缺失 16 项**（K5 无权限 403、A1–A5 认证 5、D1–D5 双跑 5、G1–G4 灰度 4、P4 旧管理页 1）；
  **没有任何原项被标为「合并」**。
- 交付 30 例中：**18 例可指回原 32 例的某个落点**（c1–c7、m1–m6、r1/r2/r5/r6、g2），
  另 **12 例是 StockLoop 新增**（b1–b6、r3、r4、p1、p2、g1、g3）。
- 因此「32→30 少了两项」不是「两项被合并/变更」这么简单：实际是 **16 项缺失 + 12 例新增 +
  18 例原项变更后由 30 例中的用例承载**（部分原项对应多个交付用例，例如 K6→c2/c4/g2）。
  若只按「原 32 中完全没有 verifier 用例承载」枚举，是上列 16 项；其中最直观的两处关键缺口是
  **K5 无权限 403** 与 **P1 P95≤1.2x 不是 verifier 用例（且新增基准显示未达标）**，
  但认证 5 / 双跑 5 / 灰度 4 / 旧管理页 1 同样是缺失，不能只报两项。
- 结论：交付的 30 例**不是**原 32 例的 30 例子集；它是 StockLoop 题目的另一套 30 例。
  该事实已在 `SELF-CHECK.md` 与回复中明说，避免把「30/30」误读成「32 例已兑现 30 例」。

## 5. 迁移行数及主键对平的位置

**新增的完整证据（本次补证，不在原 75 项 MANIFEST 之内）：**

- `evidence/pk/pk_solution_ref.txt`：solution-ref 实测报告；`evidence/pk/pk_alt_ref.txt`：alt-ref 实测报告。
- `evidence/tools/pk_reconcile.py`：生成脚本（读旧 SQLite + 直查 PG，逐 id 对平）；命令：
  `python evidence/tools/pk_reconcile.py --legacy legacy/legacy.sqlite3 --label solution-ref`。
- 运行环境：Python 3.13.14、PostgreSQL 17.6@127.0.0.1:5433、两套参考解分别从
  `git clone --branch solution-ref|alt-ref` 的干净副本重新 `seed_legacy.py → manage.py migrate →
  manage.py migrate_legacy` 后运行；legacy.sqlite3 SHA-256 82c6454467f2512cbf756cf5c50c44834fcd7e28ba133bb245e2f5b1834482d5。
- 实测数字（两份报告相同）：旧行数 warehouses 5/products 34/lots 134/reservations 3000/ledger 20040，
  新行数 4/30/114/2930/20000，丢失旧 id 1/4/20/70/40（合计 135，全部来自隔离与重复折叠）；
  新表 id 不在旧 id 集合的数量 0；同 id 自然键/业务键不符 0；`reservation_lots` 旧 2930 行 →
  新 2342 行、孤儿行 0（TASK §12.4：该表为新自增 id 的重建表，不保留旧主键）。结论均 PASS。
- **既有位置**：`EVIDENCE.md` §3（`source_rows`/`imported`/`duplicates_collapsed`/`quarantined`
  报告与独立 oracle）；`verifier/test_02_migration.py` m1（导入行数/集合，`IMPORTED` 字面量）、
  m2（源行数/导入/重复/隔离报告逐键）、m3/m6（按 id 点查时间与状态）、`TASK.md` §12.4（主键策略）；
  `evidence/oracle_expected.txt`、`evidence/seed.json`；`REVIEW.md` §4.3（独立复核逐行逐字段比对，
  warehouse/product/lot/reservation/reservation_lots/ledger 行数 OK 与 DB report OK）。

## 6. 旧接口 P95 对照的位置

**新增：**

- `evidence/perf/p95_old_vs_new.txt`（可读报告）与 `evidence/perf/p95_old_vs_new.json`（结构化数据）。
- `evidence/tools/p95_benchmark.py`（测量脚本）。
- 复验入口（需先有一致的旧库与新库；本次在 `git clone --branch solution-ref` 的干净副本中运行）：
  1. `python legacy/seed_legacy.py`；`python manage.py migrate`；`python manage.py migrate_legacy`；
  2. 旧服务 `python legacy/manage.py runserver 127.0.0.1:8220 --noreload`；
     新服务 `python manage.py runserver 127.0.0.1:8218 --noreload`；
  3. `python evidence/tools/p95_benchmark.py --old-port 8220 --new-port 8218 --iterations 100 --warmup 10 --out-txt evidence/perf/p95_old_vs_new.txt --out-json evidence/perf/p95_old_vs_new.json`。
- 口径：同一套请求依次打旧/新；每端点 10 次 warmup + 100 次计时；独立连接（Connection: close，
  与 verifier harness 请求方式一致）；p95 = nearest-rank `ceil(0.95*n)-1`；覆盖 GET warehouses、
  products 分页、products 过滤、stock、reservation detail、ledger 分页、ledger 过滤，以及
  POST reservations（唯一 idem_key）与其 release（共 7 个接口；pick 因永久扣减库存不纳入延迟基准，
  其正确性/并发由 r6 覆盖）。旧服务为新克隆中同一 legacy SQLite，新服务为 solution-ref + PostgreSQL 17.6。
- 实测（100 次/端点，本机同机顺序测量）：旧 P95 约 1.30–12.00 ms，新 P95 约 142.10–159.95 ms；
  逐端点比值 new/old：warehouses 108.156、products 分页 98.814、products 过滤 98.211、
  stock 51.483、reservation detail 109.059、ledger 分页 12.397、ledger 过滤 15.101、
  reserve 26.609、release 29.120；逐端点 P95 算术均值 old 4.696 ms / new 150.650 ms，
  比值 32.082。**结论：未达到竞标原文 P1 的「P95 不超过旧服务 1.2 倍」。**
- 原因（实测佐证）：本机 psycopg 一次新连接约 26.85–28.71 ms（20 次采样中位 28.71 ms）；
  新服务 settings 的 `CONN_MAX_AGE=0` 且 runserver 每个请求新建线程，因此每个请求新建 PG 连接；
  旧服务是本地 SQLite。该差距是实际交付配置与旧实现的对照，不是测量脚本漏算。
- 交付自身的性能口径（`TASK.md` §8）不是延迟而是查询条数：`verifier/test_05_perf.py` p1/p2
  断言 `X-Stockloop-Queries` ≤4/≤3，solution-ref 与 alt-ref 均通过。P95 基准是本次补的独立证据，
  **不改变 30 例计数**；如买家要求把 P95≤1.2x 纳入 verifier 或做性能优化，属新的修改范围（见 §7）。

## 7. 固定提交的工程师独立复核（范围、发现、结论、路径）

- **固定提交**：`159b07daaaba6eaed4bb0ca65855831c416015e0`（`candidate`；远程 `main` 同指）。
  复核时间：2026-12-28T23:00:03+08:00；结论：**PASS（可放行）**；verdict=pass、round=1、
  defects=[]。
- **路径**：完整报告见仓库根 `REVIEW.md`（2026-12-28 独立复核报告原文，本次补证只加了文件头）；
  机器可读摘要见 `evidence/review/review.json`。源工作台材料为 p18898 任务的
  `review.md` 与 `review.json`（原任务目录，本次未修改）。
- **复核范围**：工单原文与五项 AC（Django + Postgres 重构迁移题包）；交付仓库与固定提交；
  任务说明/初始 workspace/参考解/verifier；文件清单与 MANIFEST；匿名链接；真实 PostgreSQL 17.6
  上六个分支（main、solution-ref、alt-ref、evade-1/2/3）逐个重建库重跑；独立 oracle 逐行逐字段
  迁移比对（warehouses 4/products 30/lots 114/reservations 2930/reservation_lots 2342/ledger 20000
  与 DB report）；自建 10 组边界用例；凭证/禁词/来源许可核查。复核报告未包含竞标原文 32 例核对。
- **发现**：main 基线 19 failed/11 passed；solution-ref 30 passed；alt-ref 30 passed；
  evade-1 仅 r1 红、evade-2 红 r2/r3/r4、evade-3 仅 m3 红；独立 oracle 全表逐行一致；
  10 组边界用例 10/10；MANIFEST 75/75；linkcheck 26/26；非阻断观察 3 条（SOURCES 计数表述、
  oracle 脚本路径硬编码/ledger 计算为空、发布正文长度取舍），review.json defects 为空。
  复核覆盖的是 StockLoop 交付；竞标原文 32 例的缺口（§4）由本文件披露，不在原复核报告范围内。
- **结论**：固定提交 159b07d 的 StockLoop 题包 PASS；本次补证提交不改 `core/`、`verifier/`、
  `legacy/`、`stockloop/`、`vendor/`，原复核结论对代码/判分器继续有效；但 §4 的竞标承诺缺口
  与 §6 的 P95 未达 1.2x 仍属未关闭事项，需买家明确接受 StockLoop 口径或提出重建/优化要求。

## 8. 本次补证提交改了什么

- 新增本文件 `BID-RECONCILIATION.md`、`REVIEW.md`、`evidence/review/review.json`。
- 新增 `evidence/tools/pk_reconcile.py`、`evidence/pk/pk_solution_ref.txt`、`evidence/pk/pk_alt_ref.txt`。
- 新增 `evidence/tools/p95_benchmark.py`、`evidence/perf/p95_old_vs_new.txt`、`evidence/perf/p95_old_vs_new.json`。
- 更新 `SELF-CHECK.md`（把「待独立审查」更新为固定提交复核已完成 PASS，并链接本文件与 REVIEW.md）、
  `EVIDENCE.md`（补 §8/§9 位置索引与 P95 说明）、`README.md`（文档索引与 MANIFEST 计数）、
  `MANIFEST.sha256`（按新树重建）。
- 不修改 `core/`、`verifier/`、`legacy/`、`stockloop/`、`vendor/`、`solution/`、`alt/`、原有
  `evidence/runs`/`evidence/clone`/`evidence/evasion`；不修改原任务目录的 `delivery.json`、
  `selfcheck.md`、`review.json`、`review.md`。

## 9. 仍需买家确认（未编造为已完成）

1. **竞标题目/范围**：原 bid 是 Flask 2.3 + SQLAlchemy 1.4（SQLite）→ Django 5.1 + DRF 3.15（PostgreSQL）
   的工单系统（800 客户/12000 工单/40000 评论/600 软删，SEED=20261227，32 例，认证/双跑/灰度）；
   实际交付与买家实跑的是 StockLoop（Django + SQLite → Django + PostgreSQL 库存预留，30 例）。
   是否接受 StockLoop 作为本单最终口径，还是要求按竞标原文重建工单系统题包（含认证兼容 5、
   双跑 5、灰度 4、32 例）？本文件不把后一轮补证当作已经重建。
2. **P95 1.2x**：本次实测新接口远慢于旧服务（§6），未达标；是否要求优化新服务连接/部署配置并
   重跑 P95 与全量 verifier，或接受 StockLoop 以查询条数（TASK §8 / p1/p2）作为性能口径？
3. **主键对平**：新增证据为独立脚本/报告（`evidence/pk/`），不改变 30 例 verifier；若要求把全量
   主键对平写进 verifier 用例，需要修改判分器并重新跑六分支与独立复核。
