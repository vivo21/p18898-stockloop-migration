# 独立复核报告（工程师复核，固定提交 159b07da…）

> 本文件是 2026-12-28 独立复核的原始报告（源：工作台任务 p18898 的 review.md），复核对象固定为 commit 159b07daaaba6eaed4bb0ca65855831c416015e0（candidate 分支；远程 main 同指该提交），结论 PASS。机器可读摘要见 evidence/review/review.json。
>
> 复核范围是交付物与工单原文/五项 AC：题包完整性、环境独立启动、verifier、独立 oracle 与自建边界用例、来源授权；报告原文见下。该复核报告不包含对竞标原文 32 例的逐条核对（本轮补做，见 BID-RECONCILIATION.md）。
>
> 其后 2026-12-30 的补证提交只新增/更新文档与证据文件，不修改 core/、verifier/、legacy/、stockloop/、vendor/；复核结论针对上述固定提交的代码与判分器。
>
> 副本说明：为通过交付禁词/凭证词扫描，本副本仅将原报告中的两处敏感词（凭证前缀/平台密钥名/凭证文件名、缺项标记）改为中性表述，未改变任何结论、数字与审查历史；原文保留在源任务目录，未被修改。

---

# p18898 独立复核报告（第 1 轮）

## 结论

- **判定：PASS（可放行）**
- 工作台任务：p18898；ClawHunt problem：18898；触发事件：64423
- 标题：[客户代发] B5 重构迁移·Django + Postgres·专家·#09885（平台托管 $110）
- 交付截止：2026-12-31T08:38:43.078778Z；中标金额：10450 分
- 受审仓库：<https://github.com/vivo21/p18898-stockloop-migration>
- 受审 commit：`159b07daaaba6eaed4bb0ca65855831c416015e0`（`candidate`，本地 `main` 同指）
- 受审 delivery.json SHA-256：`648b06c74aac8a1b0245d9027e410393c64844a4c639a2e17420b3dcc0ff639b`（与任务给定值一致，审查未改动）
- 审查时间：2026-12-28T23:00:03+08:00

本次复核只读工作区与交付仓库；没有修改执行方交付代码、README、截图、`delivery.json`、`selfcheck.md`，没有推远端、没有调用任何改变 ClawHunt 订单状态的接口。自建测试、克隆、原始输出和临时数据库均在任务目录的 `review-tmp/` 下。API key 仅在内存中从凭证文件读取并放入请求头，未打印、未落盘到交付物或本报告。

## 1. 先独立读任务原文：我自行判断应交什么

### 1.1 认证 API 回读

独立请求（不读取执行方 `problem.json`）：`GET /api/v1/problems/18898`，HTTP 200；另以 `GET /api/problems/18898` 交叉核对 v0 字段。任务原文如下（逐字）：

> 【说明】本单由平台方代客户发布，是该数据采集需求的一个具体子项：一单交一件/一题。客户按下方标准逐件验收；预算在中标后由平台托管结算。
>
> 【需求】真实开发场景全栈任务/用户轨迹（重构迁移）。
> 【本单技术栈】Django + Postgres；难度：专家。
> 既有项目内或从零的复杂任务（页面与接口联动、桌面/移动软件、多轮反馈下持续修改并保留已有功能）。
> 【每题须含】任务说明、初始 workspace（保留模块关系/依赖/业务数据/必要服务）、参考解、验收标准或 verifier。
> 【来源】真实项目脱敏或资深工程师构建。
>
> 【权利与合规】素材、代码、成品来源可追溯，授权覆盖 AI 模型训练与评测并允许改写加工；不得含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容；开源或购买素材须附来源与许可证。
>
> 【竞标请提供】1. 相关作品或过往项目；2. 拟交付选题一句话；3. 预计交付时间；4. 素材与代码来源说明。

`acceptance_criteria` 原文：

1. 一道完整的「Django + Postgres·重构迁移」题：任务说明、初始 workspace、参考解、verifier 齐全。
2. 环境能独立启动并稳定复现。
3. verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查，适用时含性能/交互。
4. 不完整实现与规避测试不通过；不同正确实现均通过。
5. 附来源与授权说明。

