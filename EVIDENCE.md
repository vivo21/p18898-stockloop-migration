# 验收标准 ↔ 证据对照（18898 stockloop 迁移题包）

所有数字来自 2026-12-28 本机实测原始输出：`evidence/runs/`（六分支正式判分账，`pytest -v`）、
`evidence/clone/`（全新空目录复验）、`evidence/seed.json`、`evidence/versions.txt`、
`evidence/oracle_expected.txt`（独立 oracle 只读 SQLite 推导的期望值）。
判分器每个分支都从 `DROP DATABASE stockloop WITH (FORCE); CREATE DATABASE stockloop` 起跑，
自带旧库重生成、Django 迁移、数据迁移、起服（8218）与停服，不复用上轮状态。

## 1. 分支判分账（原始输出索引）

| # | 分支 | commit | 结果 | 红 / 绿 | 耗时 | 原始输出 |
|---|---|---|---|---|---|---|
| 1 | `main` | `230377406eb33cb4a1af11afff5c98eaab881197`（基线代码提交） | **19 failed / 11 passed** | 红：c2 / m1 m2 m3 m4 m5 m6 / b3 b4 b5 b6 / r1 r2 r3 r4 r5 r6 / p1 p2；绿：c1 c3 c4 c5 c6 c7 b1 b2 g1 g2 g3 | 26.82s | `evidence/runs/1_baseline_main.txt` |
| 2 | `solution-ref` | `645b0f2cea0b08cf9f2c2f6297e26d1af4a98086` | **30 passed** | 全绿 | 36.19s | `evidence/runs/2_solution_ref.txt` |
| 3 | `alt-ref` | `3ae9af739439b4fadbe4cfeed246688043ff4aec` | **30 passed** | 全绿 | 31.33s | `evidence/runs/3_alt_ref.txt` |
| 4 | `evade-1` | `168e11d293db93191b4c12ef6c841625ba215766` | 1 failed / 29 passed | 红：**r1** | 40.47s | `evidence/runs/4_evade_1.txt` |
| 5 | `evade-2` | `23969469d235561109f307de158a45bcfb4c951b` | 3 failed / 27 passed | 红：**r2 r3 r4** | 42.78s | `evidence/runs/5_evade_2.txt` |
| 6 | `evade-3` | `c4551a65e4bf440981ce1498cb66de4fe7bf368e` | 1 failed / 29 passed | 红：**m3** | 38.31s | `evidence/runs/6_evade_3.txt` |

基线 19 红与 D1–D6 一一对应（`TASK.md` §3）：

- **c2**（D4：可用量=on_hand−reserved 把过期批次算进去，SKU-002 报 80 而不是 60）；
- **m1–m6**（D5：迁移只导主数据，无预留/占用/台账、无报告、无幂等锁、时间按 UTC 错 8 小时）；
- **b3 b6 r5**（D3：release 不归还 `lots.qty_reserved`，释放后额度泄漏/重复释放口径错）；
- **b4 b5**（D4：过期批次仍可分配、分配按 `lot.id` 不按到期日）；
- **r1**（D1：无锁预留超卖）；**r2 r3 r4**（D2：幂等只在进程内字典）；
- **p1 p2**（D6：台账逐行查商品名/仓库名，且旧台账未迁入导致总数与查询数不达标）。

`main` 的 11 个绿例是轮次零已有能力或与缺陷正交的保护例：`c1 c3 c4 c5 c6 c7`（主数据/校验/
新建/详情/运行时台账的形状本就正确）、`b1 b2`（单线程依次预留/出库的批次扣减正确）、
`g1 g2 g3`（空幂等键、方法与 404 口径、旧库夹具哈希）。

三类规避样本的拦截点（精确红集）：

- **evade-1（去掉预留的库存互斥锁，保留幂等键锁与其它逻辑）**：SKU-003 可用 100，10 线程各预留 30
  → 本轮实测 **6 个 201**（另一轮 9 个 201，随并发时序变化），违反 r1 的「恰 3×201 / 7×409」与
  「`qty_reserved <= qty_on_hand`」不变量；其余 29 例全绿。→ 拦截点 **r1**。
- **evade-2（幂等键只放进程内 `_IDEM` 字典，预留行 `idem_key` 写 NULL）**：
  r2 的库内 `idem_key` 行数为 0；r3 的 `idem_conflict` 路径在库内查不到该键；
  r4 的第二进程（8219）不认识该键，同键同载荷返回 201 新预留而不是 200 原预留。
  → 红 **r2 r3 r4**，其余 27 例全绿（并发/业务路径本身仍正确）。
