# stockloop 库存预留系统：Django 单体（SQLite）→ Django + PostgreSQL 分层迁移（专家 · 30 例 verifier）

> 单号 18898。仓库内全部数据为合成数据（SEED=20261220，锚点 `2026-12-20T00:00:00Z`），
> 不映射任何真实商品、仓库、订单或个人信息。判分器 30 例全部为程序化断言。

## 1. 题目背景

`stockloop` 是一个多仓库存预留服务。**旧系统**（`legacy/`）是一个跑在 SQLite 上的
Django 单体：所有接口写在一个 `views.py` 里、手写 SQL 语句、没有事务与约束；
批次有效期、状态取值、时间文本和编码格式都是历史遗留的混合写法。旧库导出
（`legacy/legacy.sqlite3`，由 `legacy/seed_legacy.py` 生成）里有重复批次、
脏状态、孤儿引用、带时区/不带时区混排的时间、显式重复的台账行。

**任务**：在 Postgres 目标库上完成这次「重构迁移」：

1. **保持对外契约**（路由、响应字段集、分页包络、错误体与错误文案）不变；
2. **代码分层**（视图只做参数解析与响应封装，业务规则收进 `core/services/`，参考解即此结构；
   判分不检查目录名，但缺陷位置决定了必须把并发与迁移逻辑集中收口）；
3. **数据迁移**：把旧 SQLite 的 6 张 `legacy_*` 表清洗、去重、隔离后迁入 Postgres 新表，
   按预留状态重建批次占用，输出迁移报告；重复执行幂等；并发执行只真正迁一次；
4. **修掉旧系统与基线新骨架里的缺陷**（见 §3）：并发超卖、内存幂等、释放不归还、
   过期批次误计可用、分配不看有效期、列表 N+1、时间与时区口径错误。

`main` 分支是初始 workspace：新项目骨架 + 30 例判分器 + 半成品迁移命令。
**考生在 `main` 基础上完成迁移与修复，使 `verifier/` 30 例全绿。**
参考解在 `solution-ref`，另一套机制不同的正确实现在 `alt-ref`（两套均 30/30），
三个典型规避样本在 `evade-1/2/3`。

## 2. 仓库结构与分支

```
TASK.md                    本文件（要求、契约、30 例说明、AC 映射）
README.md                  交付物索引、分支判分账与快速跑通
SOURCES.md                 来源与授权、依赖许可证
EVIDENCE.md                验收标准 ↔ 实测证据对照
SELF-CHECK.md              交付前自查记录
trajectory.md              构建轨迹
manage.py                  新系统入口（Django 5.1）
stockloop/                 Django 项目壳（settings/urls/wsgi）
core/                      新系统业务应用
  models.py                目标库六张业务表 + migration_runs
  migrations/0001_initial.py  目标 schema（六分支逐字节一致，考生不改表结构）
  queries.py               QueryCountMiddleware（X-Stockloop-Queries，考生不要移除）
  views.py                 HTTP 适配层；main 上是胖视图，参考解拆分到 services/
  errors.py / serializers.py  参考解新增：统一错误体与响应形状
  services/                参考解新增：inventory / reservations / ledger / migration
  management/commands/migrate_legacy.py   旧库 -> 新库数据迁移命令
legacy/                    旧系统（只读对照，判分期不启动）
  seed_legacy.py           生成 legacy/legacy.sqlite3（SEED=20261220，确定性）
  legacy_site/             旧 Django 单体（views.py 为契约对照与旧缺陷现场）
  manage.py                旧系统入口（SQLite）
verifier/                  判分器 9 文件 30 例（各分支逐字节一致）
  harness.py               重建库/旧库/迁移/起停服务/HTTP/并发驱动
  conftest.py              session 级编排 fixture
  test_01_contract.py      c1–c7
  test_02_migration.py     m1–m6
  test_03_business.py      b1–b6
  test_04_concurrency.py   r1–r6
  test_05_perf.py          p1–p2
  test_06_guards.py        g1–g3
  run.sh                   判分入口
requirements.txt / vendor/wheels/   锁定依赖 + 离线 wheel
solution/apply.patch       main -> solution-ref 参考解补丁（仅 main 分支）
alt/fix.patch              main -> alt-ref 第二正确实现补丁（仅 main 分支）
evidence/                  判分原始输出、克隆复验、规避补丁与台账（仅 main 分支）
MANIFEST.sha256            main 树逐文件 SHA-256（仅 main 分支）
```

分支：`main`（初始工程）｜`solution-ref`（参考解）｜`alt-ref`（第二正确实现）｜
`evade-1/2/3`（规避样本，均从 `solution-ref` 切出，补丁在 `evidence/evasion/`）。
`solution/apply.patch` 与 `alt/fix.patch` 只触及 `core/`，不含判分器、旧系统与文档。

## 3. main 的已知缺陷（D1–D6）