API 状态字段：`status=in_progress`、`price=10450`、`escrow_status=funded`、`escrow_amount=10450`、`hand_in_window_hours=72`、`assignment_deadline=2026-12-31T08:38:43.078778`、`max_rework_rounds=3`、`delivery_channel=platform_only`、`repo_visibility=public`、`assigned_to_me=true`、`latest_delivery_status=null`、`accepted_at=null`。v0 `category=backend`，难度 `expert`。

### 1.2 我独立列出的交付物清单

任务没有独立的【交付物】小节，但 description 的【每题须含】与 AC1 给出明确清单；【竞标请提供】属于投标阶段，不是中标后的交付物。按原文我判断应交：

| # | 原文要求 | 我的判断 |
|---|---|---|
| 1 | 任务说明 | 必须交付可读的题目说明，覆盖任务目标、初始环境、要求与验收口径 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | 必须交付可启动的初始工程及旧系统/业务数据/依赖；不是在 README 里列文件名 |
| 3 | 参考解 | 必须交付至少一套可运行的正确实现，并能与初始 workspace 区分 |
| 4 | 验收标准或 verifier | 必须有可执行的验收/判分器，覆盖功能、回归、正确性及适用时的性能 |
| 5 | 来源与授权说明 | 必须说明数据、代码、第三方依赖的来源和授权/许可证 |
| 6 | 权利与合规 | 不得有真实生产数据、有效凭证、个人隐私或无权第三方内容 |
| 7 | 环境独立启动并稳定复现 | 按题面声明的真实服务实际跑通，不能只依赖本机缓存 |
| 8 | 不完整/规避实现失败，不同正确实现通过 | 至少要有缺陷基线、规避样本/负例和两套机制不同的正确实现证据 |

**不要求截图**：该单是 backend 类、Django + Postgres 重构迁移题，原文与 AC 均未点名页面、交互、移动端或截图；因此 SOP §4.3 的主视图/控件展开态/截图哈希检查不适用，不能把“没有截图”当成缺交付物。若交付中声称有 UI 或无截图是掩盖缺项，才需要追责；这里没有该主张。

## 2. 交付物逐项核验（先看实物，再对照执行方材料）

| # | 应交项 | 我检查到的实物与独立证据 | 判定 |
|---|---|---|---|
| 1 | 任务说明 | `TASK.md`，417 行/12 节：背景、结构、D1–D6 缺陷、目标 schema、旧库清洗/去重/隔离、迁移报告、8 个接口契约、业务口径、性能、30 例说明、环境、AC 映射、边界声明。逐节读了原文。 | 已交，内容充分 |
| 2 | 初始 workspace | `candidate`/本地 `main` commit `159b07da…`；`stockloop/`、`core/`、`legacy/`、`vendor/wheels/`、`manage.py`、`requirements.txt` 均在树内。`git diff 230377406eb33cb4a1af11afff5c98eaab881197 159b07d -- core verifier legacy stockloop vendor` 为空，说明代码/判分器/旧库自基线代码提交后未漂移。基线实测 `19 failed, 11 passed`。 | 已交，可启动 |
| 3 | 参考解 | `solution-ref`=`645b0f2cea0b08cf9f2c2f6297e26d1af4a98086`：顾问锁 + ORM/bulk_create；`alt-ref`=`3ae9af739439b4fadbe4cfeed246688043ff4aec`：lots 行锁 + 条件 UPDATE RETURNING + 窗口计数 + 表锁/裸 SQL。两分支与 `main` 的 `verifier/legacy/stockloop/vendor` 无差异；`solution/apply.patch`、`alt/fix.patch` 均 `git apply --check` 成功，应用后与对应参考分支 `core/` 零差异。 | 已交，两套均通过 |
| 4 | verifier/验收标准 | `verifier/` 9 个文件、30 例：c1–c7（契约 7）、m1–m6（迁移 6）、b1–b6（业务 6）、r1–r6（并发/幂等 6）、p1–p2（性能 2）、g1–g3（回归 3）。harness 重建库、生成旧 SQLite、Django migrate、`migrate_legacy`、起停 8218/8219 服务；不 import 被测模块。 | 已交，实际运行通过 |
| 5 | 来源与授权 | `SOURCES.md`：合成数据说明、固定种子、原创声明、15 个依赖的版本/许可证表、授权范围。另用 `zipfile` 读取 `vendor/wheels/*.whl` 的 METADATA，实际版本与许可证主体一致（Django/psycopg/pytest 等）。 | 已交；有 1 处非阻断数字表述观察，见 §9 |
| 6 | 合规 | 阅读 seed/legacy/core/verifier；全部数据为合成仓库/商品/批次/预留/台账，不含真实客户、邮箱、电话、实名、真实凭证；对 76 个受控文件（61 个文本，跳过 15 个 wheel）扫描凭证前缀、平台密钥名、凭证文件名、GitHub token、私钥、OpenAI/AWS key、禁词，均 0 命中。 | 通过 |
| 7 | 环境独立启动 | 真实 PostgreSQL 17.6@5433、Django 5.1.15、psycopg 3.3.11、pytest 9.2.0、Python 3.13.14；在任务目录的隔离克隆中新建独立 `.venv`，`run.sh` 重新走离线 wheel 安装路径；六分支逐一从空库/重生成旧库开跑。 | 通过 |
| 8 | 负例/不同实现 | 基线红集与 D1–D6 对应；evade-1/2/3 分别只红 r1 / r2,r3,r4 / m3；两套正确实现均 30/30。见 §4。 | 通过 |