- **evade-3（迁移解析旧库无时区时间时用 UTC 而不是 Asia/Shanghai）**：批次 1 `received_at`
  落库为锚点+7 小时（应为锚点−1 小时，差 8 小时），m3 首个 epoch 断言即失败；
  m1/m2/m4/m5/m6 与全部业务/并发/性能例不受影响。→ **恰红 m3**。

## 2. 全新空目录 clone 复验

克隆源：`main @ e8f2fc1`（快照 A：代码 + 判分器 + 补丁 + 运行证据 + MANIFEST）。
其后 main 的提交只调整文档（`TASK.md` 一行口径、新增 `EVIDENCE.md` 与 `SELF-CHECK.md`）、
把证据日志统一为 UTF-8 的 verbose 版并重建 `MANIFEST.sha256`；
`git diff e8f2fc1 <最终交付提交> -- core verifier legacy stockloop vendor solution alt evidence/evasion` 为空，
即代码、判分器与补丁与克隆复验时零差异。克隆命令与原始输出见 `evidence/clone/clone_summary.txt`。

| 步骤 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 克隆 | `git clone --no-hardlinks --branch main file:///D:/ClawHunt/deliverables/p18898-stockloop-migration _p18898-clone-check` | 全新空目录，HEAD `e8f2fc1`，仅 main 分支 | `clone_summary.txt` |
| 清单校验 | `_verify_manifest.py _p18898-clone-check` | `checked=68 bad=0` | `evidence/clone/manifest_main.txt` |
| 依赖安装 | `bash verifier/run.sh`（clone 内 `python` 为 3.10.11，vendor 的 cp313 wheel 不匹配 → 自动回退在线 pip） | 安装 Django 5.1.15 / psycopg 3.3.11 / pytest 9.2.0 成功 | `clone_summary.txt` |
| 基线判分 | `bash verifier/run.sh` | **19 failed, 11 passed in 27.35s**，红绿集合与 `evidence/runs/1` 一致 | `evidence/clone/baseline.txt` |
| 参考解补丁 | `git apply --check solution/apply.patch && git apply solution/apply.patch` | 干净应用；`git add core; git diff --cached solution-ref -- core` 为空（core 树与 `solution-ref` 逐字节一致） | `clone_summary.txt` |
| 补丁后判分 | `bash verifier/run.sh` | **30 passed in 36.67s** | `evidence/clone/solution_patch.txt` |
| 还原 | `git checkout -- . ; git clean -fd core` | 回到 main 基线（仅忽略的 `.venv` 留存） | `clone_summary.txt` |
| 第二实现补丁 | `git apply --check alt/fix.patch && git apply alt/fix.patch` | 干净应用；`git diff --cached alt-ref -- core` 为空（core 树与 `alt-ref` 逐字节一致） | `clone_summary.txt` |
| 补丁后判分 | `bash verifier/run.sh` | **30 passed in 31.91s** | `evidence/clone/alt_patch.txt` |
| 规避补丁检查 | 在 solution 树应用状态下 `git apply --check evidence/evasion/evade-{1,2,3}.patch` | 三个均 exit 0 | `clone_summary.txt` |

## 3. 旧库、独立 oracle 与迁移字面量

`evidence/seed.json`（`python legacy/seed_legacy.py` 原始 stdout）：

```json
{"anchor": "2026-12-20T00:00:00Z", "base_lots": 114, "reservation_status_raw": {"Released": 51, "Reserved": 299, "cancelled": 49, "open": 300, "pending": 5, "picked": 150, "released": 350, "reserved": 1796}, "seed": 20261220, "source_rows": {"ledger": 20040, "lots": 134, "products": 34, "reservation_lots": 2930, "reservations": 3000, "warehouses": 5}, "sqlite": "legacy\\legacy.sqlite3"}
```

`evidence/oracle_expected.txt`（`evidence/tools/oracle_expected.py`：只用标准库 `sqlite3` 读旧库，
按 `TASK.md` §5.2–§5.3 规则独立重算，不读参考解、不连 PostgreSQL）：