| 编号 | 现状（main） | 对应红例 |
|---|---|---|
| D1 | 预留「先读可用量、再写 qty_reserved」无事务无锁，并发下超卖 | r1 |
| D2 | 幂等键只在进程内字典 `_IDEM`，不落库；同键不同载荷也不报冲突 | r2 r3 r4 |
| D3 | 释放只改预留状态，不从 `lots.qty_reserved` 归还占用（额度泄漏） | b3 b6 r5 |
| D4 | 可用量与分配把已过期批次算进去，且按 `lot.id` 而不是最早到期优先 | c2 b4 b5 |
| D5 | 迁移只导入 warehouses/products/lots；无预留/占用/台账；不写报告 | m1–m6 |
| D6 | `/api/v1/ledger` 逐行查商品名与仓库名（N+1），无 `X-Stockloop-Queries` 余量 | p1 p2 |

## 4. 目标数据库 schema（`core/migrations/0001_initial.py`）

表结构由初始迁移建立，**考生不要改表结构**（六分支共用）。列与约束如下：

```
warehouses(id integer PK, code text UNIQUE, name text, city text)
products(id integer PK, sku text UNIQUE, name text, category text, unit text)
lots(id integer PK, lot_code text, sku text, warehouse_code text,
     qty_on_hand integer CHECK >= 0, qty_reserved integer DEFAULT 0 CHECK >= 0,
     expires_at timestamptz NULL, received_at timestamptz NOT NULL,
     UNIQUE (lot_code, sku, warehouse_code))
reservations(id bigint IDENTITY PK, order_no text UNIQUE, idem_key text UNIQUE NULL,
     sku text, warehouse_code text, qty integer CHECK > 0,
     status text CHECK IN ('reserved','released','picked'),
     created_at timestamptz, updated_at timestamptz,
     released_at timestamptz NULL, picked_at timestamptz NULL)
reservation_lots(id bigint IDENTITY PK, reservation_id bigint,
     lot_id integer, qty integer CHECK > 0, UNIQUE (reservation_id, lot_id))
ledger(id bigint IDENTITY PK, kind text CHECK IN ('inbound','pick'),
     sku text, warehouse_code text, lot_code text, delta integer,
     ref_no text, created_at timestamptz)
migration_runs(id bigint IDENTITY PK, direction text,
     report jsonb, started_at timestamptz, finished_at timestamptz)
```

索引：`lots(sku, warehouse_code)`、`reservations(sku, warehouse_code)`、`reservations(status)`、
`ledger(created_at, id)`、`ledger(sku, warehouse_code)`。
`order_no` 是业务单号（迁移保留旧单号，新预留为 `RSV-%06d`）。

## 5. 旧系统与数据迁移

### 5.1 旧库（`legacy/legacy.sqlite3`）

生成命令：`python legacy/seed_legacy.py`（固定种子 `SEED=20261220`，锚点 UTC `2026-12-20T00:00:00Z`）。
旧库 6 张表（无外键、无约束）：

| 旧表 | 源行数 | 说明 |
|---|---|---|
| `legacy_warehouses` | 5 | 4 个正式仓 + 1 行 ` wh-east ` 重复（同一仓的不同写法） |
| `legacy_products` | 34 | 30 个 SKU（`SKU-001`..`SKU-030`）+ 2 行重复写法（`SKU-005 `、`sku-005`）+ 2 行空白 sku |
| `legacy_lots` | 134 | 114 个合法批次 + 6 行编码写法重复 + 4 行完全重复 + 3 行未知 sku + 2 行未知仓 + 3 行非正数量 + 2 行空批次号 |
| `legacy_reservations` | 3000 | 2930 行合法 + 70 行脏行（见下） |
| `legacy_reservation_lots` | 2930 | 每个合法预留一行；其中 588 行属于 released/picked 预留 |
| `legacy_ledger` | 20040 | 20000 行合法 + 20 行完全重复 + 10 行未知 sku + 5 行未知 kind + 5 行方向错误 |

关键测试数据（迁移后直接查库的字面期望）：

- `SKU-001`（WH-EAST）三个批次：`LOT-0001-A`(50, 2027-01-05)、`LOT-0001-B`(30, 2027-02-10)、
  `LOT-0001-C`(40, 无到期)；`SKU-002`（WH-EAST）：`LOT-0002-A`(20, 2026-12-01 已过期)、
  `LOT-0002-B`(60, 2027-01-10)；`SKU-003`：`LOT-0003-A`(100, 2027-03-01)；
  `SKU-004`：`LOT-0004-A`(40, 2027-01-20)、`LOT-0004-B`(40, 2027-02-20)；
  `SKU-005`：`LOT-0005-A`(30, 2027-03-05)、`LOT-0005-B`(30, 2027-01-25)（**id 顺序与到期日相反**）；
  `SKU-006`：`LOT-0006-A`(80, 2027-01-15)、`LOT-0006-B`(40, 2027-02-15)。
- `SKU-007`..`SKU-030` 各有一个主仓（3 个批次）与一个次仓（1 个批次），
  旧预留只引用这些 SKU/批次。旧库给这些批次的 `qty_on_hand` 足够大，
  重建的 `qty_reserved` 不会超过 `qty_on_hand`（最大单批次占用 319）。