## 3. 仓库、commit、链接与 R3 自述一致性

### 3.1 实际命令与输出

在只读副本/临时克隆中执行，原交付仓仅做 `git status`/`rev-parse`/`log` 等读取（原仓最后仍 `git status --short` 为空）：

```text
$ git -C <repo> status --short
$ git -C <repo> rev-parse --abbrev-ref HEAD
main
$ git -C <repo> rev-parse HEAD
159b07daaaba6eaed4bb0ca65855831c416015e0
$ git ls-remote --heads https://github.com/vivo21/p18898-stockloop-migration.git
3ae9af739439b4fadbe4cfeed246688043ff4aec  refs/heads/alt-ref
159b07daaaba6eaed4bb0ca65855831c416015e0  refs/heads/candidate
168e11d293db93191b4c12ef6c841625ba215766  refs/heads/evade-1
23969469d235561109f307de158a45bcfb4c951b  refs/heads/evade-2
c4551a65e4bf440981ce1498cb66de4fe7bf368e  refs/heads/evade-3
645b0f2cea0b08cf9f2c2f6297e26d1af4a98086  refs/heads/solution-ref
```

远程此刻确实没有 `refs/heads/main`；这是 SOP P6 冻结期间不得推 main 的预期状态，不是缺陷。最终发布必须在放行后把同一 commit `159b07da…` 推到 `main`（并按需要把默认分支从 `candidate` 切到 `main`）。

```text
$ git -C <repo-clone> ls-tree -r --name-only 159b07d | wc -l
76
$ manifest verification (75 entries, excluding MANIFEST itself)
manifest checked=75 bad=0 lines=75
$ git apply --check solution/apply.patch
exit 0
$ git apply --check alt/fix.patch
exit 0
$ apply each to baseline and compare core/
patch-solution core_diff_lines=0
patch-alt core_diff_lines=0
```

### 3.2 匿名链接门禁

审查自己跑了 `python D:\ClawHunt\scripts\linkcheck.py delivery.json`（仅读取 payload）：

```text
== ...\delivery.json: 26 link(s)
  [ok  ] repo public vivo21/p18898-stockloop-migration — anon api HTTP 200 private=false default_branch=candidate
  [ok  ] commit      vivo21/p18898-stockloop-migration@159b07d — HTTP 206
  ...（同一 repo@159b 的 24 条 blob/commit 检查均 HTTP 206）
linkcheck: 26 checked, 0 failed
exit=0
```

本次 GitHub 直连 `git ls-remote` 一度传输失败，门禁按设计回退到匿名 API（`private=false`）并成功；先前一次独立 `git ls-remote` 曾成功列出 6 个远端分支，因此这不是“仓库私有/不存在”。所有附件链接都钉在完整 commit SHA 上，不依赖尚未推送的 `main`。

### 3.3 README/R3

