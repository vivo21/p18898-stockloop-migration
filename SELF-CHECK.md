# 自查报告（SELF-CHECK，R1 冻结前）

自查时间：2026-12-28（本机，Asia/Shanghai）。结论：**判分链、证据与交付物自洽；固定提交
159b07daaaba6eaed4bb0ca65855831c416015e0 的工程师独立复核已完成，判定 PASS**
（复核报告见 `REVIEW.md`，机器可读摘要见 `evidence/review/review.json`；复核摘要见本文件 §0.1）。
平台已提交、独立复核的固定 commit 为 `159b07daaaba6eaed4bb0ca65855831c416015e0`
（工作台 `delivery.json` 的 `commit_sha`）；2026-12-30 订单消息 #6183 的补证提交
（仅文档/证据，见下方 §0.1 与 §10）位于本仓库 `main` 最新 HEAD，不改代码与判分器。
本仓库代码/判分器/补丁的受审 commit 见 `EVIDENCE.md` §1（`main` 基线代码 `2303774…`、
`solution-ref` `645b0f2…`、
`alt-ref` `3ae9af7…`、`evade-1/2/3` `168e11d…`/`2396946…`/`c4551a6…`）。其后在 main 上的提交
只增改文档、证据、补丁与 MANIFEST，不改 `core/`、`verifier/`、`legacy/`、`stockloop/`、`vendor/`。

## 0.1 独立复核结论与范围（固定提交 159b07d，2026-12-28T23:00:03+08:00）

- **结论**：PASS（verdict=pass、round=1、defects=[]）；完整报告 `REVIEW.md`、
  `evidence/review/review.json`；源材料在原任务目录 `tasks/p18898/review.md`/`review.json`（未改动）。
- **范围**：工单原文与五项 AC；固定提交仓库与题包四件套（TASK/初始 workspace/参考解/verifier）；
  MANIFEST 与匿名链接；真实 PostgreSQL 17.6 上六分支（main、solution-ref、alt-ref、evade-1/2/3）
  逐分支重建库重跑；独立逐行迁移 oracle（warehouses 4/products 30/lots 114/reservations 2930/
  reservation_lots 2342/ledger 20000 与 DB report）；自建 10 组边界用例；来源授权与凭证扫描。
- **发现**：main 19 failed/11 passed；solution-ref 30 passed；alt-ref 30 passed；evade-1 仅 r1 红、
  evade-2 红 r2/r3/r4、evade-3 仅 m3 红；独立 oracle 全表逐行一致；10 组边界用例 10/10；
  MANIFEST 75/75（受审提交时）、linkcheck 26/26；无 critical/high/medium 缺陷，非阻断观察 3 条。
- **边界**：该复核报告**没有**核对竞标原文 32 例（原复核只对照工单原文与 AC）；竞标 32 例与
  交付 30 例的逐条对照、以及迁移行数/主键对平与旧接口 P95 对照为 2026-12-30 本次补证，
  见 `BID-RECONCILIATION.md` 与本文件 §10。竞标 16 项缺失与 P95 未达 1.2x 属未关闭事项。

## 0. 环境与版本（当场回读，完整清单见 `evidence/versions.txt`）

Python 3.13.14（主工作区）、Python 3.10.11（全新克隆内 `run.sh` 自动建的 venv）、
Django 5.1.15、psycopg 3.3.11、psycopg-binary 3.3.11、pytest 9.2.0、PostgreSQL 17.6
（127.0.0.1:5433，postgres / 本地合成口令，库 `stockloop`）、win32 x64 10.0.26300。

## 1. 内容与规格（SOP §4.1 / §4.1.1）

- **AC 逐条映射测试**：`TASK.md` §11 把工单五条 AC 对应到交付物；30 例逐条口径见 §9，
  测试函数名即 `test_<c|m|b|r|p|g 编号>_<口径>`（`c1–c7` 契约、`m1–m6` 迁移、`b1–b6` 业务、
  `r1–r6` 并发与幂等、`p1–p2` 性能、`g1–g3` 回归）。
- **规格名词都有定义与实现**：on_hand/reserved/available（§7.1）、FEFO（§7.3）、
  available 的过期排除、幂等「同键同载荷/同键异载荷」、状态机（§7.4/§7.5）、
  自然键与隔离原因（§5.2）、时间口径（§5.4）、报告对象（§5.5）均在 `TASK.md` 定义并被判分器断言。