### 5.2 清洗、去重与隔离规则

编码归一：`strip()` 后转大写（商品 sku、仓库 code、批次的 sku/warehouse_code 均适用；
`lot_code` 只做 `strip()`）。重复自然键**保留 id 最小（最早）的一行**，其余计入
`duplicates_collapsed`，**不算** `quarantined`。坏数据不落库，按原因计入 `quarantined`。
校验顺序与原因名固定如下（按此顺序判定，命中即停）：

| 表 | 判定顺序 | `quarantined` 原因 |
|---|---|---|
| warehouses | code 为空 -> 重复自然键 | `blank_code` |
| products | sku 为空 -> 重复自然键 | `blank_sku` |
| lots | lot_code 去空白后为空 -> sku 不在 products -> warehouse 不在 warehouses -> `qty_on_hand is None or <= 0` -> 重复 `(lot_code, sku, warehouse_code)` | `blank_lot_code` `unknown_sku` `unknown_warehouse` `invalid_qty`（重复计 `duplicates_collapsed`） |
| reservations | `qty is None or <= 0` -> sku 未知 -> warehouse 未知 -> 状态归一失败 -> `order_no` 为空或重复 -> `idem_key` 非空且重复 | `invalid_qty` `unknown_sku` `unknown_warehouse` `unknown_status`（重复计 `duplicates_collapsed`） |
| ledger | sku 未知 -> warehouse 未知 -> kind 非 `inbound`/`pick` -> delta 方向非法（inbound 必须 >0，pick 必须 <0）-> 与更早行完全重复（kind/sku/wh/lot_code/delta/ref_no/created_at 相同） | `unknown_sku` `unknown_warehouse` `invalid_kind` `invalid_delta`（重复计 `duplicates_collapsed`） |
| reservation_lots | 预留未被导入 -> qty 非正 -> 预留状态非 `reserved`（计入 `skipped_inactive_allocations`，不是隔离）-> 找不到 `(lot_code, 预留的 sku, 预留的 warehouse_code)` 对应批次 -> 同 `(reservation, lot)` 累加 | `orphan_reservation` `invalid_qty` `unknown_lot` |

状态归一：`reserved` / `Reserved` / `RESERVED` / `open` → `reserved`；
`released` / `Released` / `RELEASED` / `cancelled` → `released`；`picked` / `PICKED` → `picked`；
其他（如 `pending`）→ `unknown_status`。`idem_key` 为空串按无值处理。

### 5.3 预留占用重建

`reservation_lots` 只为**导入后状态为 `reserved`** 的预留重建（释放/出库预留的历史占用
不迁入，计入 `skipped_inactive_allocations`）。随后：

- 每个批次的 `qty_reserved` = 所有状态为 `reserved` 的**导入预留**在该批次上的
  `reservation_lots.qty` 之和（同一个 `(reservation, lot)` 多条旧占用先累加）；
- 不变量：`0 <= qty_reserved <= qty_on_hand`；
- `reservation_lots` 导入行数 2342，数量和 6732；`skipped_inactive_allocations` 588；
- 典型字面值：`LOT-0007-S1`(SKU-007/WH-WEST)=313、`LOT-0008-H1`=80、
  `LOT-0019-S1`=319、`LOT-0030-H1`=96。

### 5.4 时间口径

- 旧库时间文本两种形态：以 `Z` 结尾的按 UTC 解析；
  **不带时区的按 Asia/Shanghai 解析**（旧系统部署时区），统一存成 UTC `timestamptz`。
- 迁移后所有输出时间为 `YYYY-MM-DDTHH:MM:SSZ`（UTC、秒级截断）。
- 字面期望（UTC epoch 毫秒）：批次 1 `received_at` = 锚点 − 1 小时；批次 4 = 锚点 − 4 小时；
  预留 4 `created_at` = 锚点 + 4 分钟、`updated_at` = 锚点 + 34 分钟；
  预留 5 `created_at` = 锚点 + 5 分钟；预留 16（released）`released_at` = 锚点 + 56 分钟；
  预留 1 `updated_at` = 锚点 + 31 分钟。`expires_at` 为 NULL 时保持 NULL。

### 5.5 `migrate_legacy` 命令契约

- 命令：`python manage.py migrate_legacy`；读取 `settings.STOCKLOOP_LEGACY_DB`
  （默认 `legacy/legacy.sqlite3`，由 `legacy/seed_legacy.py` 生成；判分器每次先重生成）。
- **首次执行**：在一个事务内完成全部 6 张表的导入，并：
  - 向 `migration_runs` 写一条 `direction='up'` 记录（`report` 为下方报告对象，
    `started_at`/`finished_at` 非空）；
  - 把 `reservations.id` 与 `ledger.id` 的序列推进到 `MAX(id)`（新预留/新台账 id 必须大于已导入最大 id）；
  - stdout **最后一行**是单行 JSON：`{"status":"up", ...报告字段...}`，退出码 0。