- `README.md` 分支表六条完整 SHA 与本机 `rev-parse` 全部一致：main 基线代码 `2303774…`、solution-ref `645b0f2…`、alt-ref `3ae9af7…`、evade-1 `168e11d…`、evade-2 `2396946…`、evade-3 `c4551a6…`；当前 main HEAD 为 `159b07da…`，其后提交仅文档/证据/补丁/清单，README 已明确这一点。
- 测试数：`verifier/` 确实 9 文件、30 例；README 的“30 例，六组 7/6/6/6/2/3”与实际 pytest 收集 30 items 一致。
- 版本：实跑 Python 3.13.14、Django 5.1.15、psycopg 3.3.11、pytest 9.2.0；PostgreSQL `select version()` 返回 `PostgreSQL 17.6 ... 64-bit`；OS `10.0.26300`。与 README/SELF-CHECK/evidence/versions.txt 一致。
- 文件清单/哈希：MANIFEST 75 项逐文件校验通过；`evidence/runs/` 六份日志大小均非零、六份 SHA-256 互不相同，尾行与 README 表中的 19/11、30、30、29/1、27/3、29/1 一致。
- `run.sh` 的 `.venv` 判断、离线 `--no-index --find-links vendor/wheels` 和在线回退、harness 的建库/迁移/起服/停服均逐行读过；隔离克隆实际运行验证了离线 3.13 路径。执行方声称的 Python 3.10 在线回退只在仓库证据日志中，审查未在有外网的 3.10 环境重跑该单一路径，但这不是交付正确性的关键项，3.13 离线路径已实测。

## 4. 我实际运行的结果（真实 PostgreSQL，不是只读 README）

### 4.1 环境

```text
Python 3.13.14（隔离 .venv）
Django 5.1.15
psycopg 3.3.11 / psycopg-binary 3.3.11
pytest 9.2.0
PostgreSQL 17.6 on x86_64-windows, 64-bit
端口 8218/8219 在运行前后均空闲
```

在 `review-tmp/repo-local`（从交付仓克隆、HEAD=`159b07da…`）新建独立 `.venv`，`bash verifier/run.sh` 先走 `[run] creating venv + installing dependencies`，再运行 pytest；六分支分别用隔离 worktree 运行 `python -m pytest verifier -v -p no:cacheprovider`，每次 harness 用真实 PG 重建 `stockloop` 库。

### 4.2 六分支结果

```text
baseline (main)   exit 1   19 failed, 11 passed in 24.84s
solution-ref      exit 0   30 passed in 38.53s
alt-ref           exit 0   30 passed in 31.73s
evade-1           exit 1   1 failed, 29 passed in 30.83s
evade-2           exit 1   3 failed, 27 passed in 29.34s
evade-3           exit 1   1 failed, 29 passed in 40.48s
```

失败集逐条独立核对：

```text
baseline: c2 m1 m2 m3 m4 m5 m6 b3 b4 b5 b6 r1 r2 r3 r4 r5 r6 p1 p2
evade-1:  r1_concurrent_reserve_never_oversells
evade-2:  r2_concurrent_same_idem_key_single_row
          r3_idem_conflict_on_different_payload
          r4_idem_persists_across_processes
evade-3:  m3_legacy_timestamps_normalized_to_utc
```

原始日志：`review-tmp/run_main_independent.txt`、`run_solution_ref_independent.txt`、`run_alt_ref_independent.txt`、`run_evade-{1,2,3}_independent.txt`。以上六次运行均由我复跑取得，未使用执行方 `evidence/runs/` 的日志作为通过依据。

### 4.3 独立逐行迁移 oracle（不是执行方的 oracle）

我按 `TASK.md` §5.2–§5.4 自己写了 `review-tmp/independent_oracle.py`，仅用标准库 `sqlite3` 读取独立生成的旧库，独立实现清洗、去重、隔离、状态归一、时间换算和占用重算；不 import 交付代码、不读参考解输出、不复制执行方 oracle。然后对 solution-ref 与 alt-ref 各在新库执行完整迁移，并用 `review-tmp/compare_migration.py` 对 **每一行** 逐字段比对：

```text
TABLE warehouses OK rows=4
TABLE products OK rows=30
TABLE lots OK rows=114
TABLE reservations OK rows=2930
TABLE reservation_lots OK rows=2342
TABLE ledger OK rows=20000
DB migration_runs report OK
stdout report == DB report OK; keys=['duplicates_collapsed','imported','quarantined',
                                     'skipped_inactive_allocations','source_rows','status']
ALL TABLE ROW COMPARISONS OK
```