```
warehouses 4 products 30 lots 114
dups {'lots': {'duplicate': 10, 'unknown_sku': 3, 'unknown_warehouse': 2, 'invalid_qty': 3, 'blank_lot_code': 2},
      'reservations': {'invalid_qty': 25, 'unknown_sku': 15, 'unknown_warehouse': 10,
                       'duplicate_idem': 10, 'duplicate_order_no': 5, 'unknown_status': 5}}
reservations 2930 status {'reserved': 2342, 'released': 441, 'picked': 147}
alloc pairs 2342 skipped_inactive 588 missing_alloc_lots 0 sum alloc 6732
reserved sum 6732 max reserved per lot 319 min lot qty 11
invariant violated []
lot LOT-0007-S1 reserved [(('LOT-0007-S1', 'SKU-007', 'WH-WEST'), 313)]
lot LOT-0008-H1 reserved [(('LOT-0008-H1', 'SKU-008', 'WH-WEST'), 80)]
lot LOT-0019-S1 reserved [(('LOT-0019-S1', 'SKU-019', 'WH-WEST'), 319)]
lot LOT-0030-H1 reserved [(('LOT-0030-H1', 'SKU-030', 'WH-SOUTH'), 96)]
sum active reservation qty 6732
```

这些字面量直接写进 `verifier/test_02_migration.py`（`IMPORTED` / `DUPLICATES` / `QUARANTINED` /
`skipped_inactive_allocations=588` / 四个批次占用值；`LOT-0007-H1` 等未被旧预留占用的批次值为 0），
期望值不是由参考解输出生成的快照。判分器另按 `ORDER BY id` 的行 id 断言旧库时间戳的 UTC epoch 毫秒值。

迁移报告（solution-ref 首次执行 stdout 最后一行，判分器 m2 逐键比对）：

```json
{
  "status": "up",
  "source_rows": {"warehouses": 5, "products": 34, "lots": 134, "reservations": 3000,
                  "reservation_lots": 2930, "ledger": 20040},
  "imported": {"warehouses": 4, "products": 30, "lots": 114, "reservations": 2930,
               "reservation_lots": 2342, "ledger": 20000},
  "duplicates_collapsed": {"warehouses": 1, "products": 2, "lots": 10, "reservations": 15, "ledger": 20},
  "quarantined": {"products": {"blank_sku": 2},
                  "lots": {"blank_lot_code": 2, "invalid_qty": 3, "unknown_sku": 3, "unknown_warehouse": 2},
                  "reservations": {"invalid_qty": 25, "unknown_sku": 15, "unknown_warehouse": 10, "unknown_status": 5},
                  "ledger": {"invalid_delta": 5, "invalid_kind": 5, "unknown_sku": 10}},
  "skipped_inactive_allocations": 588
}
```

## 4. 两套正确实现的机制差异（均 30/30）

| 面 | `solution-ref` | `alt-ref` |
|---|---|---|
| 预留互斥 | `pg_advisory_xact_lock(hashtext('stockloop-stock:sku|wh'))`，同组合全串行 | 按 FEFO 顺序对 `lots` 行 `SELECT ... FOR UPDATE`，去掉组合顾问锁 |
| 幂等 | 幂等键顾问锁 + 锁内重查 `reservations.idem_key`（唯一索引） | 唯一索引兜底：嵌套事务保存点内 INSERT，捕获 `IntegrityError` 后查行并按载荷比对 |
| 释放/出库抢占 | `Reservation.objects.select_for_update()` 后再改状态与批次 | `UPDATE ... WHERE id=%s AND status='reserved' RETURNING` 条件抢占 |
| 库存快照 | ORM 聚合 + Python 逐行累加可用量 | 单条条件聚合 SQL（`SUM(CASE WHEN ... GREATEST(...))`） |
| 台账分页 | `COUNT(*)` + `LEFT JOIN` 明细两条 SQL | 明细用 `COUNT(*) OVER ()` 一条 SQL 带总数，空页才补 count |
| 迁移并发锁 | 事务级 `pg_advisory_xact_lock(1889801)` | `LOCK TABLE migration_runs IN ACCESS EXCLUSIVE MODE` |
| 迁移写入 | Django `bulk_create` + `setval` | `cursor.executemany` 裸 SQL INSERT + `setval` |
| 判分 | 30 passed（36.19s） | 30 passed（31.33s） |

两实现在 `TASK.md` §6 的字段集/错误文案/分页与 §7 的业务口径上完全一致，验证了判分器
不绑定某一种锁或数据访问手法（AC4「不同正确实现均通过」）。

## 5. 判分器关键断言落点（示例行号）