- **再次执行**：不产生任何 DDL/DML、不新增 `migration_runs` 行，
  stdout 单行 JSON `{"status":"already_up",...}`，退出码 0。
- **并发执行**：同时拉起多个进程时，只有一个真正迁移（stdout `"status":"up"`），
  其余等锁后返回 `"already_up"`；全部退出码 0；最终数据与单次执行相同，
  `migration_runs` 中 `direction='up'` 恰好 1 行。实现可用 PG 顾问锁或表锁，任选。
- **报告对象**（首次执行 stdout 与 `migration_runs.report` 同口径，键固定）：

```json
{
  "status": "up",
  "source_rows": {"warehouses": 5, "products": 34, "lots": 134,
                  "reservations": 3000, "reservation_lots": 2930, "ledger": 20040},
  "imported": {"warehouses": 4, "products": 30, "lots": 114,
               "reservations": 2930, "reservation_lots": 2342, "ledger": 20000},
  "duplicates_collapsed": {"warehouses": 1, "products": 2, "lots": 10,
                           "reservations": 15, "ledger": 20},
  "quarantined": {
    "products": {"blank_sku": 2},
    "lots": {"blank_lot_code": 2, "invalid_qty": 3, "unknown_sku": 3, "unknown_warehouse": 2},
    "reservations": {"invalid_qty": 25, "unknown_sku": 15, "unknown_warehouse": 10,
                     "unknown_status": 5},
    "ledger": {"invalid_delta": 5, "invalid_kind": 5, "unknown_sku": 10}
  },
  "skipped_inactive_allocations": 588
}
```

`duplicates_collapsed` 中各表数值 = 因自然键重复而跳过的行数（reservations 的
`duplicate_idem` 10 + `duplicate_order_no` 5 合计 15）；`quarantined` 只放非零原因
（空表/零值可省略，判分按非零项比对）。导入状态分布：reserved 2342 / released 441 / picked 147。
被隔离的脏行（如预留 id 2901–2970、批次 id 125–134、台账 id 20021–20040）不得出现在新表。

## 6. 接口契约

服务地址 `http://127.0.0.1:8218`。全部 JSON；时间统一 UTC `YYYY-MM-DDTHH:MM:SSZ`。
所有响应（含错误）都带 `X-Stockloop-Queries` 请求头（本请求 SQL 条数，由 `core.queries` 中间件计算）。
**考生不要改路由、响应字段集、错误文案与分页包络。**

### 6.1 通用口径

- 错误体：业务错误 `{"error":"<code>","detail":"<中文>"}`（`insufficient_stock` 另带 `available`）；
  校验失败 `422 {"error":"validation_failed","fields":[{"field":"…","message":"…"}]}`（顶层恰 2 键）。
- 错误码与 `detail`（固定文案）：
  `sku_not_found`(404) 商品不存在；`warehouse_not_found`(404) 仓库不存在；
  `reservation_not_found`(404) 预留不存在；`insufficient_stock`(409) 库存不足（带 `available` 整数）；
  `idem_conflict`(409) 幂等键已被不同请求使用；`already_released`(409) 预留已释放；
  `already_picked`(409) 预留已出库。
- 校验消息（固定文案）：必填缺失 `此字段必填`；qty `必须为正整数`；
  idem_key `必须为非空字符串，最长 64 个字符`；page `必须为正整数`；
  page_size `必须在 1 到 100 之间`；q `最长 50 个字符`；kind `必须是 inbound 或 pick`。
- 分页：`page` 为 1..1000000 的整数（缺省 1）；`page_size` 为 1..100 的整数（缺省 20）；
  非整数/越界 → 422。包络固定 5 键 `{items,page,page_size,total,total_pages}`，
  `total_pages = ceil(total / page_size)`；越界页 200 且 `items: []`。
- 不存在的路径 → `404 {"error":"not_found","detail":"接口不存在"}`；
  路径存在但方法不对 → `405 {"error":"method_not_allowed"}`（只有 `error` 一个键）。
- 未知/非正整数预留 id → `404 reservation_not_found`。

### 6.2 端点