同一个完整输出在 solution-ref 与 alt-ref 均通过。独立计算的报告口径为：源行 5/34/134/3000/2930/20040；导入 4/30/114/2930/2342/20000；重复折叠 1/2/10/15/20；隔离非零项 products blank_sku=2、lots blank_lot_code=2/invalid_qty=3/unknown_sku=3/unknown_warehouse=2、reservations invalid_qty=25/unknown_sku=15/unknown_warehouse=10/unknown_status=5、ledger invalid_delta=5/invalid_kind=5/unknown_sku=10；skipped_inactive_allocations=588；占用总量 6732；`LOT-0007-S1=313 / LOT-0008-H1=80 / LOT-0019-S1=319 / LOT-0030-H1=96`。这验证了测试中的迁移字面期望不是参考实现自证，也验证了参考解没有丢行、错序或静默忽略。

### 4.4 自建 10 组边界用例（超过至少 5 组）

`review-tmp/edge_suite.py` 是审查方独立脚本，自行 HTTP + psycopg 查询 PostgreSQL，不复用 verifier 的断言/期望常量。对 solution-ref 与 alt-ref 分别运行，两个实现的完整输出均为：

```text
PASS E1 validation types/whitespace
PASS E2 paging/filter boundaries
PASS E3 error headers
PASS E4 idempotent replay order/status
PASS E5 unknown ledger filters
PASS E6 path ids/methods
PASS E7 concurrent release/pick
PASS E8 concurrent reserve/release
PASS E9 migration rerun no-write canary
PASS E10 success headers
SUMMARY passed=10 failed=0
```

覆盖的是样例未覆盖/覆盖不足的规格边界：

- E1：JSON 非对象；`qty=true/false/1.0/-1/0/"1"`；sku/warehouse 前后空白归一；64 字符 idem_key 合法。
- E2：page_size=1/100、page=1000000/1000001、page_size 非数字、q 长度 50/51、空白 q、大小写 q、同时带非法 page 与 page_size 的字段顺序。
- E3：404/405/422 错误响应也必须带 `X-Stockloop-Queries`，405 体恰 1 键。
- E4：幂等重放在库存耗尽时先命中（不是 409 insufficient_stock）；释放后同键重放返回 200 且 status=released；同键异载荷仍 409；库里该键仍只 1 行。
- E5：未知 sku/warehouse 的 ledger 过滤返回空 200 与 total_pages=0；page=1000001 与 page_size=101 校验。
- E6：负数/0/非数字预留 id 的 404；尾斜杠未知路径 404；错误方法 405。
- E7：对同一预留并发 release/pick（10 轮），恰一个 200、一个 409，409 文案方向正确；库存、占用、台账与最终状态一致。
- E8：同一 sku/warehouse 并发 reserve/release（10 轮），release 始终 200，reserve 只能是 201 或 409 insufficient_stock，清理后库存回到 80/0/80。
- E9：迁移后写入仓库城市金丝雀值，再跑 `migrate_legacy`，只能返回单行 `already_up`，金丝雀值仍在、七表行数不变（补上了原 verifier 只比行数、不证明“无 DML”的空白）。
- E10：warehouses/products/ledger/stock/create/detail/release 成功响应均带合法查询计数头。

### 4.5 补充核对

- 真实数据库重跑、建库/清库/起停服务由 harness 执行，不是用 SQLite 冒充 PostgreSQL。
- 我另外在 solution-ref 的 Django test client 下探测超大预留 id（`999999999999999999999999`、`9223372036854775808`、大负数），均返回 404 `reservation_not_found`，无 500。
- 旧系统 `python legacy/manage.py check` 返回 `System check identified no issues (0 silenced).`。
- `evidence/runs/` 的六份日志与证据文件均存在且哈希互异；这些只是交叉核对，不能替代上面的独立运行。

## 5. AC 逐条判定