- **边界输入覆盖**：空/非 JSON 请求体、缺字段、qty=0/负数/字符串/bool、idem_key 空串/65 字符、
  page=0/-1/x/越界页、page_size=0/101、q 51 字符、未知 sku/warehouse、非法 kind、不存在预留 id、
  已释放/已出库状态机、过期批次、id 与到期日逆序的 FEFO、重复 idem/order_no 的旧数据、
  未知引用/非正数量/空码/重复台账行、无时区与 Z 结尾混排时间、并发 10 线程预留、同键 10 并发、
  跨进程（8218/8219）同键重放、8 线程并发 release/pick。
- **数据全部虚构**：SEED=20261220 生成的合成仓/商品/批次/预留/台账；无真实个人、凭证、客户名。
- **文案语言=规格**：错误 `detail` 与校验 `message` 的中文原文逐条进断言
  （库存不足 / 商品不存在 / 仓库不存在 / 预留不存在 / 幂等键已被不同请求使用 /
  预留已释放 / 预留已出库 / 此字段必填 / 必须为正整数 / 必须为非空字符串，最长 64 个字符 /
  必须在 1 到 100 之间 / 最长 50 个字符 / 必须是 inbound 或 pick / 接口不存在）；
  渲染层扫描与截图闸门不适用（本题无 UI，见 §3）。

## 2. 交付物逐项对照（SOP §4.2）

工单【交付物】即验收标准 1 列举的四件 + 来源授权：

| # | 工单原文条目 | 证据（文件 / 测试 / 说明段） | 状态 |
|---|---|---|---|
| 1 | 任务说明 | `TASK.md`（12 节：背景/结构/缺陷/schema/迁移规则/契约/业务/性能/30 例/环境/AC/偏差） | 有 |
| 2 | 初始 workspace（保留模块关系/依赖/业务数据/必要服务） | `main`：`stockloop/`+`core/`（Django 5.1 项目，8 个接口胖视图基线、schema、判分中间件）+ `legacy/`（旧 SQLite 单体与 3000/20040 行业务数据生成器）+ `vendor/wheels/`；`README.md` 快速跑通 | 有 |
| 3 | 参考解 | `solution-ref`（`645b0f2…`）与 `alt-ref`（`3ae9af7…`）；`solution/apply.patch`、`alt/fix.patch`；均 30/30 | 有 |
| 4 | 验收标准或 verifier | `verifier/` 9 文件 30 例（c/m/b/r/p/g）；`EVIDENCE.md`；`evidence/runs/` 六分支原始输出 | 有 |
| 5 | 来源与授权说明 | `SOURCES.md`（数据合成、代码原创、15 个依赖许可证逐包回读、LGPL 说明、授权范围） | 有 |
| 6 | 合规：无真实生产数据/有效凭证/个人隐私 | `legacy/seed_legacy.py` 全合成；仓库扫描无 `cph_` 形态凭证；口令仅为本地 PG 开发合成常量 | 有 |

反向再读：仓库内每个文件都能指回上表或 `TASK.md` §2 的结构清单；证据目录只含判分日志/
克隆复验/规避补丁/oracle 与版本台账，无与题目无关的素材。

## 3. 证据覆盖（SOP §4.3 的适用性说明）

- 本题是后端 API + 数据迁移题，**无界面、无前端、无可点开控件**，因此 SOP §4.3 的
  「主视图/状态/展开态截图 + manifest + sha256 互异」不适用；不存在用截图冒充证据的情况。
- 与之对应的证据是「每个接口的每个状态」：c 组 7 例覆盖全部 8 个端点的字段集/包络/错误体/
  分页/时间格式；b 组覆盖预留/出库/释放/过期/FEFO/状态机；m 组覆盖迁移的每个数据面与报告；
  r 组覆盖并发/幂等/跨进程；p 组覆盖查询条数；g 组覆盖方法与 404 回归与旧库夹具完整性。
- 状态主张全部配程序断言且失败即红（pytest exit 1）；判分账原始输出落在 `evidence/runs/`。

## 4. 测试有效性（SOP §4.4，反向验证）