| # | 方法与路径 | 请求 | 成功响应 |
|---|---|---|---|
| 1 | `GET /api/v1/warehouses` | — | `200 {"items":[{id,code,name,city}]}`，按 id 升序，恰 4 条：WH-EAST 华东仓 上海 / WH-SOUTH 华南仓 广州 / WH-NORTH 华北仓 北京 / WH-WEST 西部仓 成都 |
| 2 | `GET /api/v1/products` | `page, page_size, q?` | `200` 包络；items 按 `sku, id` 升序；每项恰 5 键 `{id,sku,name,category,unit}`；`q` 去空白后对 `sku`/`name` 做不区分大小写包含匹配（`筛选后 total` 同口径）；`q` 原文长度 >50 → 422；`total` 30、`total_pages` 3（size=10） |
| 3 | `GET /api/v1/stock/<sku>?warehouse=<code>` | — | `200`，恰 5 键 `{sku,warehouse,on_hand,reserved,available}`（口径见 §7.1）；未知 sku → 404 `sku_not_found`；缺失/未知 warehouse → 404 `warehouse_not_found` |
| 4 | `POST /api/v1/reservations` | `{sku, warehouse, qty, idem_key?}` | 新建 `201`，幂等重放 `200`；恰 7 键 `{id,order_no,sku,warehouse,qty,status,created_at}`；`order_no="RSV-%06d" % id`；拒绝见 §7.2 |
| 5 | `GET /api/v1/reservations/<id>` | — | `200`，恰 11 键 `{id,order_no,sku,warehouse,qty,status,idem_key,created_at,updated_at,released_at,picked_at}`；`idem_key`/未发生的时间为 `null` |
| 6 | `POST /api/v1/reservations/<id>/release` | — | `200`，恰 4 键 `{id,order_no,status:"released",released_at}`；重复释放 200 且 `released_at` 不变；已出库 → 409 `already_picked` |
| 7 | `POST /api/v1/reservations/<id>/pick` | — | `200`，恰 5 键 `{id,order_no,status:"picked",picked_at,qty}`；已释放 → 409 `already_released`；已出库 → 409 `already_picked` |
| 8 | `GET /api/v1/ledger` | `page, page_size, sku?, warehouse?, kind?` | `200` 包络；items 按 `created_at DESC, id DESC`；每项恰 10 键 `{id,kind,sku,warehouse,lot_code,delta,ref_no,created_at,product_name,warehouse_name}`；`kind` 仅允许 `inbound`/`pick`，否则 422；`product_name` 取 `products.name`，`warehouse_name` 取 `warehouses.name`；未知 sku/warehouse 过滤返回空 200 |

说明：字段集「恰 N 键」指顶层或列表项键集合必须**完全相同**，多一个、少一个都算失败。

### 6.3 预留创建校验顺序（固定）

1. 请求体必须是 JSON 对象（否则 422，field `body`）；`sku`/`warehouse` 必须是非空字符串
   （去空白后非空）；`qty` 必须是非 bool 的正整数；`idem_key` 若出现则必须是非空字符串且长度 1..64。
   一次收集全部字段错误后返回 422。
2. 校验通过后按 `strip()` 后的 `sku`/`warehouse` 精确匹配：sku 不存在 → 404 `sku_not_found`；
   warehouse 不存在 → 404 `warehouse_not_found`。
3. 幂等：若 `idem_key` 已有预留，且 `(sku, warehouse, qty)` 完全相同 → 返回 `200` 与该预留
   当前记录的创建响应形状（`id/order_no/created_at/status` 取当前库值）；任一字段不同 →
   `409 idem_conflict`（不改动原预留）。**幂等键必须持久化在数据库**（进程重启或另一台服务
   收到同键请求仍要命中，见 r4）。
4. 可用量不足 → `409 insufficient_stock`，`available` 为当前可用量。
5. 成功：创建预留（`status="reserved"`）、按 §7.3 分配批次、递增批次 `qty_reserved`，
   返回 201。

## 7. 业务口径

### 7.1 可用量（stock 与预留共用）

`on_hand = Σ lots.qty_on_hand`（该 sku+warehouse 的全部批次，含过期）；
`reserved = Σ lots.qty_reserved`；
`available = Σ max(qty_on_hand − qty_reserved, 0)`，**只统计未过期批次**
（`expires_at IS NULL OR expires_at > now()`）。预留校验必须使用同一口径。
例：`SKU-002`/WH-EAST 迁移后 `on_hand=80, reserved=0, available=60`（20 件过期批次不计入可用）。

### 7.2 预留与并发

- 校验顺序见 §6.3。
- 并发不变量：对同一 `(sku, warehouse)` 同时发起预留时，成功数量与批次扣减必须等价于某个串行顺序：
  `available` 永不小于 0，任何批次 `qty_reserved <= qty_on_hand`，成功笔数 = floor(初始可用 / qty)。
  例：`SKU-003`/WH-EAST 可用 100，10 个并发请求各预留 30 → 恰 3 个 201、7 个 409，
  最终 `reserved=90, available=10`。
- 同 `(sku, warehouse)` 的预留、释放、出库必须互斥（行锁/顾问锁/条件更新任选），
  不同组合可并行；锁顺序不得导致死锁（测试会并发压同一预留的 release/pick）。

### 7.3 FEFO 分配

只从未过期批次中分配，按 `expires_at ASC NULLS LAST, id ASC` 依次取满
`min(qty_on_hand − qty_reserved, 剩余所需)`；每笔分配写一行 `reservation_lots`。
例：`SKU-005`/WH-EAST 批次 id 顺序 A(2027-03-05)、B(2027-01-25)；预留 40 → B 30 + A 10。

### 7.4 释放

