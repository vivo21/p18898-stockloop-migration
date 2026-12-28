# 来源与授权说明（18898 stockloop 库存预留迁移题包）

## 1. 数据与素材

- 本题包内**全部数据为合成数据**：4 个仓库（WH-EAST/WH-SOUTH/WH-NORTH/WH-WEST，含名称与城市）、
  30 个商品（`SKU-001`..`SKU-030`，通用五金/耗材名称）、134 行旧批次、3000 行旧预留、
  2930 行旧占用、20040 行旧台账，均由 `legacy/seed_legacy.py` 以固定种子
  `SEED=20261220`、锚点 `2026-12-20T00:00:00Z` 生成，结果确定可复现。
- 仓库名、商品名、批次号、单号均为题包自创的虚构标识；不含真实公司、客户、个人信息、
  手机号、邮箱、口令或任何有效凭证；不映射任何真实库存、订单或财务数据。
- 旧系统 `legacy/legacy_site/` 与新系统 `stockloop/`、`core/` 的全部业务代码为本交付物内自写，
  未复制任何第三方业务代码、数据集或图片素材；题包内无外部 CDN、字体、图标或链接素材。
- `vendor/wheels/` 中的 wheel 为 PyPI 发布的原样二进制/纯 Python 分发包，未做修改；
  许可证文本随各 wheel 元数据一同入包。

## 2. 依赖与许可证（当场回读本机 `.venv` 的 `importlib.metadata`，2026-12-28）

| 包 | 版本 | 许可证（元数据原文） | 用途 |
|---|---|---|---|
| Django | 5.1.15 | BSD-3-Clause | 新系统/旧系统 Web 框架（ORM、迁移、runserver） |
| asgiref | 3.14.0 | BSD-3-Clause | Django 依赖（ASGI 工具） |
| sqlparse | 0.6.1 | BSD（Classifier: BSD License） | Django 依赖（SQL 解析） |
| psycopg | 3.3.11 | LGPL-3.0-only | PostgreSQL 驱动（新系统与判分器直查） |
| psycopg-binary | 3.3.11 | LGPL-3.0-only | psycopg 的二进制实现分发包 |
| tzdata | 2026.6 | Apache-2.0 | IANA 时区数据（Asia/Shanghai/UTC） |
| pytest | 9.2.0 | MIT | 判分测试运行器 |
| pluggy | 1.7.0 | MIT | pytest 依赖 |
| iniconfig | 2.3.1 | MIT | pytest 依赖 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | pytest 依赖 |
| Pygments | 2.21.1 | BSD-2-Clause | pytest 依赖（输出着色） |
| colorama | 0.4.6 | BSD（Classifier: BSD License） | pytest 在 Windows 的终端着色 |
| exceptiongroup | 1.3.1 | MIT | pytest 在 Python 3.10 的兼容依赖 |
| tomli | 2.3.0 | MIT | pytest 在 Python 3.10 的 TOML 依赖（提供 cp313 wheel，其余平台走在线安装回退） |
| typing_extensions | 4.15.0 | PSF-2.0 | pytest 兼容依赖 |

- 以上均为开源许可证，允许在交付物中用于训练、评测、改写与再分发；
  本题包未修改其源码，仅在 `requirements.txt` 锁定版本并在 `vendor/wheels/` 随包分发原始 wheel。
- **psycopg 许可证说明**：psycopg 3.3.11 的 `License-Expression` 为 `LGPL-3.0-only`
  （wheel 元数据与项目 LICENSE 一致），不是宽松的 MIT/BSD。它作为数据库驱动被应用动态引用，
  copyleft 义务落在库本身，不传染题包内自写代码；仍属开源许可，满足来源可追溯与允许改写加工。
  如交付方对 LGPL 有额外分发要求，可仅保留 `requirements.txt` 声明并在安装时从 PyPI 获取原始包，
  或在替换驱动时同步调整 `stockloop/settings.py` 的 `ENGINE`。
- PostgreSQL 17.6 为外部运行环境（本机便携版），不作为代码随包分发；题包只连接
  `127.0.0.1:5433` 上的本地实例，口令为本地开发合成常量（非真实凭证）。

## 3. 授权范围

- 题包（题面、初始工程、旧系统对照、参考解、第二正确实现、规避样本、判分器、证据文档）
  为本次委托原创，授权委托方及其客户用于 AI 模型训练、评测、改写、二次分发与再加工。
- 数据为合成数据，不含真实个人信息或第三方受版权保护内容；无需额外数据授权。
- 未被引用的第三方内容：无。若后续替换依赖或引入外部语料，应在本文件同步补充来源与许可证。
