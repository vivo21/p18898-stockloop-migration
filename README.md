【18898 stockloop 库存预留系统：Django 单体（SQLite）→ Django + PostgreSQL 分层迁移】delivering / 2026-12-28

`stockloop` 是一道 Django + PostgreSQL 的重构迁移题包：初始 workspace 是跑在 SQLite 上的
Django 胖视图单体 + 半成品迁移命令；要求保持 8 个 HTTP 接口的字段/错误/分页契约，
把旧库 6 张表清洗、去重、隔离后迁入规范化的 PostgreSQL 新表（幂等、并发只迁一次、带报告），
并修掉并发超卖、内存幂等、释放不归还、过期批次误计可用、分配不看有效期、列表 N+1。
`main` 是带六类缺陷（D1–D6，见 `TASK.md` §3）的初始工程 + 30 例判分器；
`solution-ref`（顾问锁 + ORM/bulk_create）与 `alt-ref`（行锁 + 条件 UPDATE + 窗口计数 + 表锁裸 SQL）
是两套机制不同的正确实现，均 30/30；`evade-1/2/3` 是三个规避样本，各自被对应断言精准拦下。

任务说明、完整契约、迁移规则与 30 例逐条口径以 `main` 的 `TASK.md` 为准；
证据链见 `EVIDENCE.md`；来源与许可证见 `SOURCES.md`；自查见 `SELF-CHECK.md`；
固定提交的工程师独立复核见 `REVIEW.md`；竞标原文 32 例与交付 30 例的逐条对照见
`BID-RECONCILIATION.md`（2026-12-30 订单消息 #6183 补证）。

## 分支一览（实测，2026-12-28）

| 分支 | 完整 commit | 内容 | 判分（本轮实测） |
|---|---|---|---|
| `main` | `230377406eb33cb4a1af11afff5c98eaab881197`（基线代码；其后提交仅文档/证据/补丁/清单） | 初始 workspace（D1–D6）+ 30 例判分器 | **11 passed / 19 failed** |
| `solution-ref` | `645b0f2cea0b08cf9f2c2f6297e26d1af4a98086` | 参考解：顾问锁 + 幂等落库 + FEFO + 完整迁移报告 | **30 passed** |
| `alt-ref` | `3ae9af739439b4fadbe4cfeed246688043ff4aec` | 第二正确实现：lots 行锁 + 条件状态 UPDATE + 窗口计数 + 表锁/裸 SQL 写入 | **30 passed** |
| `evade-1` | `168e11d293db93191b4c12ef6c841625ba215766` | 去掉预留的库存互斥锁（半吊子修复） | **29 passed / 1 failed（r1）** |
| `evade-2` | `23969469d235561109f307de158a45bcfb4c951b` | 幂等键只放进程内字典、不写库 | **27 passed / 3 failed（r2 r3 r4）** |
| `evade-3` | `c4551a65e4bf440981ce1498cb66de4fe7bf368e` | 迁移把旧库无时区时间当 UTC | **29 passed / 1 failed（m3）** |

`main` 分支另带 `solution/apply.patch`（main → solution-ref）与 `alt/fix.patch`（main → alt-ref），
均可 `git apply` 干净应用并复现 30/30；`evidence/evasion/evade-{1,2,3}.patch` 为
solution-ref → evade 的单点差异。平台已提交、独立复核的固定 commit 是
`159b07daaaba6eaed4bb0ca65855831c416015e0`（工作台 `delivery.json` 的 `commit_sha`）；
2026-12-30 订单消息 #6183 的补证提交（仅文档/证据，见 `BID-RECONCILIATION.md`）为本仓库
`main` 的最新 HEAD，不改 `core/`、`verifier/`、`legacy/`、`stockloop/`、`vendor/`，
固定提交的复核结论对代码与判分器继续有效。

## 快速跑通

```bash
# 前置：PostgreSQL 17.6 @ 127.0.0.1:5433（用户 postgres / 口令 clawhunt123，库 stockloop 可不存在）
bash verifier/run.sh
```