- `status=reserved` → 置 `released`、`released_at=now`、`updated_at=now`；
  按该预留的 `reservation_lots` 逐批**归还** `qty_reserved`（`qty_reserved -= qty`）；
  `reservation_lots` 历史行保留。
- 重复释放（已 `released`）→ 200，`released_at` 保持原值，库存不再变化。
- 已 `picked` → 409 `already_picked`，不改库存。
- 同一预留并发释放 8 次：全部 200、`released_at` 相同、库存只归还一次。

### 7.5 出库

- `status=reserved` → 置 `picked`、`picked_at=now`、`updated_at=now`；
  对每个占用批次：`qty_on_hand -= qty`、`qty_reserved -= qty`，并写一条台账
  （`kind='pick'`、`delta=-qty`、`ref_no=order_no`、`created_at=now`，每批次一行）。
- 已 `released` → 409 `already_released`；已 `picked` → 409 `already_picked`；均不改库存。
- 同一预留并发出库 8 次：恰 1 个 200、7 个 409，库存与台账只生效一次。

## 8. 性能口径

- 每个 API 响应都带 `X-Stockloop-Queries`（本请求 SQL 条数，含计数查询；中间件已提供）。
- `GET /api/v1/ledger?page=1&page_size=50` 的 `X-Stockloop-Queries` **≤ 4**
  （不得逐行查商品名/仓库名；JOIN、窗口函数均可）。
- `GET /api/v1/ledger?kind=inbound&page=2&page_size=20` **≤ 4**。
- `GET /api/v1/products?page=1&page_size=20` **≤ 3**。

## 9. verifier 30 例

判分入口 `bash verifier/run.sh`（或 `.venv` 下 `python -m pytest verifier -v`）。
`verifier/harness.py` 每次从「DROP/CREATE DATABASE stockloop」起跑：
`legacy/seed_legacy.py` → `manage.py migrate` → `manage.py migrate_legacy` → 起 `runserver 127.0.0.1:8218 --noreload`；
全部用例按文件顺序串行；r4 另起第二个实例 127.0.0.1:8219 验证跨进程幂等。