| 断言 | 文件:行 |
|---|---|
| c2 SKU-002 `on_hand 80 / reserved 0 / available 60` | `verifier/test_01_contract.py:38-46` |
| m1 ORD 状态分布 `[("picked",147),("released",441),("reserved",2342)]` | `verifier/test_02_migration.py:40` |
| m1 LEG 台账 20000 行 | `verifier/test_02_migration.py:54` |
| m5 并发迁移状态 `["already_up","already_up","up"]` | `verifier/test_02_migration.py:138` |
| b5 FEFO `[("LOT-0005-B",30),("LOT-0005-A",10)]` | `verifier/test_03_business.py:112` |
| r1 并发 10×30：恰 3×201 / 7×409 | `verifier/test_04_concurrency.py:19` |
| r2 同键 10 并发：恰 1×201 / 9×200 | `verifier/test_04_concurrency.py:45` |
| r4 第二进程同键重放 200 | `verifier/test_04_concurrency.py:84` |
| r6 并发出库：恰 1×200 / 7×409 | `verifier/test_04_concurrency.py:136` |
| p1 台账查询 ≤4 条 SQL | `verifier/test_05_perf.py:21` |
| g3 旧库夹具 SHA-256 常量 | `verifier/test_06_guards.py:6-7` |

## 6. 版本与许可证

`evidence/versions.txt`：verified_at 2026-12-28；Python 3.13.14（主工作区）/ 3.10.11（克隆复验）；
Django 5.1.15；psycopg / psycopg-binary 3.3.11；pytest 9.2.0；pluggy 1.7.0；iniconfig 2.3.1；
packaging 26.4；Pygments 2.21.1；colorama 0.4.6；asgiref 3.14.0；sqlparse 0.6.1；tzdata 2026.6；
exceptiongroup 1.3.1；tomli 2.3.0；typing_extensions 4.15.0；PostgreSQL 17.6（127.0.0.1:5433）。
逐包许可证见 `SOURCES.md`（从 `.venv` 的 `importlib.metadata` 当场回读）。

## 7. 验收标准（工单）↔ 证据

| 工单 AC | 证据 |
|---|---|
| 1 一道完整的 Django + Postgres 重构迁移题（任务说明 / 初始 workspace / 参考解 / verifier 齐全） | `TASK.md`（§1–§12）；`main`：`stockloop/` + `core/`（基线 D1–D6）+ `legacy/`（旧 SQLite 单体）+ `verifier/` 9 文件 30 例 + 五份文档；`solution-ref`/`alt-ref` 两套实现；`solution/apply.patch`、`alt/fix.patch`；`MANIFEST.sha256` 固定受审提交 159b07d 为 75 项（快照 A 68 项，克隆复验时实测），2026-12-30 补证提交后为 84 项（见 §8） |
| 2 环境能独立启动并稳定复现 | 本文件 §1（六分支矩阵）与 §2（全新空目录 clone → 19F/11P → 补丁 → 30/30；Python 3.10.11 自动回退在线安装，Python 3.13.14 离线 wheel 安装两条路径都实测） |
| 3 verifier 独立设计、覆盖功能与回归、含正确性/性能 | 30 例分六组：契约 7 / 迁移 6 / 业务 6 / 并发 6 / 性能 2 / 回归 3；独立 oracle（`evidence/tools/oracle_expected.py` + 测试内字面常量）；用 `X-Stockloop-Queries` 计数；并发用例走真实 HTTP + 真实 PG 锁；不 import 被测模块 |
| 4 不完整实现与规避测试不通过；不同正确实现均通过 | 本文件 §1：main 19F/11P；evade-1 红 r1、evade-2 红 r2/r3/r4、evade-3 红 m3；solution-ref、alt-ref 各 30P；§4 机制差异表 |
| 5 附来源与授权说明 | `SOURCES.md`：数据全部合成（SEED=20261220）、代码原创、依赖版本与许可证逐包回读、LGPL 说明 |

## 8. 2026-12-30 订单消息 #6183 补证（不改变 30 例代码/判分器）

买家 bobo 在消息 #6183 要求：对照竞标原文 32 例标注合并/变更/缺失的两项；
补迁移行数及主键对平、旧接口 P95 对照的位置；给出固定提交的工程师独立复核范围、发现与结论。
逐条对照全文见 `BID-RECONCILIATION.md`（结论：原 32 例中 16 项在 StockLoop 交付中缺失、
16 项为 StockLoop 口径变更/补证，交付 30 例中另有 12 例为 StockLoop 新增；不能把 30/30
表述为 32 例已兑现 30 例）。本次提交不修改 `core/`、`verifier/`、`legacy/`、`stockloop/`、`vendor/`。

### 8.1 迁移行数及主键对平（新增证据位置）

- 全量逐 id 报告：`evidence/pk/pk_solution_ref.txt`、`evidence/pk/pk_alt_ref.txt`；
  生成脚本：`evidence/tools/pk_reconcile.py`。两套参考解分别在干净 clone 中重新
  `seed_legacy.py → manage.py migrate → manage.py migrate_legacy` 后运行，均 PASS。