- **把缺陷塞回参考解，测试必须失败**（等价于 mutcheck）：
  - `evade-1` = 参考解去掉预留的库存互斥锁（其余逻辑保留）→ **仅 r1 红**（实测本轮 6 个 201、
    另一轮 9 个 201，期望恰 3 个；29 绿）。
  - `evade-2` = 参考解把幂等键改进程内字典并让 `reservations.idem_key` 写 NULL →
    **r2 r3 r4 红**（27 绿）。
  - `evade-3` = 参考解迁移把无时区本地时间当 UTC → **仅 m3 红**（29 绿）。
- **字面期望值不是实现生成的快照**：`evidence/tools/oracle_expected.py` 只用标准库 `sqlite3`
  读旧库，按 `TASK.md` 规则独立推导导入/重复/隔离/占用数量与批次值（`evidence/oracle_expected.txt`），
  测试内以字面量写死（`test_02_migration.py` 的 `IMPORTED`/`DUPLICATES`/`QUARANTINED`/588/
  313/80/319/96/6732/20000 等）；并发与时间断言直接查 PG 原始行计算，不读实现输出。
- **不复用错误假设**：判分器不 import 被测应用；迁移 oracle 只用 SQLite；库存/台账通过
  HTTP 响应 + 独立 SQL（`lots`/`reservation_lots`/`ledger` 原始行）双算；两套机制不同的
  正确实现（见 `EVIDENCE.md` §4）同样 30/30，证明断言绑定行为而非某一种实现手法。
- **基线必须红在缺陷上**：`main` 19 红 / 11 绿，红集逐条归因 D1–D6（`EVIDENCE.md` §1），
  绿例 11 个为轮次零已有能力或正交保护例，无游离红例。

## 5. 真实输入验证（SOP §4.5）

- 旧库真实规模：3000 行预留、2930 行占用、20040 行台账、134 行批次、34 行商品、5 行仓库；
  脏数据按原因分布（见 `evidence/seed.json` 与 `evidence/oracle_expected.txt`），
  不是手写两三条样例。
- 独立 oracle 与判分器期望逐一核对（数字见 `EVIDENCE.md` §3）；判分器 m1 另查隔离脏行
  id 不落入新表（预留 2901–2970、批次未知引用、台账 20021–20040 等）。
- 新实现 vs 旧实现/基线的差异量：`main` 19 红 → `solution-ref` 30 绿，逐条对应 D1–D6 与
  `TASK.md` §3；`evade-3` 的时间差 8 小时被 m3 以 epoch 毫秒精确捕获。
- 真实并发与跨进程：r1/r2/r5/r6 用 10/8 线程真实 HTTP + 真实 PG 多连接；r4 另起
  8219 端口第二实例证明幂等落库而非进程记忆。

## 6. 仓库与可访问性（SOP §4.6）

- 工作树：`git status` 干净（`.venv`、`legacy/legacy.sqlite3`、`.verifier-*.log` 均在 `.gitignore`）；
  `.gitattributes` 为 `* -text`，避免换行转换改变哈希。
- 清单：`MANIFEST.sha256` 快照 A 为 68 项（实测 `checked=68 bad=0`，见 `evidence/clone/manifest_main.txt`）；
  固定受审提交 159b07d 按当时树为 75 项（新增 `EVIDENCE.md`、`SELF-CHECK.md`
  与 `evidence/clone/` 下 5 个克隆复验文件），当时本地逐文件校验 `checked=75 bad=0`。
  2026-12-30 订单消息 #6183 补证提交新增 9 个文档/证据文件（`BID-RECONCILIATION.md`、`REVIEW.md`、
  `evidence/review/review.json`、`evidence/pk/` 2 个报告、`evidence/perf/` 2 个报告、
  `evidence/tools/pk_reconcile.py`、`evidence/tools/p95_benchmark.py`），按最终树重建为 84 项。
- 全新空目录 clone：`git clone --no-hardlinks --branch main` → 清单 68/68 → 基线 19F/11P（27.35s）
  → `git apply solution/apply.patch`（core 树与 `solution-ref` 零差异）→ 30/30（36.67s）
  → 还原 → `git apply alt/fix.patch`（core 树与 `alt-ref` 零差异）→ 30/30（31.91s）；
  详见 `evidence/clone/clone_summary.txt` 与 `EVIDENCE.md` §2。