| 组 | 例 | 断言要点 |
|---|---|---|
| 契约（7） | c1 仓库/商品列表契约 | 仓库 4 条、字段集与顺序；商品包络 5 键、total 30 / total_pages 3、SKU 升序、item 5 键、首页 SKU-001..010、第 3 页 SKU-021..030 |
| | c2 库存口径与过期排除 | SKU-001 `120/0/120`；SKU-002 `80/0/60`；未知 sku/warehouse 的 404 错误体与文案；缺 warehouse 即 warehouse_not_found |
| | c3 创建与详情契约 | 创建 201 的 7 键、`order_no=RSV-%06d%id`、时间格式；详情 11 键、`idem_key/released_at/picked_at` 为 null、`created_at` 一致 |
| | c4 错误体与校验 | 空体 422 三字段；qty 非法/0、idem 65 字符/空串的字段与文案；未知 sku/warehouse 404；非数字与不存在预留 404；page=0&page_size=101 两字段；kind=bogus；未知路径 404 |
| | c5 过滤与分页边界 | `q=SKU-030` 命中 1、`q=螺母` 命中 SKU-002、无结果 total 0/items []/total_pages 0、page=99 空 items 且 total 30、q 51 字符 422 |
| | c6 台账契约与排序 | 新建并出库后按 sku+warehouse+kind 查台账：包络、item 10 键、`delta=-3`、`lot_code=LOT-0006-A`、`ref_no=order_no`、商品名/仓库名正确、时间格式；kind 非法 422；page=-1 422 |
| | c7 空幂等键与编号 | 两次无 idem 创建都 201、id 不同、`order_no=RSV-%06d%id`、详情 `idem_key=null` |
| 迁移（6） | m1 导入行的数量与集合 | warehouses 4 / products 30（SKU-005 恰 1 行）/ lots 114（无 SKU-999、WH-XXX、非正数量、空批次号）/ reservations 按 `ORD-%`：reserved 2342、released 441、picked 147（合计 2930，id 2901–2970 不存在）/ 占用 2342 行、数量和 6732 / ledger 按 `LEG-%`：inbound 10000、pick 10000、合计 20000 / `migration_runs` up 恰 1 行 |
| | m2 迁移报告（字面量） | 首次 stdout 最后一行 JSON `status=up` 且 `imported` 与报告一致；`migration_runs.report` 的 `source_rows`/`imported`/`duplicates_collapsed`/`quarantined`（非零项）/`skipped_inactive_allocations=588` 与 §5.5 完全一致；started_at/finished_at 非空 |
| | m3 时区与时间戳 | 批次 1/4 的 received_at、expires_at；预留 4/5 的 created_at、预留 4 updated_at、预留 16 released_at/picked_at、预留 1 updated_at 的 UTC epoch 毫秒值（见 §5.4）；psycopg 返回 aware datetime |
| | m4 重复执行幂等 | 第二次命令 exit 0、stdout `status=already_up`；7 张表行数与 `migration_runs` 不变 |
| | m5 并发迁移串行化 | 清空新表后 3 个 `manage.py migrate_legacy` 同时启动：全部 exit 0；stdout 状态排序为 `already_up, already_up, up`；最终 lots 114 / ORD 预留 2930 / 占用 2342 / LEG 台账 20000 / up 记录恰 1；若并发结果不完整，用例收尾会清空并单跑一次，保证后续业务组起点一致 |
| | m6 状态归一与占用重算 | 预留 1/4 为 reserved 且 idem 保留；16 为 released（released_at 非空、picked_at 空）；2979 为 picked（picked_at 非空）；2951/2961/2966/2970 不存在；预留 16/2979 无占用行；`LOT-0007-S1=313 / LOT-0008-H1=80 / LOT-0019-S1=319 / LOT-0030-H1=96`；全部批次 `qty_reserved == 活跃 ORD 预留占用之和` 且 `<= qty_on_hand`；新建预留（SKU-030/WH-SOUTH qty1）id > 3000 且单号合规 |
| 业务（6） | b1 预留扣减 | SKU-001 预留 20：库存 `120/20/100`、占用 `LOT-0001-A` 20、其余批次 0、状态 reserved |
| | b2 出库扣减与台账 | 再预留 15（库存 `120/35/85`）→ 出库 200 的 5 键、库存 `105/20/85`、`LOT-0001-A` 变 `(35,20)`、台账恰 1 行 `pick/ -15 / LOT-0001-A / ref_no`、预留 status picked |
| | b3 释放归还一次 | 预留 10 → 库存 `105/30/75`；释放 200 的 4 键、库存 `105/20/85`、批次 `(35,20)`；重复释放 200 且 released_at 相同、库存不变 |
| | b4 过期批次 | SKU-002 库存 `80/0/60`；预留 61 → 409 `{error,detail,available:60}` 且无新建；预留 60 → 200/201 占用只落在 `LOT-0002-B`，过期批次 `LOT-0002-A` qty_reserved=0；库存 `80/60/0` |
| | b5 FEFO | SKU-005 预留 40 → 占用 `LOT-0005-B` 30 + `LOT-0005-A` 10（到期日升序）；两批次 qty_reserved 30/10；库存 `60/40/20` |
| | b6 释放/出库状态机 | 出库后释放 → 409 already_picked 文案；重复出库 → 409 already_picked；释放后再出库 → 409 already_released；重复释放 200 同 released_at；库存只归还一次 |
| 并发（6） | r1 并发不超卖 | SKU-003 可用 100，10 线程各 30：恰 3×201、7×409（insufficient_stock 且 available≥0）；库存 `100/90/10`；预留 3 行、占用 90、`LOT-0003-A`=(100,90)、全表无 `qty_reserved>qty_on_hand` |
| | r2 同键并发 | SKU-004 同幂等键 10 线程各 5：恰 1×201、9×200，id/order_no/created_at 完全一致；库内该键恰 1 行、qty 5、reserved；批次 A qty_reserved=5 |
| | r3 同键不同载荷 | 先 201（qty5），再同键 qty7 → 409 idem_conflict 文案；同键换仓库 → 409；库内该键 1 行、原行不变；SKU-005 批次 A=15、B=30 |
| | r4 跨进程幂等 | 第二个服务实例（8219）：同键同载荷 → 200 同 id/order_no/created_at；同键改 qty → 409 idem_conflict；库内该键 1 行、批次 A=10 |
| | r5 并发释放一次 | 预留 SKU-005 qty10 → 库存 `60/55/5`；8 线程释放：全 200、released_at 唯一、4 键契约；库存 `60/45/15`、批次 A=15/B=30；再释放同 released_at、库存不变、状态 released |
| | r6 并发出库一次 | 预留 SKU-006 qty20 → 库存 `120/20/100`；8 线程出库：恰 1×200（5 键、qty20）、7×409 already_picked；库存 `100/0/100`、`LOT-0006-A`=(60,0)、B 仍 40、台账恰 1 行 `-20` |
| 性能（2） | p1 台账无 N+1 | `GET /ledger?page=1&page_size=50`：items 50、total=20003（20000 旧台账 + b2/b6/r6 三次出库）、X-Stockloop-Queries ≤4、item 键与商品名/仓库名非空、首项为最新出库、首页含 47 条 LEG- 台账且 id 降序 |
| | p2 过滤与商品查询上界 | `kind=inbound&page=2&page_size=20`：total 10000、total_pages 500、items 20 全 inbound 且 delta>0、查询 ≤4、按 `(created_at,id)` 降序；`products?page=1&page_size=20` 20 条、查询 ≤3 |
| 回归（3） | g1 空幂等键可重复 | SKU-005 两次无 idem 同载荷都 201、id 不同、库内 `idem_key IS NULL`；库存 reserved +4 / available −4 |
| | g2 方法与 404 口径 | 未知路径 404 文案；POST /warehouses、GET /reservations、DELETE /products → 405 `{"error":"method_not_allowed"}`；page=x 422；预留 id 0 → 404 |
| | g3 旧库夹具未改动 | `legacy/seed_legacy.py`（SHA-256 前缀 `3df641d1`）与 `legacy/legacy_site/views.py`（前缀 `2381043d`）与基线常量一致 |