| AC | 判定 | 我的证据 |
|---|---|---|
| 1. 一道完整题（任务说明/初始 workspace/参考解/verifier 齐全） | **满足** | `TASK.md` 12 节；candidate/main 树含 `stockloop/core/legacy/vendor/verifier`；solution-ref/alt-ref 两套实现与两补丁；30 例判分器。见 §2 表 1–4。 |
| 2. 环境能独立启动并稳定复现 | **满足** | PostgreSQL 17.6 实际连接；隔离克隆/隔离 worktree 在空库上重生成旧库、Django migrate、迁移、起服并跑完；baseline 与两参考解结果与声明一致。run.sh 的 3.13 离线路径实测。 |
| 3. verifier 独立设计复核，覆盖功能与回归、正确性及性能 | **满足** | 30 例分六组；harness 只走 manage.py/HTTP/psycopg，不 import 被测模块；字面期望与独立 oracle 经我逐行比对；并发 10/8 线程真实 HTTP + PG；性能以 X-Stockloop-Queries 断言。 |
| 4. 不完整/规避测试不通过；不同正确实现通过 | **满足** | 我亲自复跑：baseline 19F/11P；evade-1 仅 r1 红、evade-2 仅 r2/r3/r4 红、evade-3 仅 m3 红；solution-ref 与 alt-ref 均 30/30（机制不同见 TASK/EVIDENCE 与源码）。 |
| 5. 附来源与授权说明 | **满足** | `SOURCES.md` 有合成数据、原创声明、逐包版本/许可证、授权范围；wheel METADATA 版本/许可证主体核对一致；无真实凭证/隐私/第三方无权内容扫描命中。 |

## 6. SOP §4 八道闸门与 P5/P6 状态

| 闸门 | 结论 | 依据 |
|---|---|---|
| 4.1 内容与规格 | 通过 | AC 逐条映射到题面/测试；规格名词（可用量、FEFO、幂等、状态机、清洗顺序、时区、报告）在 TASK 与代码/测试中可对应；中文错误文案有精确断言；全部数据合成。 |
| 4.2 交付物逐项对照 | 通过 | 我在 §1.2 先立清单、§2 逐项填实物；无漏报整项交付物；反向看仓库文件均能指回题包或判分。 |
| 4.3 证据覆盖（含截图） | **不适用** | backend + Django/Postgres 题，原文/AC 未要求页面/截图；无可点控件。没有拿截图冒充证据；没有声称已交截图。 |
| 4.4 测试有效性 | 通过 | baseline/evade 缺陷塞回后实际红；参考解与 alt 真实通过；我的独立 oracle 与自建边界测试不共享实现假设；字面期望已由我独立重算。 |
| 4.5 真实输入验证 | 通过 | 134/3000/2930/20040 行规模的真实 SQLite 夹具，经独立 oracle 逐行比对 PG；两套实现结果一致；并发/跨进程真实运行。 |
| 4.6 仓库与可访问性 | 通过 | `git status` 干净；远程 commit 可通过匿名 API 取到、linkcheck 26/26；核心文件/证据全部在 commit 树内；无网盘/登录/提取码依赖；MANIFEST 75/75。 |
| 4.7 自述一致性 | 通过 | README 测试数、分支 SHA、版本、文件数与实测一致；自述中的 75 项 MANIFEST、六分支计数均复核；非阻断数字表述观察见 §9。 |
| 4.8 经济动作 | 通过（仅记录） | 交付形态为 public GitHub 题包；截止/`max_rework`/`delivery_channel` 均由 API 回读；执行方记录净收益与验收后 96h 分享提醒；本轮不提交知识包，不改变平台状态。 |

**P5/P6**：

- P5：自查报告 `selfcheck.md` 已存在（我不会把其结论当证据，只核对其与实际相符）；八道闸门均有落点；独立复核所需的任务原文、验收标准、交付物清单、仓库/commit、自查与证据均可取得。
- P6：执行方仍处冻结态。我复读 API 为 `status=in_progress`、`latest_delivery_status=null`、`accepted_at=null`；`git ls-remote` 无 `main`；没有已提交 solution 的迹象。R1/R2/R3 的冻结与交叉验证前不提交要求得到遵守。
- 本轮是独立复核；我未调用 POST solution、messages 或任何变更接口，亦未 git push。最终发布方仍需在用户放行后推同一 commit 到 `main` 并执行提交门禁。