- 匿名可访问：交付仓库为 public（`vivo21/p18898-stockloop-migration`）；执行阶段只推公开分支
  （`solution-ref`、`alt-ref`、`evade-1/2/3` 与指向受审 main 提交的候选分支），**未推 main**，
  由工作台最终发布 Agent 把同一受审 commit 推到 main；链接门禁（`scripts/linkcheck.py`）由工作台/最终发布执行。
- 判分不依赖本机缓存：全新 clone 内从 `vendor/wheels` 或在线 pip 安装后 30/30；
  PostgreSQL 17.6 与端口 5433/8218/8219 是题目声明的本地服务契约（`TASK.md` §10、`README.md`），
  非外部下载/登录依赖；证据文件全部在仓库内，无网盘、提取码或仅列文件名的链接。
- 旧库夹具只读校验：`g3` 断言 `legacy/seed_legacy.py`（`3df641d1…`）与
  `legacy/legacy_site/views.py`（`2381043d…`）SHA-256 与基线一致。

## 7. 自述一致性（SOP §4.7，R3）

- `README.md` 分支表：main 基线 11P/19F、solution-ref 30P、alt-ref 30P、evade-1 29P/1F、
  evade-2 27P/3F、evade-3 29P/1F 与 `evidence/runs/` 最新原始输出逐项一致；分支完整 SHA 用
  `git rev-parse` 当场回读后写入（`EVIDENCE.md` §1 同表）。
- 版本号（Python 3.13.14 / Django 5.1.15 / psycopg 3.3.11 / pytest 9.2.0 / PG 17.6）
  与本机 `importlib.metadata` 和 `psql select version()` 实测一致（`evidence/versions.txt`）。
- 迁移导入/重复/隔离/占用数字与独立 oracle 输出一致（`EVIDENCE.md` §3）；判分器断言的
  字面量（20003/20000/2342/6732/313/80/319/96/588 等）与实现无关，按 oracle 口径核对。
- 依赖 wheel 15 个（Django/psycopg/pytest 及传递依赖）；`requirements.txt` 4 行锁定直接依赖。
- 已知差异如实记录：`vendor/wheels` 中 `psycopg_binary`/`tomli` 为 cp313 wheel，
  Python 3.10 环境由 `run.sh` 回退在线 pip（克隆复验已实测）；`evidence/runs` 中个别中文断言
  repr 在 Windows 终端显示为替换字符，属日志编码显示问题，测试内是 UTF-8 精确比较。

## 8. 经济动作（SOP §4.8）

- 交付形态：public GitHub 仓库（代码题包）；由最终发布 Agent 推 main 并用
  `chlib.submit_solution` 提交；本执行会话**未调用** solution/messages/bid 等平台状态接口。
- 订单口径（`GET /api/v1/problems/18898` 回读）：中标价 $104.50（10450 分）、escrow funded、
  `hand_in_window_hours=72`、`assignment_deadline=2026-12-31T08:38:43Z`、`max_rework_rounds=3`、
  `delivery_channel=platform_only`、`repo_visibility=public`。
- 净收益（记录）：按 25% 平台费约 $78.38；验收通过后 96 小时内去管理页「分享订单」可降到 10%，
  约 $94.05 —— **验收后记得提醒用户**。
- 知识包：本执行会话不自动提交；窗口/收益/素材评估留给放行后的流程
  （交付后 `status=submitted` 且 `knowledge_ratio>0` 时按 SOP §4.10 处理）。
- 截止：平台交付截止 2026-12-31T08:38:43Z；本包于 2026-12-28 完成自查并冻结。

## 9. 已知取舍与不确定性

1. 无 UI/截图（本题为后端迁移题；`TASK.md` §12 已声明）。
2. 并发用例的成功数依赖正确实现的不变量；规避样本的失败形态随调度变化（evade-1 实测 6/9 个 201），
   但判分器断言的是不变量（恰 3 个成功、`qty_reserved<=qty_on_hand`），`EVIDENCE.md` 如实记录。
3. `evade-2` 的红面是 r2/r3/r4 三例（幂等未落库会在三处同时暴露），不是单例。
4. 文档/证据/补丁只放在 `main`；其余分支只带同一份代码树与逐字节一致的 `verifier/`；
   补丁以 `core/` 为范围，不含判分器与旧库夹具。