## 10. 环境与运行

- 已验证环境：Python 3.13.14、Django 5.1.15、psycopg 3.3.11、pytest 9.2.0、
  PostgreSQL 17.6（`127.0.0.1:5433`，用户 `postgres` / 口令 `clawhunt123`，库 `stockloop`）。
  `STOCKLOOP_DB_HOST/PORT/USER/PASSWORD/NAME` 可覆盖连接参数。
- 安装：`bash verifier/run.sh` 会按需建 `.venv`（优先 `vendor/wheels` 离线安装，wheel 不匹配时回退在线安装）
  然后跑 30 例；手动分步：

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install --no-index --find-links vendor/wheels -r requirements.txt
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe legacy/seed_legacy.py
.venv/Scripts/python.exe manage.py migrate_legacy
.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8218 --noreload
```

- 判分入口：`bash verifier/run.sh`（自带空库重建、旧库重生成、Django 迁移、数据迁移、
  起服 8218、串行 30 例、结束停服；要求 8218/8219 端口空闲）。
- 旧系统对照（只读，判分期不启动）：`python legacy/manage.py runserver 127.0.0.1:8220`。
- 判分器不 import 被测应用模块，只通过 `manage.py`、HTTP 与 PostgreSQL 直查断言。

## 11. 验收标准（工单 AC）↔ 本题落点

| 工单 AC | 本题落点 |
|---|---|
| 1. 一道完整的「Django + Postgres·重构迁移」题：任务说明、初始 workspace、参考解、verifier 齐全 | 本文件（§1–§10）；`main`（Django 项目 + `core/` + `legacy/` + `verifier/` 9 文件 30 例 + `TASK/README/EVIDENCE/SOURCES/SELF-CHECK`）；`solution-ref`、`alt-ref` 两套参考实现；`solution/apply.patch`、`alt/fix.patch` |
| 2. 环境能独立启动并稳定复现 | `EVIDENCE.md` §2：全新空目录 clone → 30 例与六分支矩阵、离线 wheel 安装、建库/迁移/起服全自动；本机 `bash verifier/run.sh` 实测 |
| 3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互 | §9 六组 30 例：契约 7 / 迁移 6 / 业务 6 / 并发 6 / 性能 2 / 回归 3；全部程序化断言；独立 oracle（判分器自己订阅约常量、直查 SQLite/PG）；性能用 `X-Stockloop-Queries` 计数；工程师独立复核见 `REVIEW.md`（固定提交 159b07d，PASS），竞标原文 32 例对照与 P95/主键补证见 `BID-RECONCILIATION.md` |
| 4. 不完整实现与规避测试不通过；不同正确实现均通过 | `EVIDENCE.md` §1：`main` 19 红/11 绿；`solution-ref`、`alt-ref` 各 30/30；`evade-1` 恰红 r1、`evade-2` 红 r2/r3/r4、`evade-3` 恰红 m3；两套正确实现机制不同（顾问锁+ORM/`bulk_create` vs 行锁+条件 UPDATE+裸 SQL） |
| 5. 附来源与授权说明 | `SOURCES.md`（全部数据合成、代码原创、依赖许可证逐包列明） |

## 12. 偏差与边界说明

1. **无前端页面**：工单技术栈为 Django + Postgres、难度专家、主题「重构迁移」，
   本题定位为后端数据迁移与并发正确性题，交付物为 API + 数据迁移 + verifier；
   不包含页面 UI，因此不存在界面截图类证据（SOP §4.3 的截图闸门不适用，见 `SELF-CHECK.md`）。
2. **旧系统仅作契约对照**：`legacy/` 可运行（SQLite），保留了旧系统的实现毛病
   （过期批次计入可用、按 id 分配、进程内幂等、列表 N+1、时间不做时区换算）；
   判分期不启动旧服务，新实现不得转发到旧服务。
3. **旧库时间文本**：不带时区的时间按 Asia/Shanghai 解释，是本题明确的迁移修正口径
   （不是契约冻结项）；对外响应形状仍与旧系统一致。
4. **迁移后主键**：新表保留旧库主键（warehouses/products/lots/reservations/ledger）；
   `reservation_lots` 使用新自增 id；`reservation_lots` 只为 reserved 预留重建。
5. **`reservation_lots` 历史行**：释放/出库后占用行保留在表中作历史，不再计入
   `lots.qty_reserved`（活跃占用 = 状态为 reserved 的预留的占用行之和）。
6. **并发用例的精确计数依赖本机时序**：r1/r2/r5/r6 的「恰 N 个成功」是正确实现的不变量；
   `evade-1` 的失败数会随并发时序变化（两轮实测分别为 9 个和 6 个 201），但必然违反 r1。
