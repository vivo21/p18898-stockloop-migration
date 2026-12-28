# 构建轨迹（18898 stockloop，2026-12-28）

> 记录本题包从零构建的三轮过程与真实修复，不代替 `TASK.md`（契约）与 `EVIDENCE.md`（证据）。

## 第 1 轮：冻结题面与旧库夹具

1. 读单：工作台任务 p18898，ClawHunt 问题 18898「B5 重构迁移·Django + Postgres·专家」，
   交付物为一道完整题（任务说明 / 初始 workspace / 参考解 / verifier）并附来源授权。
2. 定题：合成 `stockloop` 多仓库存预留系统；旧系统为 SQLite 上的 Django 胖视图单体
   （`legacy/`），新系统为 PostgreSQL 上的 Django 5.1 分层实现（`stockloop/` + `core/`）。
3. 写 `legacy/seed_legacy.py`：SEED=20261220、锚点 2026-12-20T00:00:00Z；
   6 张旧表的源行数 5/34/134/3000/2930/20040，内置编码写法重复、完全重复、未知引用、
   非正数量、未知状态、时间表示混排等脏数据。
4. 用独立 oracle 脚本（只读 SQLite、按 TASK 规则重新推导）得到字面期望：
   导入 4/30/114/2930/2342/20000；重复折叠 1/2/10/15/20；隔离计数按表；
   `skipped_inactive_allocations=588`；活跃占用和 6732、最大单批次占用 319；
   并确认所有批次 `qty_reserved <= qty_on_hand`。
5. 首版种子把 SKU-007..030 的批次数量设偏小（最大占用 319 > 最小批次 207），
   oracle 检出后把批次数量上调到 700+，复跑 oracle 通过；这是本轮唯一一次数据口径返工。

## 第 2 轮：基线 + 判分器 + 参考解

1. 写 `core/models.py` + `0001_initial.py`（六张业务表 + `migration_runs`）、
   `core/queries.py`（X-Stockloop-Queries 中间件）、基线胖视图 `core/views.py`、
   半成品 `migrate_legacy.py`（只导主数据、把本地时间当 UTC、无报告/无锁）。
2. 写 `verifier/harness.py`（重建库 → 生成旧库 → Django 迁移 → 数据迁移 → 起停服 →
   HTTP/并发/DB 直查工具）与 6 个测试文件 30 例。
3. 基线首跑 8 通过 / 22 失败；定位到两处**判分器自身问题**：
   - `TRUNCATE` 用 `fetchall` 触发 psycopg「无结果集」异常，m5 直接崩并把后续业务组全部带红；
     改为 `execute` 后重跑，基线变为 19 红 / 11 绿，红集与 D1–D6 对应。
   - m5 清表后若候选实现并发迁移失败，会级联污染业务/性能组；m5 收尾改为「数据不完整则清空后
     单跑一次迁移」，只影响后续组起点，不改本用例结论。
4. 实现 `solution-ref`：`core/errors.py`、`core/serializers.py`、`core/services/{inventory,
   reservations,ledger,migration}.py`、薄 `views.py` 与薄命令。
   幂等锁顺序：幂等键顾问锁 → (sku,warehouse) 顾问锁 → 锁内重读幂等行/可用量/FEFO 分配；
   释放/出库：预留行 `SELECT FOR UPDATE` → 组合顾问锁 → 批次更新；迁移：事务级
   `pg_advisory_xact_lock(1889801)` + `bulk_create` + `setval`。
5. 参考解首跑 26 通过 / 4 失败：3 个为期望值未计入 m5 清表（c3/c6/c7 的库存与台账被清空），
   1 个为 p1 总台账数少算 b6 的 5 件出库；修正期望后 30/30（31.20s）。

## 第 3 轮：第二正确实现、规避样本与证据

1. 从 `solution-ref` 切 `alt-ref`，重写 4 个服务文件：
   - 库存快照改为单条条件聚合 SQL；
   - 预留改为对 FEFO 顺序的 lots 行 `SELECT ... FOR UPDATE`，去掉组合顾问锁；
   - 幂等改为唯一索引 + savepoint 捕获 `IntegrityError` 后按载荷比对返回；
   - 释放/出库改为 `UPDATE ... WHERE status='reserved' RETURNING` 条件抢占；
   - 台账改为 `COUNT(*) OVER ()` 单条窗口查询；
   - 迁移改为 `LOCK TABLE migration_runs IN ACCESS EXCLUSIVE MODE` + `cursor.executemany` 裸 SQL。
   首跑即 30/30（29.63s）。
2. 三个规避样本（均从 solution-ref 单点修改）：
   - `evade-1`：删预留的库存互斥锁（保留幂等键锁）→ 仅 r1 红（实测 9 个 201 超卖，29/30）；
   - `evade-2`：幂等键改进程内字典、预留行 `idem_key` 写 NULL → r2/r3/r4 红（27/30）；
   - `evade-3`：迁移解析本地时间时改用 UTC → 仅 m3 红（29/30）。
3. 调整 m6：删除与 m3 重复的 `picked_at` epoch 断言（状态与占用重算才是 m6 的靶），
   使 evade-3 精准只红 m3；solution/alt 复跑仍 30/30。
4. 生成补丁：`solution/apply.patch`、`alt/fix.patch`（main → 分支，仅 `core/`）；
   `evidence/evasion/evade-{1,2,3}.patch`（solution-ref → 分支，仅 `core/`）。
5. 最终矩阵（每分支独立从空库起跑）：main 19F/11P；solution-ref 30P；alt-ref 30P；
   evade-1 1F/29P；evade-2 3F/27P；evade-3 1F/29P。原始输出存 `evidence/runs/`。
6. 全新空目录 clone 复验（见 `EVIDENCE.md` §2）：main 基线 19F/11P → 打 `solution/apply.patch`
   → 30/30 → 还原后打 `alt/fix.patch` → 30/30；`MANIFEST.sha256` 逐文件校验通过。
7. 文档与清单：`TASK.md`、`README.md`、`EVIDENCE.md`、`SOURCES.md`、`SELF-CHECK.md`、
   本文件、`MANIFEST.sha256` 在本轮落盘；该轮提交只含文档/证据/补丁/清单，不改代码树。