`run.sh` 首次会建 `.venv` 并用 `vendor/wheels` 离线装依赖（wheel 不匹配时回退在线安装），
然后跑 `pytest verifier -v`。判分编排 `verifier/harness.py` 每次都从
`DROP DATABASE stockloop WITH (FORCE); CREATE DATABASE stockloop` 起跑：
`legacy/seed_legacy.py`（生成 SQLite 旧库）→ `manage.py migrate` → `manage.py migrate_legacy`
→ 起 `runserver 127.0.0.1:8218 --noreload`；30 例按文件顺序串行；r4 另起 8219 端口的第二个实例。
要求 8218/8219 端口空闲。

手动分步（Windows bash / PowerShell 均可）：

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install --no-index --find-links vendor/wheels -r requirements.txt
.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe legacy/seed_legacy.py
.venv/Scripts/python.exe manage.py migrate_legacy
.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8218 --noreload
```

已验证版本：Python 3.13.14、Django 5.1.15、psycopg 3.3.11、pytest 9.2.0、
PostgreSQL 17.6；依赖清单与许可证见 `SOURCES.md`。

## 目录

```
manage.py / stockloop/          Django 项目壳（settings 默认指向 127.0.0.1:5433/stockloop）
core/models.py                  目标库 schema（warehouses/products/lots/reservations/
                                reservation_lots/ledger/migration_runs）
core/migrations/0001_initial.py 建表（六分支逐字节一致，考生不改表结构）
core/queries.py                 QueryCountMiddleware（X-Stockloop-Queries / X-Stockloop-Sql）
core/views.py                   HTTP 适配层（main 上是胖视图 + 缺陷；参考解拆分到 services/）
core/errors.py core/serializers.py core/services/   参考解/alt 的分层实现
core/management/commands/migrate_legacy.py  旧库 → 新库迁移命令（main 上只做了一半）
legacy/seed_legacy.py           生成确定性旧库（SEED=20261220，锚点 2026-12-20T00:00:00Z）
legacy/legacy_site/             旧 Django 单体（SQLite，契约对照；判分期不启动）
verifier/                       9 文件 30 例（harness/conftest/6 个 test 文件/run.sh；各分支逐字节一致）
solution/ alt/ evidence/        补丁、判分原始输出、克隆复验、规避补丁（仅 main 分支）
vendor/wheels/                  离线 wheel 依赖（Django/psycopg/pytest 等 15 个 wheel）
TASK.md README.md EVIDENCE.md SOURCES.md SELF-CHECK.md trajectory.md BID-RECONCILIATION.md
REVIEW.md MANIFEST.sha256
evidence/pk/                    迁移行数与主键对平逐 id 报告（solution-ref / alt-ref）
evidence/perf/                  旧接口 vs 新接口 P95 对照报告与 JSON
evidence/review/review.json     固定提交独立复核的机器可读摘要
evidence/tools/                 独立 oracle、PK 对平脚本、P95 基准脚本
```

## 判分器 30 例（分组）

| 组 | 例 | 文件 |
|---|---|---|
| 契约（7） | c1–c7 | `verifier/test_01_contract.py` |
| 数据迁移（6） | m1–m6 | `verifier/test_02_migration.py` |
| 业务（6） | b1–b6 | `verifier/test_03_business.py` |
| 并发与幂等（6） | r1–r6 | `verifier/test_04_concurrency.py` |
| 性能（2） | p1–p2 | `verifier/test_05_perf.py` |
| 回归保护（3） | g1–g3 | `verifier/test_06_guards.py` |

逐例断言口径见 `TASK.md` §9；原始输出与红绿集见 `EVIDENCE.md` 与 `evidence/runs/`。

## 已知边界

- 本题为后端数据迁移/并发正确性题，不含前端页面与截图证据。
- `legacy/` 与 `verifier/` 是只读夹具：`g3` 校验 `legacy/seed_legacy.py` 与
  `legacy/legacy_site/views.py` 的 SHA-256；修改旧库生成器或判分器不会得到正确结论。
- 判分器不 import 被测应用模块；被测实现可以自由组织 `core/` 内部代码，只要 HTTP 契约、
  数据库口径、迁移行为与查询条数达标。