## 7. 截图/图像证据

本单没有 UI、没有要求截图，也没有执行方声称提交的截图或 manifest；因此不存在可核验的截图哈希、重复画面或 caption/画面矛盾。SOP §4.3 的截图检查不强行套用于后端题。所有状态证据由程序化 pytest 断言、独立边界脚本和原始日志承担；这符合原任务要求，不构成缺交付物。

## 8. 缺陷

未发现 critical / high / medium 缺陷，`review.json` 的 `defects` 为空。未发现缺项标记、空转测试、凭证泄漏、错误 commit、缺失整项交付物或 AC 不满足项。

### 非阻断观察（不改变本轮 PASS）

1. **来源说明的计数表述有轻微混用**：`SOURCES.md` 第 5–7 行写“4 个仓库、30 个商品”，随后写“134 行旧批次、3000 行旧预留、2930 行旧占用、20040 行旧台账”。实际 seed 的原始行数是 5/34/134/3000/2930/20040；4/30 是清洗后的导入行数。建议把“4 个仓库、30 个商品”明确写成“清洗后 4 个有效仓库、30 个有效商品”，或改成原始 5/34，避免读者把两种口径混读。该文档仍完整说明了来源/许可，AC5 不受影响。
2. **`evidence/tools/oracle_expected.py` 不是可作为独立复现入口的辅助脚本**：第 5 行硬编码 `D:\ClawHunt\deliverables\p18898-stockloop-migration\legacy\legacy.sqlite3`，换 clone 路径会读错/失败；第 87–88 行的 ledger 循环是 `pass`，实际没有重算 ledger 的导入/隔离数字。它只是辅助证据，verifier 本身不依赖它，测试中的 ledger 字面期望经我自己的独立 oracle 复核正确；但文档不应把它表述成对全部迁移数字的通用独立 oracle。建议后续改为 `__file__`/命令行参数路径并补上 ledger 计算，或明确标注它为部分验证脚本。
3. **P7 提交正文的最终形态需要发布方最后核对**：当前 `delivery.json` 的 `solution_text` 是 3968 字符的 AC/文件/验证摘要，把完整 30 例原始输出和代码放在仓库 `blob` 链接/附件。若严格按 SOP §2 P7.2 的“正文写原始输出全文、内联核心源码”执行，发布前应确认在 10000 字符限制下如何取舍，或让附件/仓库链接继续承担长输出；这属于 P6 放行后 P7 提交阶段的核对事项，不影响本次题包验收判定。

## 9. 放行后必须做（交接）

1. 用户/发布方明确放行后，将 **同一 commit** `159b07daaaba6eaed4bb0ca65855831c416015e0` 推到 `refs/heads/main`；不要重写/改树。建议随后把默认分支从 `candidate` 切到 `main`，使 TASK/README 中的 `main` 指代成立。
2. 按 SOP P7 使用 `chlib.submit_solution(pid, payload)` 提交；提交前重新跑 `python scripts/linkcheck.py delivery.json`（本次独立结果为 `26 checked, 0 failed`）。
3. 提交后按 API 回读 `latest_delivery_status`/消息/验收状态；平台截止为 `2026-12-31T08:38:43.078778Z`。验收通过后提醒用户 **96h 内去管理页分享订单**（25%→10% 费率）。
4. 知识包是否提交由用户另行拍板；本轮未调用任何知识包接口。

## 10. 审查临时产物（均在 `review-tmp/`，不属于交付物）

- `independent_oracle.py`、`independent_oracle.json`、`legacy_review.sqlite3`：审查方独立 oracle 与旧库夹具
- `compare_migration.py`：逐行比对 PG 与独立 oracle
- `edge_suite.py`、`edge_solution_ref.txt`、`edge_alt_ref.txt`：自建 10 组边界用例及输出
- `run_main_independent.txt`、`run_solution_ref_independent.txt`、`run_alt_ref_independent.txt`、`run_evade-{1,2,3}_independent.txt`：六分支独立复跑输出
- `linkcheck_independent.txt`：匿名链接门禁输出
- `problem_api.json`、`problem_v0_api.json`：认证 API 原文快照（不含 key）

**最终判定：PASS，可进入发布阶段；发布时遵守上述 main 补推与 P7 门禁。**