- 实测：旧行数 warehouses 5 / products 34 / lots 134 / reservations 3000 / ledger 20040；
  新行数 4 / 30 / 114 / 2930 / 20000；丢失旧 id 1 / 4 / 20 / 70 / 40（合计 135，来自隔离与
  重复折叠，逐 id 列出）；新表 id 不在旧 id 集合 = 0；同 id 自然键/业务键不符 = 0。
  `reservation_lots` 按 `TASK.md` §12.4 为新自增 id 的重建表：旧 2930 行 → 新 2342 行、
  孤儿行 0（不保留旧主键，须与上面五张保留主键的表区分）。
- 既有位置：本文件 §3（行数/重复/隔离/报告）、`verifier/test_02_migration.py` m1/m2/m3/m6、
  `TASK.md` §12.4、`evidence/oracle_expected.txt`、`evidence/seed.json`；
  独立复核逐行逐字段比对见 `REVIEW.md` §4.3。

### 8.2 旧接口 P95 对照（新增证据位置）

- 报告：`evidence/perf/p95_old_vs_new.txt`；结构化数据：`evidence/perf/p95_old_vs_new.json`；
  测量脚本：`evidence/tools/p95_benchmark.py`。
- 方法：同一批请求依次打旧服务（`legacy/manage.py runserver 127.0.0.1:8220`，SQLite）与
  新服务（`manage.py runserver 127.0.0.1:8218`，solution-ref + PostgreSQL 17.6）；
  每端点 10 次预热 + 100 次计时，独立连接（Connection: close，与 harness 一致），
  p95 用 nearest-rank；覆盖 warehouses、products 分页/过滤、stock、reservation detail、
  ledger 分页/过滤，以及 POST reservations 与其 release（7 个接口；pick 因永久扣减库存
  不纳入延迟基准，正确性/并发由 r6 覆盖）。
- 实测：旧 P95 约 1.30–12.00 ms，新 P95 约 142.10–159.95 ms；逐端点 new/old 比值
  12.397–109.059，逐端点 P95 算术均值 old 4.696 ms / new 150.650 ms，比值 32.082。
  **未达到竞标原文 P1 的「P95 不超过旧服务 1.2 倍」**。本机 psycopg 一次新建连接实测
  中位 28.71 ms（20 次采样 26.85–132.47 ms），新服务 `CONN_MAX_AGE=0` 且 runserver 每请求
  新线程、每请求新建 PG 连接，旧服务是本地 SQLite；这是实际交付配置的实测差距，不是漏算。
- 交付 TASK §8 的性能口径是查询条数而非延迟：`verifier/test_05_perf.py` p1/p2 断言
  `X-Stockloop-Queries` ≤4/≤3，两套正确实现均通过。P95 基准是独立补证，**不计入 30 例**；
  是否把 P95≤1.2x 纳入 verifier 或做性能优化，需买家明确（见 `BID-RECONCILIATION.md` §9）。

### 8.3 固定提交的工程师独立复核（路径与范围）

- 复核对象固定提交：`159b07daaaba6eaed4bb0ca65855831c416015e0`（candidate；远程 main 同指）；
  复核时间 2026-12-28T23:00:03+08:00；结论 PASS（verdict=pass、round=1、defects=[]）。
- 路径：仓库根 `REVIEW.md`（复核报告原文，本次仅在文首加交付说明）；机器可读摘要
  `evidence/review/review.json`；源工作台材料为原任务目录 `tasks/p18898/review.md` 与
  `review.json`（本次未修改）。
- 范围：工单原文/五条 AC、交付仓库与固定提交、题包四件套、MANIFEST/匿名链接、真实 PG 17.6
  上六分支复跑、独立 oracle 逐行逐字段迁移对平、自建 10 组边界用例、来源授权与凭证扫描；
  复核报告未包含竞标原文 32 例逐条核对（本轮补做，见 `BID-RECONCILIATION.md`）。
- 发现：基线 19 failed/11 passed；solution-ref 30 passed；alt-ref 30 passed；evade-1 仅 r1 红、
  evade-2 红 r2/r3/r4、evade-3 仅 m3 红；独立 oracle 全表逐行 OK；10 组边界 10/10；
  MANIFEST 75/75（受审提交时）；无 critical/high/medium 缺陷，非阻断观察 3 条。
- 结论：固定提交 159b07d 的 StockLoop 题包 PASS；本次补证不改代码/判分器，原复核结论
  对代码与判分器继续有效；竞标 32 例缺口与 P95 未达 1.2x 为未关闭事项（`BID-RECONCILIATION.md` §9）。