5. 旧系统 `legacy/` 保留旧缺陷（过期计入可用、按 id 分配、内存幂等、N+1、时间不换算），
   仅作契约对照，判分期不启动；新实现不转发旧服务。
6. `reservation_lots` 在释放/出库后保留历史行；活跃占用只按 `status='reserved'` 的预留统计。

## 10. 2026-12-30 订单消息 #6183 补证（不改变代码与 30 例判分器）

买家 bobo（2026-12-29T14:33:30Z）实跑反馈：全新 PostgreSQL 17.6 下 StockLoop 基线 19 failed/
11 passed、两套解 30/30；指出竞标证据列 32 例、SELF-CHECK 仍写待独立审查；要求对照原 32 例
标注合并/变更/缺失的两项、补迁移行数及主键对平与旧接口 P95 对照的位置、给出固定提交的
工程师独立复核范围/发现/结论（已有材料指路径即可）。逐条处理：

1. **32 例 ↔ 30 例逐条对照**：`BID-RECONCILIATION.md`（32 行表）。核对结果：原 32 例中
   有变更后落点 16 项（K1–K4、K6–K8、M1–M6、P1、P2、P3）、**缺失 16 项**
   （K5 无权限 403、认证兼容 5、双跑对比 5、灰度回滚 4、P4 旧管理页 1），
   交付 30 例中 18 例可指回原项、12 例为 StockLoop 新增。没有原项被标为「合并」；
   不能把 30/30 写成原 32 例已兑现 30 例。竞标原文的题目是 Flask 2.3+SQLAlchemy 1.4
   （SQLite）→ Django 5.1+DRF 3.15（PostgreSQL）工单系统（32 例），实际交付与实跑是
   StockLoop（Django+SQLite→Django+PostgreSQL 库存预留，30 例）——该题目/技术栈差异与
   未兑现承诺已在对照文件 §4/§7/§9 如实列出，未悄悄忽略。
2. **迁移行数及主键对平**：新增 `evidence/pk/pk_solution_ref.txt`、`evidence/pk/pk_alt_ref.txt`
   与 `evidence/tools/pk_reconcile.py`。两套解均 PASS：旧→新行数 5/34/134/3000/20040 →
   4/30/114/2930/20000；丢旧 id 合计 135（全部来自隔离/重复折叠）；新 id 不在旧 id=0；
   同 id 键不符=0；`reservation_lots` 按 TASK §12.4 为新自增 id 重建表（旧 2930→新 2342，
   孤儿 0）。既有行数/报告位置：`EVIDENCE.md` §3、`verifier/test_02_migration.py` m1/m2。
3. **旧接口 P95 对照**：新增 `evidence/perf/p95_old_vs_new.txt/.json` 与
   `evidence/tools/p95_benchmark.py`。同机旧 legacy@8220（SQLite）vs 新 solution-ref@8218
   （PostgreSQL 17.6），每端点 10 预热+100 计时、独立连接。实测旧 P95 1.30–12.00 ms，
   新 P95 142.10–159.95 ms，逐端点 new/old 12.397–109.059，逐端点 P95 均值比值 32.082——
   **未达到竞标 P1 的 1.2 倍**；主因本机 psycopg 每次新建连接中位 28.71 ms 且新服务
   `CONN_MAX_AGE=0`、runserver 每请求新线程，旧服务为本地 SQLite。交付自身性能口径为
   查询条数（TASK §8，p1/p2 ≤4/≤3 通过）；P95 基准为独立补证，不计入 30 例。
4. **固定提交工程师独立复核**：`REVIEW.md`（原文）+ `evidence/review/review.json`；
   固定提交 159b07da…，结论 PASS，范围/发现见 §0.1 与 REVIEW.md。原文保留，未重写/删除审查历史。
5. **SELF-CHECK 状态**：本文件 §0 的「待独立审查」已更新为 PASS 并链接复核报告；
   `MANIFEST.sha256` 按新树重建（84 项），`README.md`/`EVIDENCE.md` 同步新增索引。
6. **未关闭事项**：竞标原文题目/32 例（尤其认证 5、双跑 5、灰度 4 等 16 项缺失）与
   P95≤1.2x 未达标；是否接受 StockLoop 作为最终交付口径或按竞标原文重建/优化，需买家明确
   （见 `BID-RECONCILIATION.md` §9）。本次不把这些写成已完成。
