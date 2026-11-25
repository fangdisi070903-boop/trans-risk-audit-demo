# 交易风险审计检测系统 · Demo 设计文档

> **技术栈**：Vue 3 + Element Plus + FastAPI + PostgreSQL + Docker Compose
> **最终形态**：云服务器上 `docker-compose up` 后前后端 + 数据库一键启动
> **文档用途**：直接指导编码，后续所有模块开发以此为唯一源

---

## 目录

1. [Demo 范围说明](#1-demo-范围说明)
2. [环境前置要求](#2-环境前置要求)
3. [43 条异常 → 12 条 Demo 规则映射](#3-43-条异常--12-条-demo-规则映射)
4. [数据库表结构设计](#4-数据库表结构设计)
5. [12 条规则详细定义](#5-12-条规则详细定义)
6. [后端 API 清单](#6-后端-api-清单)
7. [前端页面清单](#7-前端页面清单)
8. [项目目录结构](#8-项目目录结构)
   - [8.1 规则初始化脚本用法](#81-规则初始化脚本用法)
9. [关键设计点与经验复盘](#9-关键设计点与经验复盘)
10. [编码阶段立即生效的约束](#10-编码阶段立即生效的约束来自-advisortool-复核)
11. [阶段 1 实施日志（基础设施骨架）](#11-阶段-1-实施日志基础设施骨架--2026-10-22)
12. [阶段 2 实施日志（数据导入 + 规则配置）](#12-阶段-2-实施日志数据导入--规则配置--2026-10-22)
13. [阶段 3 实施日志（检测执行）](#13-阶段-3-实施日志检测执行--2026-10-22)
14. [阶段 4~5 实施日志（异常查询 + 报告导出）](#14-阶段-45-实施日志异常查询--报告导出--2026-10-22)
15. [阶段 6 实施日志（前端页面）](#15-阶段-6-实施日志前端页面--2026-10-22)

> **阅读顺序建议**：§1-§7 是设计规范 → §8-§10 是结构与约束 → **§11~§15 是实施事实**。任何规范与实施冲突，一律以 **§15（最新）> §14 > §13 > §12 > §11 > §1-§10** 为准，并回头修正前面的规范章节。

---

## 1. Demo 范围说明

### 1.1 做什么

| 模块 | 范围 |
|---|---|
| 数据导入 | CSV/Excel 文件上传，单次导入 → 解析 → 入库；六张业务表（合同、报关、物流、资金、发票、审批）；提供一组演示数据方便一键跑通 |
| 规则引擎 | 12 条硬编码规则（阈值可配置），点击"一键检测"执行，或按选定规则子集执行；每条规则返回命中的交易 ID 清单 |
| 异常清单 | 聚合视图：交易号、命中规则、风险等级、状态；支持按规则、风险等级、状态多维度筛选；支持导出 Excel |
| 异常详情 | 证据链查看：把同一交易的六流数据并排放置，高亮异常字段；支持标记"已核实 / 待处理 / 已关闭" |
| 规则配置 | 12 条规则列表、阈值编辑开关（如毛利从 0.6% 改为 0.5%）、规则启停 |
| 统计看板 | 异常数量趋势（按日）、规则命中分布饼图、风险等级分布 |
| Docker Compose 一键部署 | `docker-compose up` 后后端 / 前端 / PostgreSQL / pgAdmin 全部起来 |

### 1.2 不做什么（明确排除，防止范围膨胀）

| 排除项 | 替代方式 |
|---|---|
| 用户认证 / 权限管理 | Demo 单用户，不做登录 |
| 定时调度 | 手动触发即可；若需定时可后续补 APScheduler |
| 真实海关 API / 银行接口 | 全部通过文件导入 |
| 43 条规则中剩余 31 条 | 架构留扩展位，`rule_def` 表可加行 |
| AI / 机器学习检测 | 本 Demo 只做硬规则 |
| 工作流审批闭环 | 只记录"留痕缺失"异常，不做实际审批流 |
| 多租户 / 审计日志 | Demo 级别不做多租户；**审计日志（最小版）例外** —— 表已建，且导入 / 规则变更会实际写入 `audit_log`，仅 `actor` 固定为 `'system'` |
| PDF 报告生成 | 先导出 Excel，PDF 报告后续按需加 |

---

## 2. 环境前置要求

| 组件 | 版本要求 | 说明 |
|---|---|---|
| Python | 3.11+ | FastAPI 运行时 |
| Node.js | 18+ | Vite 构建 |
| npm | 9+ | 包管理器 |
| Docker | 24+ | 容器化 |
| Docker Compose | v2.20+ | 编排 |
| PostgreSQL | 16+（Docker） | 数据库 |
| OS | macOS / Linux / WSL2 | Windows 下建议用 WSL2 |

### 关键后端依赖
```
fastapi >= 0.110
uvicorn[standard] >= 0.29
sqlalchemy >= 2.0
psycopg2-binary >= 2.9
pydantic-settings >= 2.2
pandas >= 2.0
openpyxl >= 3.1
python-dateutil >= 2.8
```

### 关键前端依赖
```
vue ^3.4
vue-router ^4.3
pinia ^2.1
element-plus ^2.7
axios ^1.6
echarts ^5.5
dayjs ^1.11
```

---

## 3. 43 条异常 → 12 条 Demo 规则映射

来自 `43个异常(1).pptx` 的六类底层检测逻辑，43 条全景清单中挑选 12 条代表性的进入 Demo。

| Demo 规则 ID | Demo 规则名 | 对应 PPTX 编号 | PPTX 分类 | 底层逻辑 | Demo 保留/合并/简化说明 |
|---|---|---|---|---|---|
| 1 | 有合同无执行 | 2 | 单证勾稽比对 | DOC_CHECK | 保留 |
| 2 | 合同晚于报关 | 24 | 时间逻辑 | TIME_CHECK | 保留 |
| 3 | 有报关无付款 | 11 | 单证勾稽比对 | DOC_CHECK | 保留 |
| 4 | 第三方代付 | 14 | 单证勾稽比对 | DOC_CHECK | 保留 |
| 5 | 付汇与报关币种不一致 | 17 | 单证勾稽比对 | DOC_CHECK | 保留 |
| 6 | 实收超过发票金额 | 18 | 单证勾稽比对 | DOC_CHECK | 保留 |
| 7 | 自循环交易 | 5 | 交易路径 | LOOP_CHECK | 保留并扩展：合同口径 + 资金口径都执行取并集 |
| 8 | 低毛利/负毛利 | 20 | 盈利能力 | PROFIT | 保留（阈值 0.6% 来自 PPTX 口径） |
| 9 | 收付间隔异常 | 29 | 时间逻辑 | TIME_CHECK | 保留（阈值 <7 天 或 >180 天） |
| 10 | 客户集中度 >60% | 31 | 集中度 | COUNTERPARTY | 保留（阈值 60%） |
| 11 | 转口货物无真实位移 | 39 | 离岸转口 | LOOP_CHECK | 保留 |
| 12 | 决策审批与系统留痕缺失 | 43 | 信息流 | TRACE | 保留 |

### PPTX 中未进入 Demo 的 31 条（未来扩展）

| PPTX 编号 | 名称 | 原因 | 扩展优先级 |
|---|---|---|---|
| 1 | 关联方交易 | 需穿透工商数据，Demo 不引入 | 高 |
| 3 | 合同金额异常 | 与规则 1 同属合同流，Demo 已有 | 低 |
| 4 | 报关单真实性核对 | 需对接海关 API，Demo 不接 | 中 |
| 6 | 直发模式 | 需物流出入库证据链 | 中 |
| 7-8 | 有报关无发票/出入库 | 与规则 3 同属"缺一边"类 | 低 |
| 9 | 资金流负余额 | 与资金表字段相关 | 中 |
| 10 | 有付款无报关 | 与规则 3 方向相反 | 中 |
| 12 | 付汇方为境内主体 | 需国别判断 | 中 |
| 13 | 客户/收货方国别不一致 | 需中转白名单 | 低 |
| 15-16 | 供应商/客户不一致 | 与规则 4 同属对手方不一致类 | 中 |
| 19 | 增值税链条异常 | 需完整发票链条 | 低 |
| 21 | 购销价格倒挂 | 与规则 8 同属盈利能力类 | 中 |
| 22 | 费用占比异常 | 需费用表 | 低 |
| 23 | 合同与出运金额差异 | 需合同/报关金额比对 | 中 |
| 25-28 | 合同晚于发货/付款早于报关/发票早于报关/退税周期异常 | 同属时间逻辑 | 中 |
| 30 | 收入确认时点异常 | 需系统销货记录 | 低 |
| 32-35 | 一客户多业务员/多国别/供应商集中/一付汇方多国别 | 集中度细分 | 低 |
| 36-38 | 代理进口模式/融资性贸易/人为增加环节 | 交易模式识别 | 低 |
| 40-41 | 转口资金闭环/收益固定化 | 离岸转口细分 | 中 |
| 42 | 空壳对手方组合识别 | 需工商穿透 | 高 |

---

## 4. 数据库表结构设计

PostgreSQL，字段类型具体到编码。所有 `transaction_id` 在导入时由合同号推导或手工分配，用作六流关联键。

> **📝 §4 · 实施记录（阶段 1）** —— 本阶段实际创建 **14 张表**：context 设计的 **12 张**（六流 6 + 规则检测 5 + 辅助 1）+ 预留的 `user` + `audit_log`（§1.2 明确排除认证/审计，但按用户"先建起来"要求加上，字段极简）。原 context 注释为 11 张，差异来自 `transaction_master` 实际纳入。所有 Python 类型注解用 `Optional[X]` 而非 `X | None`，以兼容 Python 3.9+（Docker 里是 3.11，不受影响）。
>
> **🔄 §4 · 实施记录（阶段 2 字段变更）** —— 下表所有 **`BIGSERIAL PK` 实际落库为 `INTEGER PRIMARY KEY AUTOINCREMENT`**（SQLAlchemy 写法 `mapped_column(Integer, primary_key=True, autoincrement=True)`）。原因：SQLite 只对 `INTEGER PRIMARY KEY` 才自动递增，`BigInteger` 会报 `NOT NULL constraint failed: <table>.id`；改成 `Integer` 后 PostgreSQL / SQLite / MySQL 三端一致，Demo 数据量不会溢出 2^31-1。**注意**：非主键的 `BIGINT` 外键列（`anomaly.batch_id`、`anomaly_evidence.anomaly_id` / `source_id`）仍保留 `BigInteger`，因为不涉及自增。
>
> 另外两处字段级变更已落盘：① `import_task.status` 的 CHECK 增加 `done_with_errors`；② `rule_def.category` 增加对外中文名 `category_label`（映射表见 §6.4）。

### 4.1 业务事实层（6 张，四流 + 票据 + 审批）

#### `contract` 合同表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER PK | 主键（原设计 BIGSERIAL，见 §4 阶段 2 说明） |
| contract_no | VARCHAR(64) UNIQUE NOT NULL | 合同编号 |
| transaction_id | VARCHAR(64) INDEX | 所属交易（可空，导入后匹配） |
| contract_date | DATE NOT NULL | 签订日期 |
| customer_name | VARCHAR(128) NOT NULL | 客户名称 |
| customer_country | VARCHAR(64) | 客户国别 |
| supplier_name | VARCHAR(128) NOT NULL | 供应商名称 |
| supplier_country | VARCHAR(64) | 供应商国别 |
| amount | NUMERIC(18,2) NOT NULL | 合同金额 |
| currency | VARCHAR(8) NOT NULL | 币种 |
| product_desc | TEXT | 货描 |
| approval_status | VARCHAR(16) DEFAULT 'approved' | 审批状态 approved/pending/rejected |
| created_at | TIMESTAMPTZ DEFAULT now() | 入库时间 |

**索引**：`transaction_id`、`contract_date`、`customer_name`

#### `declaration` 报关表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| declaration_no | VARCHAR(64) UNIQUE NOT NULL | 报关单号 |
| transaction_id | VARCHAR(64) INDEX | |
| contract_no | VARCHAR(64) INDEX REFERENCES contract(contract_no) | |
| customs_date | DATE NOT NULL | 海关放行日期 |
| trade_country | VARCHAR(64) | 贸易国别 |
| customs_currency | VARCHAR(8) NOT NULL | 报关币种 |
| declaration_amount | NUMERIC(18,2) NOT NULL | 报关金额 |
| direction | VARCHAR(8) CHECK (direction IN ('import','export')) | import/export |
| created_at | TIMESTAMPTZ DEFAULT now() | |

**索引**：`transaction_id`、`customs_date`

#### `logistics` 物流表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| transaction_id | VARCHAR(64) INDEX | |
| shipment_no | VARCHAR(64) | 提单/运单号 |
| origin_port | VARCHAR(128) NOT NULL | 起运港 |
| dest_port | VARCHAR(128) NOT NULL | 目的港 |
| ship_date | DATE | 发运日期 |
| arrival_date | DATE | 到港日期 |
| transport_mode | VARCHAR(32) | sea/air/land |
| created_at | TIMESTAMPTZ DEFAULT now() | |

**索引**：`transaction_id`、`origin_port`、`dest_port`（规则 11 检测两端相同）

#### `payment` 资金表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| transaction_id | VARCHAR(64) INDEX | |
| contract_no | VARCHAR(64) INDEX | |
| payment_no | VARCHAR(64) UNIQUE NOT NULL | 流水号 |
| payment_date | DATE NOT NULL | 收付日期 |
| direction | VARCHAR(8) NOT NULL CHECK (direction IN ('pay','receive')) | pay/receive |
| payer_name | VARCHAR(128) NOT NULL | 付款方 |
| payee_name | VARCHAR(128) NOT NULL | 收款方 |
| amount | NUMERIC(18,2) NOT NULL | |
| currency | VARCHAR(8) NOT NULL | |
| payment_method | VARCHAR(32) | TT/L/C/... |
| created_at | TIMESTAMPTZ DEFAULT now() | |

**索引**：`transaction_id`、`payer_name`、`payee_name`（规则 4 / 7 用）、`payment_date`（规则 9 用）

#### `invoice` 发票表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| invoice_no | VARCHAR(64) UNIQUE NOT NULL | |
| transaction_id | VARCHAR(64) INDEX | |
| issue_date | DATE | |
| issuer_name | VARCHAR(128) | 开票方 |
| receiver_name | VARCHAR(128) | 受票方 |
| amount | NUMERIC(18,2) NOT NULL | 不含税 |
| tax_amount | NUMERIC(18,2) | |
| total_amount | NUMERIC(18,2) NOT NULL | 含税合计 |
| created_at | TIMESTAMPTZ DEFAULT now() | |

#### `approval_record` 审批记录表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| transaction_id | VARCHAR(64) INDEX | |
| contract_no | VARCHAR(64) | |
| approval_type | VARCHAR(32) | 合同审批/付款审批/特殊交易 |
| approver | VARCHAR(64) | 审批人 |
| approve_date | DATE | 审批日期（**允许 NULL**，NULL = 无留痕） |
| decision | VARCHAR(16) | approve/reject |
| remark | TEXT | |

**说明**：规则 12 即检测 `approve_date IS NULL` 或整条记录缺失。

---

### 4.2 规则与检测结果层

#### `rule_def` 规则定义表（可配置，12 条种子数据）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | INTEGER PK | 1~12，固定 |
| rule_code | VARCHAR(32) UNIQUE NOT NULL | 如 CONTRACT_NO_EXEC |
| rule_name | VARCHAR(128) NOT NULL | 中文名 |
| category | VARCHAR(32) NOT NULL | 六类底层：DOC_CHECK / TIME_CHECK / LOOP_CHECK / COUNTERPARTY / PROFIT / TRACE |
| risk_level | VARCHAR(8) NOT NULL CHECK (risk_level IN ('HIGH','MEDIUM','LOW')) | 风险等级 |
| threshold_json | JSONB NOT NULL | 规则阈值，如 `{"gross_margin_pct": 0.6}` |
| enabled | BOOLEAN DEFAULT true | 启停 |
| description | TEXT | 规则说明 |
| handler_class | VARCHAR(128) NOT NULL | Python 处理类路径，如 `rules.handlers.ContractNoExecHandler` |
| suggestion | TEXT | 建议核查动作 |

**索引**：`enabled`、`category`

#### `detection_batch` 检测批次表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| triggered_by | VARCHAR(32) DEFAULT 'manual' | manual/schedule |
| started_at | TIMESTAMPTZ NOT NULL | |
| finished_at | TIMESTAMPTZ | |
| total_transactions | INTEGER | 扫描交易数 |
| hit_count | INTEGER | 命中异常数 |
| rules_executed | JSONB | 本次执行的 rule id 列表 |
| status | VARCHAR(16) CHECK (status IN ('running','done','failed')) | |

#### `anomaly` 异常记录表（**父表，先写**）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| batch_id | BIGINT NOT NULL REFERENCES detection_batch(id) | |
| rule_id | INTEGER NOT NULL REFERENCES rule_def(id) | |
| transaction_id | VARCHAR(64) NOT NULL INDEX | |
| risk_level | VARCHAR(8) NOT NULL | 冗余，方便查询 |
| status | VARCHAR(16) DEFAULT 'pending' CHECK (status IN ('pending','verified','closed','false_positive')) | |
| summary | TEXT | 命中摘要 |
| detail_json | JSONB | 结构化详情 |
| assignee | VARCHAR(64) | 处理人（Demo 可空） |
| resolved_at | TIMESTAMPTZ | 处理时间 |
| remark | TEXT | 核查备注 |

**索引**：`batch_id`、`rule_id`、`transaction_id`、`status`、`risk_level`、多列 `(rule_id, status)`

#### `anomaly_evidence` 异常证据链表（**子表，后写**）

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| anomaly_id | BIGINT NOT NULL REFERENCES anomaly(id) ON DELETE CASCADE | |
| source_table | VARCHAR(32) NOT NULL CHECK (source_table IN ('contract','declaration','payment','logistics','invoice','approval')) | |
| source_id | BIGINT NOT NULL | 源表记录 id |
| source_no | VARCHAR(64) | 源单号，方便展示 |
| field_name | VARCHAR(64) | 高亮字段名 |
| field_value | TEXT | 字段值 |
| is_abnormal | BOOLEAN DEFAULT false | 是否异常字段（前端高亮） |
| description | TEXT | 与规则的关联说明 |

**索引**：`anomaly_id`（外键索引，必须有）、`(source_table, source_id)`

---

### 4.3 辅助层

#### `import_task` 导入任务表

| 字段 | 类型 | 说明 |
|---|---|---|
| id | BIGSERIAL PK | |
| table_name | VARCHAR(32) NOT NULL | 目标表 |
| file_name | VARCHAR(256) NOT NULL | |
| row_count | INTEGER | 导入行数 |
| success_count | INTEGER | 成功数 |
| error_count | INTEGER | 失败数 |
| error_detail | TEXT | 失败示例 |
| status | VARCHAR(16) CHECK (status IN ('pending','done','done_with_errors','failed')) | 阶段 2 新增 `done_with_errors`（部分行失败） |
| created_at | TIMESTAMPTZ DEFAULT now() | |

#### `transaction_master` 交易主表（方便跨表聚合查询）

| 字段 | 类型 | 说明 |
|---|---|---|
| transaction_id | VARCHAR(64) PK | 交易号 |
| transaction_type | VARCHAR(32) | import/export/entrepot |
| start_date | DATE | 最早单据日期 |
| end_date | DATE | 最晚单据日期 |
| total_amount | NUMERIC(18,2) | 交易金额（收款方向金额） |
| currency | VARCHAR(8) | |
| customer | VARCHAR(128) | |
| supplier | VARCHAR(128) | |
| has_contract | BOOLEAN DEFAULT false | 六流标记 |
| has_declaration | BOOLEAN DEFAULT false | |
| has_logistics | BOOLEAN DEFAULT false | |
| has_payment | BOOLEAN DEFAULT false | |
| has_invoice | BOOLEAN DEFAULT false | |
| has_approval | BOOLEAN DEFAULT false | |
| gross_margin_pct | NUMERIC(10,4) | 毛利率（计算后写入） |
| created_at | TIMESTAMPTZ DEFAULT now() | |

**说明**：导入完成后跑一次聚合，更新此表的六流标记和毛利字段，规则引擎主要从此表取数据。

---

## 5. 12 条规则详细定义

每条规则定义包含：`rule_code` / 数据来源 / 判断逻辑（伪 SQL） / 阈值 / 风险等级 / 命中说明模板 / 建议核查动作。带 ⭐ 的阈值来自 PPTX 业务口径。

---

### 规则 1：有合同无执行 `CONTRACT_NO_EXEC`

| 项 | 值 |
|---|---|
| 数据来源 | `contract` LEFT JOIN `declaration` / `payment` / `invoice` ON `transaction_id` OR `contract_no` |
| 判断逻辑 | 合同已批准（`approval_status = 'approved'`），且 **报关、付款、发票三者全无** |
| 阈值 | 无（硬条件） |
| 风险等级 | MEDIUM |
| 命中说明 | 合同 {contract_no}（客户 {customer_name} / 金额 {amount}）已批准但无报关、付款、发票记录 |
| 建议核查 | 核实合同是否已实际执行；未执行 → 走终止流程；已执行未录入 → 补录数据 |

```sql
SELECT c.* FROM contract c
LEFT JOIN declaration d ON c.contract_no = d.contract_no
LEFT JOIN payment p     ON c.contract_no = p.contract_no
LEFT JOIN invoice i     ON c.contract_no = i.contract_no
WHERE c.approval_status = 'approved'
  AND d.id IS NULL AND p.id IS NULL AND i.id IS NULL;
```

---

### 规则 2：合同晚于报关 `CONTRACT_AFTER_DECLARATION`

| 项 | 值 |
|---|---|
| 数据来源 | `contract c` JOIN `declaration d` ON `contract_no` |
| 判断逻辑 | `c.contract_date > d.customs_date` |
| 阈值 | 无 |
| 风险等级 | HIGH |
| 命中说明 | 合同 {contract_no} 签订于 {contract_date}，晚于报关单 {declaration_no} 放行日 {customs_date}，倒签 {gap_days} 天 |
| 建议核查 | 核实合同倒签原因；是否存在未签合同先操作的内控缺失 |

```sql
SELECT c.contract_no, c.contract_date, d.declaration_no, d.customs_date,
       (c.contract_date - d.customs_date) AS gap_days
FROM contract c JOIN declaration d ON c.contract_no = d.contract_no
WHERE c.contract_date > d.customs_date;
```

---

### 规则 3：有报关无付款 `DECLARATION_NO_PAYMENT`

| 项 | 值 |
|---|---|
| 数据来源 | `declaration d` LEFT JOIN `payment p` ON `transaction_id` |
| 判断逻辑 | 报关存在，且付款方向与报关方向匹配的记录不存在（出口 → 应存在收款；进口 → 应存在付款） |
| 阈值 | 无 |
| 风险等级 | MEDIUM |
| 命中说明 | 报关单 {declaration_no}（{direction}，金额 {declaration_amount}）无匹配的{收/付}款记录 |
| 建议核查 | 核实结算安排；是否存在长期挂账未清的应收/应付 |

```sql
SELECT d.* FROM declaration d
LEFT JOIN payment p ON d.transaction_id = p.transaction_id
  AND ((d.direction = 'export' AND p.direction = 'receive')
    OR (d.direction = 'import' AND p.direction = 'pay'))
WHERE p.id IS NULL;
```

---

### 规则 4：第三方代付 `THIRD_PARTY_PAYMENT`

| 项 | 值 |
|---|---|
| 数据来源 | `payment p` JOIN `contract c` ON `contract_no` |
| 判断逻辑 | 付款方 ≠ 合同对手方 |
| 阈值 | 无（Demo 可加白名单表） |
| 风险等级 | HIGH |
| 命中说明 | 合同 {contract_no} 约定对手方为 {counterparty}，但实际{收/付}款方为 {actual_party} |
| 建议核查 | 要求提供代付协议或三方协议；核实资金最终流向 |

```sql
SELECT p.* FROM payment p JOIN contract c ON p.contract_no = c.contract_no
WHERE (p.direction = 'receive' AND p.payer_name != c.customer_name)
   OR (p.direction = 'pay'     AND p.payee_name != c.supplier_name);
```

---

### 规则 5：付汇与报关币种不一致 `CURRENCY_MISMATCH`

| 项 | 值 |
|---|---|
| 数据来源 | `payment p` JOIN `declaration d` ON `transaction_id` |
| 判断逻辑 | `p.currency != d.customs_currency` |
| 阈值 | 无 |
| 风险等级 | MEDIUM |
| 命中说明 | 报关单 {declaration_no} 币种 {customs_currency}，但付款币种 {payment_currency} |
| 建议核查 | 核实币种换算是否有合同依据；是否存在汇率操纵嫌疑 |

```sql
SELECT p.*, d.declaration_no, d.customs_currency, d.declaration_amount
FROM payment p JOIN declaration d ON p.transaction_id = d.transaction_id
WHERE p.currency != d.customs_currency;
```

---

### 规则 6：实收超过发票金额 `RECEIVE_OVER_INVOICE`

| 项 | 值 |
|---|---|
| 数据来源 | 同一 `transaction_id` 下 `payment` 收款合计 vs `invoice.total_amount` |
| 判断逻辑 | `sum(payment where direction='receive') > sum(invoice.total_amount) + 0.01` |
| 阈值 | 差额 ≥ 0.01 元 |
| 风险等级 | MEDIUM |
| 命中说明 | 交易 {transaction_id} 实收 {total_receive} > 发票 {total_invoice}，差额 {diff_amount} |
| 建议核查 | 核实是否存在未开票收入；多收部分是否需退还或转入营业外 |

```sql
SELECT t.transaction_id,
       SUM(CASE WHEN p.direction='receive' THEN p.amount ELSE 0 END) AS total_receive,
       SUM(i.total_amount)                                           AS total_invoice
FROM transaction_master t
LEFT JOIN payment p ON t.transaction_id = p.transaction_id
LEFT JOIN invoice  i ON t.transaction_id = i.transaction_id
GROUP BY t.transaction_id
HAVING SUM(CASE WHEN p.direction='receive' THEN p.amount ELSE 0 END)
     > SUM(i.total_amount) + 0.01;
```

---

### 规则 7：自循环交易 `SELF_LOOP`

> **两种口径都执行，取并集（不再"任选其一"）**，避免漏检。

| 项 | 值 |
|---|---|
| 数据来源 | `contract` + `payment` |
| 判断逻辑 | **口径 A**：合同客户 = 合同供应商；**口径 B**：同一交易存在双向闭环付款（A→B 且 B→A） |
| 阈值 | 无 |
| 风险等级 | HIGH |
| 命中说明 | 交易 {transaction_id} 客户 {customer} 与供应商 {supplier} 为同一主体 / 存在双向闭环资金 |
| 建议核查 | 穿透客户/供应商工商信息，核实是否为关联方；交易是否有真实货物流转 |

```sql
-- 口径 A：合同客户 = 供应商
SELECT contract_no, customer_name, supplier_name FROM contract
WHERE customer_name = supplier_name AND customer_name IS NOT NULL;

-- 口径 B：同一交易下双向闭环付款
SELECT DISTINCT p1.transaction_id
FROM payment p1 JOIN payment p2
  ON  p1.transaction_id = p2.transaction_id
  AND p1.payer_name     = p2.payee_name
  AND p1.payee_name     = p2.payer_name
  AND p1.id < p2.id;
```

---

### 规则 8：低毛利/负毛利 `LOW_GROSS_MARGIN` ⭐

| 项 | 值 |
|---|---|
| 数据来源 | `transaction_master.gross_margin_pct`（聚合时计算） |
| 判断逻辑 | `gross_margin_pct < 0.6` |
| 阈值 | **0.6%**（PPTX Slide 3 item 20 集团统一口径，可配置） |
| 风险等级 | MEDIUM |
| 命中说明 | 交易 {transaction_id} 毛利率 {gross_margin_pct}%，低于阈值 0.6% |
| 建议核查 | 核实低毛利原因；是否为走量业务、融资性贸易、或亏损转移 |

**毛利率计算**（放在 `aggregate_service.py`）：
```python
# 优先资金口径
margin = (sum_receive - sum_pay) / sum_receive * 100 if sum_receive > 0 else None
# 若无资金数据，退回发票口径
# margin = (invoice_total - purchase_cost) / invoice_total * 100
```

---

### 规则 9：收付间隔异常 `PAY_GAP_ABNORMAL` ⭐

| 项 | 值 |
|---|---|
| 数据来源 | 同一 `transaction_id` 下最早/最晚 `payment_date` |
| 判断逻辑 | `gap_days < 7`（快进快出）**或** `gap_days > 180`（长期占用） |
| 阈值 | **< 7 天 或 > 180 天**（PPTX Slide 3 item 29） |
| 风险等级 | MEDIUM（<7 天）/ HIGH（>180 天长期占用） |
| 命中说明 | 交易 {transaction_id} 首次收付 {first_pay} 至末次收付 {last_pay}，间隔 {gap_days} 天 |
| 建议核查 | 快进快出核实是否无真实货物流转；长期占用核实资金占用的商业合理性 |

```sql
SELECT transaction_id,
       MIN(payment_date) AS first_pay,
       MAX(payment_date) AS last_pay,
       (MAX(payment_date) - MIN(payment_date)) AS gap_days
FROM payment GROUP BY transaction_id
HAVING (MAX(payment_date) - MIN(payment_date)) < 7
    OR (MAX(payment_date) - MIN(payment_date)) > 180;
```

---

### 规则 10：客户集中度 `CUSTOMER_CONCENTRATION` ⭐

| 项 | 值 |
|---|---|
| 数据来源 | `transaction_master` 按 `customer` 聚合 |
| 判断逻辑 | 前五大客户收入占比 > 60% |
| 阈值 | **60%**（PPTX Slide 4 item 31，可配置） |
| 风险等级 | MEDIUM |
| 命中说明 | 当前数据前五大客户收入占比 {top5_ratio}%，超过阈值 60%，前五名：{top5_list} |
| 建议核查 | 评估单一客户依赖风险；是否存在配合型交易 |

```sql
WITH total AS   (SELECT SUM(total_amount) AS grand FROM transaction_master),
ranked AS (
  SELECT customer, SUM(total_amount) AS cust_revenue,
         RANK() OVER (ORDER BY SUM(total_amount) DESC) AS rk
  FROM transaction_master GROUP BY customer
)
SELECT SUM(cust_revenue) / (SELECT grand FROM total) AS top5_ratio,
       ARRAY_AGG(customer ORDER BY rk)                 AS top5_list
FROM ranked WHERE rk <= 5;
```

---

### 规则 11：转口货物无真实位移 `ENTREPOT_NO_MOVEMENT`

| 项 | 值 |
|---|---|
| 数据来源 | `transaction_master` 中 `transaction_type = 'entrepot'` 的交易 JOIN `logistics` |
| 判断逻辑 | `origin_port = dest_port` |
| 阈值 | 两端港口字符串精确匹配（可配白名单） |
| 风险等级 | HIGH |
| 命中说明 | 转口交易 {transaction_id} 起运港与目的港均为 {port}，货物未发生真实位移 |
| 建议核查 | 核实转口交易的仓储/加工环节证据；是否存在纸面转口 |

```sql
SELECT l.* FROM logistics l
JOIN transaction_master t ON l.transaction_id = t.transaction_id
WHERE t.transaction_type = 'entrepot'
  AND l.origin_port = l.dest_port;
```

---

### 规则 12：决策审批与系统留痕缺失 `TRACE_MISSING`

| 项 | 值 |
|---|---|
| 数据来源 | `contract` LEFT JOIN `approval_record` |
| 判断逻辑 | 合同已批准（`contract.approval_status='approved'`）但 **无对应 `approval_record`**；或付款记录无付款审批 |
| 阈值 | 审批记录整条缺失 / `approve_date IS NULL` |
| 风险等级 | MEDIUM |
| 命中说明 | 合同 {contract_no} 标记为已批准，但无审批人、审批日期等系统留痕 |
| 建议核查 | 核实审批是否通过线下执行；若是，补录并评估内控漏洞 |

```sql
SELECT c.* FROM contract c
LEFT JOIN approval_record ar ON c.contract_no = ar.contract_no
  AND ar.approval_type = '合同审批'
WHERE c.approval_status = 'approved' AND ar.id IS NULL;
```

---

## 6. 后端 API 清单（FastAPI，`/api/v1` 前缀）

### 6.1 统一响应结构
```json
// 成功
{"code": 0, "data": {...}, "msg": "ok"}
// 列表（分页）
{"code": 0, "data": {"items": [...], "total": 100, "page": 1, "page_size": 20}, "msg": "ok"}
// 失败
{"code": 4001, "data": null, "msg": "合同编号重复"}
```

**接口实现总表**（截至阶段 2）：

| 模块 | 路径 | 方法 | 状态 | 实现文件 |
|---|---|---|---|---|
| 导入 | `/api/v1/import/{data_type}` | POST | ✅ | `routers/import_router.py` + `services/import_service.py` |
| 导入 | `/api/v1/import/template/{data_type}` | GET | ✅ | `routers/import_router.py` + `services/import_service.py` |
| 规则 | `/api/v1/rules` | GET | ✅ | `routers/rule_router.py` + `services/rule_service.py` |
| 规则 | `/api/v1/rules/{rule_id}` | PATCH | ✅ | `routers/rule_router.py` + `services/rule_service.py` |
| 检测 | `/api/v1/detect` | POST | ✅ | `routers/detect_router.py` + `services/detection_service.py` + `rules/*` |
| 检测 | `/api/v1/detection/batches`、`/{batch_id}` | GET | ⏸ | 待开发 |
| 健康 | `/health` | GET | ✅ | `main.py`（不在 `/api/v1` 下） |
| 根 | `/` | GET | ✅ | `main.py` |
| 交易 | `/api/v1/transactions` 等 2 个 | GET | ⏸ | 待开发 |
| 异常 | `/api/v1/anomalies/*` 4 个 | GET/PUT/POST | ⏸ | 待开发 |
| 统计 | `/api/v1/stats/*` 4 个 | GET | ⏸ | 待开发 |
| 演示 | `/api/v1/demo/seed` | POST | ⏸ | 待开发 |

**错误码约定**（各模块累计）：

| code | HTTP | 含义 | 提出方 |
|---|---|---|---|
| 0 | 200 | 成功 | 全局 |
| 4001 | 404 | 资源不存在（规则不存在 / `rule_ids` 含未知编号） | 规则配置、检测 |
| 4002 | 400 | 请求体为空 / 无有效字段 | 规则配置 |
| 4003 | 400 | 参数枚举非法（category / risk_level / 日期区间 / 规则已禁用） | 规则配置、导入、检测 |
| 5001 | 500 | 检测执行内部异常（批次已置 `failed`） | 检测 |
| — | 400 | 导入：data_type 非法 / 文件类型非法 / 文件为空 | 数据导入（走 FastAPI 默认 `detail` 结构） |
| — | 500 | 导入：Excel 解析失败等内部异常 | 数据导入 |

---

### 6.2 数据导入

> **📝 设计变更（阶段 1）** —— 原设计 `POST /import/upload`（multipart 含 `table_name` 字段）改为 `POST /import/{data_type}` 路径参数风格（更干净），新增模板下载接口；data_type 值中 `customs` 映射到 DB 表 `declaration`（用户口径/海关术语 → 内部表名），避免后续规则引擎 JOIN 键断裂。

| 方法 | 路径 | 入参 | 出参 | 说明 | 实施状态 |
|---|---|---|---|---|---|
| **POST** | `/import/{data_type}` | `multipart/form-data`: `file`（Excel） + 可选 `skip_header=1` | `ImportResultResponse`（见下方） | Excel → 表头映射 → 校验 → 入库 + 写 audit_log | ✅ 阶段 2 已实现 |
| **GET** | `/import/template/{data_type}` | 无 | Excel 文件下载（openpyxl 动态生成） | 下载该 data_type 的标准导入模板（带示例行） | ✅ 阶段 2 已实现 |
| GET | `/import/tasks` | `?page=1&page_size=20` | 分页列表 | 导入任务历史 | ⏸ 待实现（`import_task` 表已写入，缺查询接口） |
| POST | `/transaction/aggregate` | 无 | `{"updated": 200}` | 导入后触发 `transaction_master` 聚合更新 | ⏸ 待实现（属交易查询模块） |

**已实现的 2 个端点的真实路径**（`/api/v1` 前缀由 `main.py` 挂载）：

```
POST /api/v1/import/{data_type}            → app/routers/import_router.py::import_excel
GET  /api/v1/import/template/{data_type}   → app/routers/import_router.py::download_template
```

**`data_type` 白名单**（`import_router.VALID_DATA_TYPES`，与 `import_service.DATA_TYPE_TO_MODEL` 一一对应）：`contract` / `customs` / `logistics` / `payment` / `invoice` / `approval`，非法值返回 **HTTP 400**。文件扩展名仅接受 `.xlsx` / `.xls`；空文件返回 400；`do_import` 内部异常返回 500。

**`ImportResultResponse` 契约**：
```jsonc
{
  "code": 0,
  "data": {
    "data_type": "contract",           // 用户传入
    "db_table": "contract",            // 实际落库表（customs → declaration）
    "file_name": "合同2025Q1.xlsx",
    "row_count": 50,                   // 除去表头的总行数
    "success_count": 48,
    "error_count": 2,
    "errors": [                        // 只有 error_count > 0 才有
      {"row_num": 3, "field": "contract_no", "reason": "必填字段为空"},
      {"row_num": 27, "field": "amount",      "reason": "金额无法解析：'abc元'"}
    ],
    "skipped": 0,                      // 预留：未来 dry_run/skip 场景
    "import_task_id": 12,              // import_task 表主键
    "audit_log_id": 45                 // 同步写 audit_log 的主键
  },
  "msg": "ok"
}
```

**data_type → db_table 映射**（硬编码在 `backend/app/services/import_service.py` 的 `DATA_TYPE_TO_MODEL`）：
```
contract  → contract
customs   → declaration   ← 用户叫 customs，表里叫 declaration
logistics → logistics
payment   → payment
invoice   → invoice
approval  → approval_record
```

**字段校验规则**（硬编码在 `backend/app/services/import_service.py` 的 `VALIDATORS` 字典）：
| 校验类型 | 规则 | 错误信息 |
|---|---|---|
| 必填 | 按表 NOT NULL 列清单校验 | `{field} 必填` |
| 日期 | `YYYY-MM-DD` 或 `YYYY/MM/DD`，openpyxl date cell 直接取 `.date()` | `{field} 日期格式错误` |
| 金额 | 去千分位、去货币符号、strip 后 `float()` 能解析 | `{field} 金额无法解析` |
| 枚举 | 按 model 的 `CheckConstraint` 清单校验（如 `direction IN ('import','export')`） | `{field} 枚举值非法，允许值：['import','export']` |

**transaction_id 对齐**（严格遵循 §10.1）：每行导入前先判空，`transaction_id` 缺失则：
1. 有 `contract_no` → `f"TX-{contract_no}"`
2. 两者都没有 → `f"TX-{db_table}-auto-{seq:03d}"`（`seq` 为该 Excel 内递增序号，避免同批次内唯一冲突）
3. 已有值 → **原样保留**
4. 回填到该行的 dict 再入库

**实现细节（阶段 2 落盘）**：

| 项 | 实现 |
|---|---|
| 依赖 | `openpyxl`（不进 pandas，避免大依赖）；`load_workbook(BytesIO, read_only=True, data_only=True)` |
| 表头映射 | `HEADER_ALIASES: {data_type: {Excel列名(中/英) → DB字段名}}`，`_build_header_map()` 单次归一 |
| 必填清单 | `REQUIRED_FIELDS: {data_type: [DB 列]}` |
| 枚举清单 | `ENUM_VALUES: {(data_type, field): [允许值]}` |
| 类型标记 | `DATE_FIELDS` / `AMOUNT_FIELDS`；`_parse_date()` 覆盖 openpyxl `date` / `datetime` / 字符串 `YYYY-MM-DD` / `YYYY/MM/DD` |
| 入库方式 | 逐行校验通过 → `db.bulk_insert_mappings(Model, success_rows)` + `flush()` |
| 事务 | `bulk_insert` 失败整批回滚并作为 `__batch__` 错误项返回；`import_task` / `audit_log` 成功后统一 `commit()` |
| 失败行语义 | 单行内多个字段错误 → 产生多条 `errors[]`（故 `error_count` 可能 > 失败行数） |
| 模板生成 | `generate_template()` 用非 read_only 模式写表头（加粗 + 深蓝底 + 居中）+ 1 行示例 + 自动列宽，返回 `(BytesIO, filename)` |

**审计留痕**：导入成功后写 1 条 `audit_log`（`actor='system'`, `action='import'`, `target='{data_type}:{file_name}'`, `detail=` 完整结果 JSON），同时写 1 条 `import_task`（`status` = `done` / `done_with_errors`）。

### 6.3 交易查询

> **实施状态**：⏸ 未实现（阶段 3）。依赖 `transaction_master` 聚合（`aggregate_service.py` 仍是 TODO）。

| 方法 | 路径 | 入参 | 出参 |
|---|---|---|---|
| GET | `/transactions` | `?page=1&page_size=20&customer=&transaction_type=&keyword=` | 分页列表 |
| GET | `/transactions/{transaction_id}` | path param | `transaction_master` + 六流数据汇总 JSON |

### 6.4 规则配置

> **📝 设计变更（阶段 2）** —— 原设计 `PUT /rules/{rule_id}` 改为 **`PATCH /rules/{rule_id}`**（语义：部分字段更新，只传要改的字段即可，未传字段保持原值）；列表接口新增 `category_label` 中文字段与 `category` 过滤参数。

| 方法 | 路径 | 入参 | 出参 |
|---|---|---|---|
| GET | `/rules` | `?category=&enabled=&risk_level=`（均可选，用于筛选） | 全部规则定义（含阈值 JSON） |
| **PATCH** | `/rules/{rule_id}` | body 全部字段可选：`{"enabled": true, "threshold_json": {...}, "risk_level": "HIGH", "suggestion": "..."}` | 更新后的 rule |

**已实现的端点真实路径**：

```
GET   /api/v1/rules            → app/routers/rule_router.py::get_rules   （✅ 阶段 2）
PATCH /api/v1/rules/{rule_id}  → app/routers/rule_router.py::patch_rule  （✅ 阶段 2）
```

**筛选参数**：`category`（大小写不敏感，内部 `upper()`） / `enabled`（`true`/`false`） / `risk_level`（大小写不敏感）。非法 `category` / `risk_level` → `4003`。

**PATCH 语义**：
- 所有字段可选，`payload.model_dump(exclude_unset=True)` 决定改动范围，未传字段保持原值。
- `threshold_json` 为 **key 级合并**（非整体替换）：
  ```jsonc
  // 规则 9 原阈值 {"min_gap_days": 7, "max_gap_days": 180}
  PATCH /api/v1/rules/9  {"threshold_json": {"max_gap_days": 90}}
  // 结果 {"min_gap_days": 7, "max_gap_days": 90}   ← min_gap_days 保留
  ```
- `risk_level` 自动 `strip().upper()` 归一。
- 任一字段校验失败 → 整体 `db.rollback()`，**不会部分写入**。

**`RuleItem` 契约**（`GET /rules` 的 `data.items[]`）：
```jsonc
{
  "id": 8,                                  // 规则编号 (DB PK, 1~12)
  "rule_code": "LOW_GROSS_MARGIN",          // 规则编码
  "rule_name": "低毛利/负毛利",               // 名称
  "category": "PROFIT",                     // 维度（六类底层代码）
  "category_label": "收益结构",              // 维度中文名（见下表）
  "risk_level": "MEDIUM",                   // 风险等级 HIGH/MEDIUM/LOW
  "threshold_json": {"gross_margin_pct": 0.6},  // 阈值
  "enabled": true,                          // 启用状态
  "description": "毛利率低于 0.6%",           // 说明
  "suggestion": "核实低毛利原因；...",
  "handler_class": "rules.rule_08_low_gross_margin.LowGrossMarginHandler",
  "created_at": "2026-10-22T09:03:27"
}
```

**`data` 包装**（沿用 §6.1 列表结构）：
```jsonc
{"code": 0, "data": {"items": [ /* RuleItem... */ ], "total": 12}, "msg": "ok"}
```

**六类规则维度对照表**（`category` ↔ `category_label`）：

| category（DB 底层代码） | category_label（中文名） | 本 Demo 覆盖规则 |
|---|---|---|
| `DOC_CHECK` | 单证勾稽 | 1 / 3 / 4 / 5 / 6 |
| `TIME_CHECK` | 时序校验 | 2 / 9 |
| `LOOP_CHECK` | 路径闭环 | 7 / 11 |
| `COUNTERPARTY` | 对手方画像 | 10 |
| `PROFIT` | 收益结构 | 8 |
| `TRACE` | 留痕核验 | 12 |

**错误码**：`4001` = 规则不存在；`4002` = 请求体为空（无任何可更新字段）；`4003` = 枚举值非法（risk_level / category）。

**审计留痕**：每次 `PATCH` 写入 1 条 `audit_log`（`actor='system'`, `action='rule_update'`, `target='rule:{rule_id}'`, `detail={rule_id, rule_code, changed_fields, before, after}`），与 §1.3 的留痕要求一致。

**种子初始化**（阶段 2 修订）：
- `backend/app/seed_rules.py::seed_rule_def(db, force_reset=False)` —— **非破坏幂等**：只补插库里缺失的 id，已有规则（含用户改过的 `threshold_json` / `enabled`）原样保留。启动时由 `main.py` lifespan 调用。
- `backend/scripts/init_rules.py` —— 手动初始化脚本（见 §8.1 与 §12）。

### 6.5 检测执行

> **📝 设计变更（阶段 3）** —— 原设计 `POST /detection/run` 改为 **`POST /detect`**（与用户口径对齐）；批次状态由 `running / done / failed` 改为 **`running / success / failed`**（D15）；阶段 3 首版只落地 **规则 1~6**（D16），后续补齐 **规则 7~12**，现已 **12 条全部实现**。
>
> **实施状态**：`POST /detect` ✅ 阶段 3 已实现；批次查询 2 个端点 ⏸ 待实现。

| 方法 | 路径 | 入参 | 出参 | 状态 |
|---|---|---|---|---|
| **POST** | `/detect` | body: `{"date_from": "2025-01-01", "date_to": "2025-12-31", "rule_ids": [1,2,3]}` | `DetectResultData`（见下） | ✅ |
| GET | `/detection/batches` | `?page=1&page_size=20` | 批次分页列表 | ⏸ |
| GET | `/detection/batches/{batch_id}` | path | 批次详情 + 按规则命中汇总 | ⏸ |

**真实路径**：
```
POST /api/v1/detect  → app/routers/detect_router.py::detect
```

**请求体 `DetectRequest`**：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `date_from` | `date` | ✅ | 数据时间范围起（含）。按各流主日期字段过滤：`contract.contract_date` / `declaration.customs_date` / `payment.payment_date` / `invoice.issue_date` / `logistics.ship_date` / `approval_record.approve_date`，日期为 `NULL` 的行**始终保留**（避免漏检） |
| `date_to` | `date` | ✅ | 数据时间范围止（含）。校验 `date_from <= date_to`，否则 `4003` |
| `rule_ids` | `int[]` | ⬜ | 要执行的规则编号列表。不传 = 全部已启用规则。规则不存在 → `4001`；规则已禁用 → `4003`；无对应规则函数 → 跳过并计入 `skipped_rules`（当前 12 条均已实现，正常不会触发） |

**响应 `DetectResultData`**（`code:0`）：

```jsonc
{
  "code": 0,
  "data": {
    "batch_id": 7,                       // 检测任务 ID（detection_batch.id）
    "status": "success",                 // running → success / failed
    "date_from": "2025-01-01",
    "date_to": "2025-12-31",
    "total_hits": 23,                    // 命中总数（写入 anomaly 的行数）
    "rule_hit_counts": [                 // 各规则命中数
      {"rule_id": 1, "rule_code": "CONTRACT_NO_EXEC", "rule_name": "有合同无执行", "hit_count": 3},
      {"rule_id": 2, "rule_code": "CONTRACT_AFTER_DECL", "rule_name": "合同晚于报关", "hit_count": 8}
    ],
    "transaction_count": 42,             // 数据时间范围内覆盖的业务对象数（transaction_id 去重）
    "skipped_rules": [],                 // 未执行的规则及原因（12 条全部实现后通常为空）
    "duration_ms": 37,
    "started_at": "2026-10-22T10:11:03",
    "finished_at": "2026-10-22T10:11:03"
  },
  "msg": "ok"
}
```

**规则函数统一签名（§5 落地约定）**：

```python
# backend/app/rules/rule_01_contract_no_exec.py
def check_contract_no_exec(context) -> list[dict]:
    ...
```

- 每个规则**一个独立文件**，模块内只暴露一个 `check_<rule_snake>()` 函数。
- 返回命中列表，每项 dict 固定 5 个键：

```jsonc
{
  "transaction_id": "TX-HT2025001",              // ① 业务对象 ID
  "summary": "合同 HT2025001 已批准但无报关/付款/发票记录",  // ② 命中描述
  "evidence": [                                   // ③ 证据字段（列表，逐条落 anomaly_evidence）
    {"source_table": "contract", "source_id": 1, "source_no": "HT2025001",
     "field_name": "approval_status", "field_value": "approved",
     "is_abnormal": false, "description": "合同已批准"},
    {"source_table": "declaration", "source_id": 0, "source_no": null,
     "field_name": "id", "field_value": "NULL",
     "is_abnormal": true, "description": "无关联报关单"}
  ],
  "risk_level": "MEDIUM",                         // ④ 风险等级
  "suggestion": "核实合同是否已实际执行；未执行走终止流程"   // ⑤ 建议动作
}
```

- `evidence[].source_table` 必须属于 `('contract','declaration','payment','logistics','invoice','approval')`（`anomaly_evidence` 的 CHECK 约束）；查无记录时用 `source_id=0` 占位。
- **风险等级 / 建议动作的最终取值以 `rule_def` 为准** —— 引擎会用 DB 里（可被 §6.4 PATCH 改过）的 `risk_level` / `suggestion` **覆盖**规则函数返回值，保证"规则配置"对检测结果生效。

**`context` 契约（`app/rules/context.py::DetectionContext`）**：

| 成员 | 返回 | 说明 |
|---|---|---|
| `ctx.contracts()` | `list[Contract]` | 按 `contract_date` 过滤，**懒加载**（首次访问才查库） |
| `ctx.declarations()` | `list[Declaration]` | 按 `customs_date` 过滤 |
| `ctx.payments()` | `list[Payment]` | 按 `payment_date` 过滤 |
| `ctx.invoices()` | `list[Invoice]` | 按 `issue_date` 过滤（`NULL` 保留） |
| `ctx.logistics()` | `list[Logistics]` | 按 `ship_date` 过滤（`NULL` 保留） |
| `ctx.approvals()` | `list[ApprovalRecord]` | 按 `approve_date` 过滤（`NULL` 保留） |
| `ctx.index(table, key)` | `dict[str, list]` | 通用索引，如 `ctx.index("payment", "contract_no")` |
| `ctx.transaction_ids()` | `set[str]` | 六流 `transaction_id` 去重集合，用于 `transaction_count` |
| `ctx.rule_threshold(rule_id)` | `dict` | 取该规则 `threshold_json`（已合并用户改动） |

**引擎流程（`app/services/detection_service.py`）**：

1. 校验 `rule_ids` → 解析出「执行清单」+「跳过清单」。
2. 创建 `detection_batch`（`status='running'`, `started_at`, `triggered_by='manual'`）→ **先 commit**，保证任务可查。
3. 构造 `DetectionContext(db, date_from, date_to)`，按执行清单逐条调用规则函数。
4. 每条 hit → 写 1 行 `anomaly`（`batch_id`, `rule_id`, `transaction_id`, `risk_level`, `summary`, `detail_json`），flush 取 `anomaly.id` → 批量写 `anomaly_evidence`。
5. 汇总 `rule_hit_counts`，更新批次 `status='success'`, `finished_at`, `total_transactions`, `hit_count`, `rules_executed`。
6. 写 `audit_log`（`action='detect'`, `target='batch:{id}'`），commit。
7. 任一步异常 → 批次置 `status='failed'` 并 commit，HTTP 500 返回 `{"code": 5001, "msg": "..."}`。

**错误码补充**：

| code | HTTP | 含义 |
|---|---|---|
| 4001 | 404 | `rule_ids` 里有不存在的规则 |
| 4003 | 400 | `date_from > date_to` / 规则已禁用 / 无任何可执行规则 |
| 5001 | 500 | 检测执行内部异常（批次已置 `failed`） |

### 6.6 异常清单

> **实施状态**：✅ 阶段 4 已实现（按用户口径挂 `/exceptions`，`PUT` 改为 `PATCH /{id}/status`）；✅ 阶段 5 已实现导出（按用户口径 `GET /report/export`，不再是 `POST /exceptions/export`）
>
> **统一响应**：`{"code": 0, "message": "ok", "msg": "ok", "data": {...}}` —— 新增 `message`，保留 `msg` 兼容既有前端。
>
> **处置状态枚举**（存储码 ↔ 中文）：`pending` 待核查 / `verified` 确认异常 / `false_positive` 误报 / `closed` 已整改；接口两种写法都接受，返回同时给 `status` 与 `status_label`。
>
> **处置记录**：不新增表，每次状态/处置人/备注变更写一条 `audit_log`（`action='exception_status'`, `target='anomaly:{id}'`），详情接口按 `log_id` 升序返回 `disposition_records`（D25）。

| 方法 | 路径 | 入参 | 出参 |
|---|---|---|---|
| GET | `/exceptions` | `?page=1&page_size=20&batch_id=&rule_id=&risk_level=&status=&date_from=&date_to=`（时间范围按 `anomaly.created_at`） | 异常分页列表（`total/page/page_size` + `evidence_count`） |
| GET | `/exceptions/{exception_id}` | path | 异常详情：命中规则快照（含阈值）/ 命中描述 / 证据字段对比 / 六流关联单据 / 建议核查动作 / 处置状态 / 处置记录 |
| PATCH | `/exceptions/{exception_id}/status` | body: `{"status": "已整改", "assignee": "张三", "remark": "核实已开票"}` | 更新后的状态视图（含 `previous_status` / `resolved_at` / `changed`） |
| GET | `/report/export` | `?batch_id=&rule_id=&risk_level=&status=&date_from=&date_to=`（与列表同口径） | Excel 文件流（`汇总` + `异常明细`），文件名 `异常清单_YYYYMMDD_HHMMSS.xlsx` |

> **导出实现（阶段 5）**：`services/report_service.py` 复用 `exception_service.build_anomaly_query`，筛选口径与列表完全一致。
> `汇总` Sheet 含筛选条件、异常总数、HIGH/MEDIUM/LOW 分布（数量 + 占比）、结果涉及任务的任务信息；`异常明细` 为 9 列（序号、业务对象、规则编号、规则名称、命中描述、证据、风险等级、处置状态、建议动作），证据按 `anomaly_evidence` 拼接，无落库证据回退 `detail_json.evidence`（D26）。
> 每次导出写 `audit_log`（`action='report_export'`, `target='report:exceptions'`），记录筛选快照 / 总数 / 批次 / 文件名 / 文件大小；参数非法返回 `code=4003`（HTTP 400），空结果仍导出带表头的文件。

### 6.7 统计看板

> **实施状态**：⏸ 未实现（阶段 6）

| 方法 | 路径 | 入参 | 出参 |
|---|---|---|---|
| GET | `/stats/summary` | 无 | `{"total_transactions": 200, "total_anomalies": 45, "high_risk": 8, "pending": 10}` |
| GET | `/stats/trend` | `?days=30` | `[{"date": "2025-01-01", "hit_count": 5}, ...]` |
| GET | `/stats/by_rule` | 无 | `[{"rule_code": "...", "rule_name": "...", "hit_count": 12}, ...]` |
| GET | `/stats/by_risk` | 无 | `[{"risk_level": "HIGH", "count": 8}, ...]` |

### 6.8 演示数据

> **实施状态**：⏸ 未实现（阶段 6）

| 方法 | 路径 | 入参 | 出参 |
|---|---|---|---|
| POST | `/demo/seed` | 无 | `{"inserted": {"contract": 50, ...}}` | 一键灌入演示数据（含命中样本） |

---

## 7. 前端页面清单（Vue3 + Element Plus）

### 7.1 路由总表

| 路由 | 页面名称 | 核心组件 | 关键字段 |
|---|---|---|---|
| `/dashboard` | 风险总览 | 指标卡 + `BaseChart`（ECharts） | 异常总数/待核查/确认异常/高风险 + 风险饼图 + 六维柱图 + 近 7 天趋势 + 最近异常 |
| `/transactions` | 交易查询 | `ElTable` + 筛选条 | transaction_id / customer / amount / gross_margin_pct / 六流勾选图标 |
| `/transactions/:id` | 交易详情 | `Tabs`（六流六张） | 合同 / 报关 / 物流 / 资金 / 发票 / 审批 各一 Tab |
| `/import` | 数据导入 | `ElTabs`（六类）+ `ElUpload` + 结果表 | 六个 Tab（合同/报关/物流/资金/发票/审批）：模板下载、上传、导入统计、失败行 |
| `/rules` | 规则库 | `ElTable`（展开行）+ 阈值编辑 Dialog | 编号 / 名称 / 维度 / 风险等级 / 阈值 / 启用状态；启停与阈值更新；说明展开行 |
| `/detection` | 检测执行 | `RuleSelect` + `RunButton` + `BatchList` | 规则多选 + 执行按钮 + 批次历史 |
| `/exceptions` | 异常清单 | `ElTable` + 顶部筛选条 + `ExportBtn` | 异常ID / rule_code / rule_name / transaction_id / risk_level / summary / status / 操作 |
| `/exceptions/:id` | 异常详情 + 证据链 | 风险摘要 + 证据对比表 + 六流 Collapse + 处置表单 + 处置时间线 | 命中摘要 / 判断逻辑 / 阈值 / 证据高亮 / 关联单据 / 建议动作 / 状态处置 / 处置记录 |

### 7.2 关键页面模块说明

#### `/dashboard` 统计看板
- 4 张指标卡：异常总数 / 待核查 / 确认异常 / 高风险
- 饼图：HIGH / MEDIUM / LOW 异常占比
- 柱状图：六类固定维度（单证勾稽 / 时序校验 / 路径闭环 / 对手方画像 / 收益结构 / 留痕核验）命中数
- 折线图：近 7 天每日命中的异常数
- 最近异常：最新 5 条，点击行进入 `/exceptions/:id`
- 实现说明（D27）：无独立统计接口，指标与分布通过 `GET /exceptions` 的 `total` 精确计数；维度与趋势基于最近 100 条命中聚合

#### `/exceptions/:id` 异常详情（审计员核心工作流）
- **顶部**：异常摘要卡（规则名、风险等级、命中说明）
- **中部**：证据链时间轴 / 表格 —— 显示 `anomaly_evidence` 全部记录，`is_abnormal=true` 的行红色高亮
- **下方**：同交易六流并排卡（调用 `/transactions/:id` 接口），让审计员一眼看到整个业务链条
- **右侧抽屉**：处置表单（status 下拉、assignee、remark 多行、保存按钮）

---

## 8. 项目目录结构

> **📝 阶段 2 更新** —— 下面这棵树是**实际磁盘现状**（生成时间 2026-10-22）。`✅` = 已落盘且有实现，`⏸` = 目录/文件待建。完整文件级清单见 §11.3（阶段 1）与 §12.6（阶段 2 增量）。

```
交易风控审计检测系统/
├── docker-compose.yml                  # ✅ backend + frontend + postgres + pgadmin
├── .env.example                        # ✅ DB 密码、端口、VITE_API_BASE_URL
├── PROJECT_CONTEXT.md                  # ✅ 本文件（唯一设计源）
├── README.md
├── 43个异常(1).pptx                    # 需求来源
│
├── backend/                            # FastAPI
│   ├── requirements.txt                # ✅ fastapi/uvicorn/sqlalchemy/psycopg2/pydantic/openpyxl/python-multipart
│   ├── Dockerfile
│   ├── alembic.ini                     # ⏸ 未创建（见 T5）
│   ├── alembic/versions/               # ⏸ 未创建
│   │
│   ├── scripts/                        # ⭐ 阶段 2 新增：运维/初始化脚本目录
│   │   └── init_rules.py               # ✅ 12 条规则初始化（--check / 幂等补齐 / --force）
│   │
│   ├── tests/                          # ⭐ 阶段 3 新增：可直接 python 运行的测试脚本
│   │   └── test_detection.py           # ✅ T1~T7 共 7 组（检测执行模块）
│   │
│   ├── data/demo_csv/                  # ⏸ 演示 CSV（空目录）
│   │
│   └── app/
│       ├── __init__.py                 # ✅
│       ├── main.py                     # ✅ lifespan create_all + seed + CORS + /health + / + 挂 2 个 router
│       ├── config.py                   # ✅ DATABASE_URL / CORS_ORIGINS / APP_*
│       ├── database.py                 # ✅ engine + SessionLocal + Base + get_db + 14 模型 import 触发
│       ├── seed_rules.py               # ✅ 12 条 rule_def SEED_ROWS + seed_rule_def(force_reset=False)
│       │
│       ├── models/                     # ✅ 14 张表 ORM（主键 Integer，其他 BIGINT 外键保留 BigInteger）
│       │   ├── __init__.py             # ✅ 集中 import
│       │   ├── contract.py             # ✅
│       │   ├── declaration.py          # ✅
│       │   ├── logistics.py            # ✅
│       │   ├── payment.py              # ✅
│       │   ├── invoice.py              # ✅
│       │   ├── approval.py             # ✅ → 表名 approval_record
│       │   ├── rule_def.py             # ✅
│       │   ├── detection_batch.py      # ✅
│       │   ├── anomaly.py              # ✅
│       │   ├── anomaly_evidence.py     # ✅
│       │   ├── import_task.py          # ✅ status CHECK 含 done_with_errors
│       │   ├── transaction_master.py   # ✅
│       │   ├── user.py                 # ✅ 极简空模型
│       │   └── audit_log.py            # ✅ 极简（已被导入/规则模块实际写入）
│       │
│       ├── schemas/                    # Pydantic 契约
│       │   ├── __init__.py             # ✅ 空
│       │   │   ├── import_schema.py        # ✅ 阶段 2
│       │   │   ├── rule_schema.py          # ✅ 阶段 2
│       │   │   ├── detect_schema.py        # ✅ 阶段 3
│       │   │   ├── exception_schema.py     # ✅ 阶段 4
│       │   │   ├── common.py               # ⏸ Page / ApiResponse
│       │   │   ├── transaction_schema.py   # ⏸
│       │   │   └── detection_schema.py     # ⏸ 批次查询用（detect_schema 已覆盖执行）
│       │   └── anomaly_schema.py           # ⏸
│       │
│       ├── services/                   # 业务服务层
│       │   ├── __init__.py             # ✅ 空
│       │   ├── import_service.py       # ✅ 阶段 2：Excel 解析/校验/入库/模板/审计
│       │   ├── rule_service.py         # ✅ 阶段 2：CATEGORY_LABELS / list_rules / update_rule
│       │   ├── detection_service.py    # ✅ 阶段 3：_resolve_rules / _persist_hits / run_detection
│       │   ├── exception_service.py    # ✅ 阶段 4：build_anomaly_query / 列表 / 详情 / 状态更新
│       │   ├── report_service.py       # ✅ 阶段 5：异常清单 Excel（汇总 + 明细 + 审计）
│       │   ├── aggregate_service.py    # ⏸ transaction_master 聚合 + 毛利计算
│       │   └── export_service.py       # ⏸ 已由 report_service.py 取代
│       │
│       ├── routers/                    # 路由
│       │   ├── __init__.py             # ✅ 空
│       │   ├── import_router.py        # ✅ 阶段 2（2 端点）
│       │   ├── rule_router.py          # ✅ 阶段 2（2 端点）
│       │   ├── detect_router.py        # ✅ 阶段 3（1 端点 POST /detect）
│       │   ├── exception_router.py     # ✅ 阶段 4（3 端点 /exceptions）
│       │   ├── report_router.py        # ✅ 阶段 5（1 端点 GET /report/export）
│       │   ├── transaction_router.py   # ⏸
│       │   └── stats_router.py         # ⏸
│       │
│       ├── rules/                      # 规则引擎（每条规则一个文件 + 一个 check_xxx 函数）
│       │   ├── __init__.py             # ✅ RULE_FUNCTIONS 注册表 + IMPLEMENTED_RULE_IDS
│       │   ├── context.py              # ✅ DetectionContext（六流懒加载 + 索引 + 阈值）
│       │   ├── evidence.py             # ✅ ev() 证据项构造工具
│       │   ├── rule_01_contract_no_exec.py       # ✅ check_contract_no_exec
│       │   ├── rule_02_contract_after_decl.py    # ✅ check_contract_after_decl
│       │   ├── rule_03_decl_no_payment.py        # ✅ check_decl_no_payment
│       │   ├── rule_04_third_party_pay.py        # ✅ check_third_party_pay
│       │   ├── rule_05_currency_mismatch.py      # ✅ check_currency_mismatch
│       │   ├── rule_06_receive_over_invoice.py   # ✅ check_receive_over_invoice
│       │   ├── base.py                 # ⏸ 不需要（统一签名即可，不引入 ABC）
│       │   └── rule_07~12_*.py         # ✅ 阶段 3：自循环 / 毛利 / 收付间隔 / 集中度 / 转口 / 留痕
│       │
│       └── demo/                       # 
│           └── __init__.py             # ✅ 空包（seed.py ⏸）
│
├── frontend/                           # Vue3 + Element Plus + ECharts（5 个页面已实现）
│   ├── package.json / Dockerfile / nginx.conf / vite.config.ts / tsconfig*.json
│   └── src/
│       ├── main.ts / App.vue / env.d.ts
│       ├── router/index.ts             # ✅ 8 路由（5 已实现 + 3 占位）
│       ├── api/
│       │   ├── request.ts              # ✅ 唯一 axios 实例 + 统一解包/错误提示 + Blob
│       │   ├── import.ts               # ✅ 模板下载 / Excel 上传
│       │   ├── exceptions.ts           # ✅ 列表 / 详情 / 状态 / 导出
│       │   └── rules.ts                # ✅ 规则列表 / 启停 / 阈值更新
│       ├── components/BaseChart.vue     # ✅ ECharts 包装（自适应 + 销毁）
│       ├── constants/enums.ts          # ✅ 风险/状态/六维/阈值文案
│       ├── utils/download.ts           # ✅ Content-Disposition 解析 + Blob 保存
│       ├── layouts/MainLayout.vue      # ✅ 菜单绝对路径 + 详情页高亮父级
│       └── views/
│           ├── Dashboard.vue           # ✅ 风险总览（指标 + 三图 + 最近异常）
│           ├── RuleLibrary.vue         # ✅ 规则库（启停 + 阈值编辑 + 展开说明）
│           ├── ImportView.vue          # ✅ 数据导入（六 Tab + 失败行）
│           ├── ExceptionList.vue       # ✅ 异常清单（筛选/排序/分页/导出）
│           ├── ExceptionDetail.vue     # ✅ 异常详情（摘要/证据/单据/处置/时间线）
│           └── _Placeholder.vue        # ✅ 交易查询、交易详情、检测执行占位
│
└── sql/init/                           # ⏸ 空目录（D2 决策：种子改走 ORM，不用 initdb.d）
    └── 01_seed_rules.sql               # ⏸ 不会创建
```

---

## 8.1 规则初始化脚本用法

`backend/scripts/init_rules.py` 是**唯一**手动初始化规则表的入口（与 `main.py` lifespan 的自动 seed 等价，只是可手动触发/可重置）。

```bash
cd backend

python scripts/init_rules.py            # 幂等：只补插缺失规则，已改过的阈值/启停不动
python scripts/init_rules.py --force    # 清空 rule_def 后重灌 12 条
python scripts/init_rules.py --check    # 只打印当前规则表（表不存在时给友好提示，退出码 1）

# 容器内执行
docker compose exec backend python scripts/init_rules.py
```

输出示例（`--force` 后）：

```
🔥 --force：已清空并重灌 12 条规则

ID  规则编码                       维度       等级      启用    阈值
--------------------------------------------------------------------------------------------------------------
1   CONTRACT_NO_EXEC           单证勾稽     MEDIUM  是     {}
2   CONTRACT_AFTER_DECL        时序校验     HIGH    是     {}
3   DECL_NO_PAYMENT            单证勾稽     MEDIUM  是     {}
4   THIRD_PARTY_PAY            单证勾稽     HIGH    是     {'exclude_counterparty': []}
5   CURRENCY_MISMATCH          单证勾稽     MEDIUM  是     {}
6   RECEIVE_OVER_INVOICE       单证勾稽     MEDIUM  是     {'min_diff': 0.01}
7   SELF_LOOP                  路径闭环     HIGH    是     {'run_payment_loop': True}
8   LOW_GROSS_MARGIN           收益结构     MEDIUM  是     {'gross_margin_pct': 0.6}
9   PAY_GAP_ABNORMAL           时序校验     MEDIUM  是     {'min_gap_days': 7, 'max_gap_days': 180}
10  CUSTOMER_CONCENTRATION     对手方画像   MEDIUM  是     {'top_n': 5, 'threshold_pct': 60}
11  ENTREPOT_NO_MOVEMENT       路径闭环     HIGH    是     {'same_port': True}
12  TRACE_MISSING              留痕核验     MEDIUM  是     {}

共 12 条规则
```

---

## 9. 关键设计点与经验复盘

### 9.1 父表先持久化，子表后写（避免外键为空）

`DetectionService` 执行流程：
```python
# 1) 先写 batch，拿到 batch_id
batch = DBBatch(...)
db.add(batch); db.commit(); db.refresh(batch)

# 2) 遍历启用规则，每条返回 [{transaction_id, summary, detail_json, evidence}]
for handler in handlers:
    hits = handler.execute(db)   # → List[dict]
    for h in hits:
        # 3) 先写 anomaly 父表
        anomaly = DBAnomaly(batch_id=batch.id, ...)
        db.add(anomaly); db.flush()  # 拿 id
        # 4) 再写 anomaly_evidence 子表（依赖 anomaly.id）
        for ev in h['evidence']:
            db.add(DBEvidence(anomaly_id=anomaly.id, ...))
db.commit()
```
**来源**：ExperienceRecall 1900809（Java/Spring Boot + 子表依赖父表自增主键）。

### 9.2 规则 Handler 基类统一，扩展一条规则只需加两个文件

```python
# rules/base.py
class BaseRuleHandler(ABC):
    def __init__(self, db: Session, rule_def: RuleDef):
        self.db = db
        self.rule_id = rule_def.id
        self.risk_level = rule_def.risk_level
        self.threshold = rule_def.threshold_json

    @abstractmethod
    def execute(self) -> list[dict]:
        """返回 [{"transaction_id":..., "summary":..., "detail_json":..., "evidence":[...]}]"""
        ...
```
新增第 13 条规则 → 加一个 `rule_13_xxx.py` + `rule_def` 表加一行（`handler_class` 填好）即可。

### 9.3 前端统一 API 封装，页面禁止直接 import axios

```typescript
// api/request.ts（唯一 axios 实例）
export const request = axios.create({ baseURL: '/api/v1', timeout: 30000 })

// api/anomaly.ts（从 request 派生）
export const getExceptions = (params) => request.get('/exceptions', { params })
export const getException  = (id)      => request.get(`/exceptions/${id}`)
```
**来源**：ExperienceRecall 2002873 / 1900809（多项目中页面直接 `import axios` 导致 baseURL、拦截器、审计头丢失）。

### 9.4 阈值不硬编码

所有规则阈值从 `rule_def.threshold_json` 读取：
```python
# handler 内部
margin_threshold = self.threshold.get('gross_margin_pct', 0.6)  # 0.6 只是兜底默认值
```
前端规则配置页编辑阈值 → **PATCH** `/rules/{id}` 写回 → 下次检测生效（阶段 2 已把 `PUT` 改为 `PATCH`，见 §6.4）。

### 9.5 事务主表预聚合，规则引擎查 transaction_master

六张事实表导入完成后，`POST /transaction/aggregate` 跑一次聚合：
- 填 `has_contract` / `has_declaration` 等六流标记
- 计算 `gross_margin_pct`
- 归并 `start_date` / `end_date` / `total_amount`

规则引擎直接查 `transaction_master`，避免每次全表 JOIN 拖慢性能。

### 9.6 批次 → 异常 → 证据链 三级结构

```
detection_batch (1) ──→ anomaly (N) ──→ anomaly_evidence (M)
```
- 一次检测 = 一个 batch
- 每条 anomaly 属于一个 batch + 一个 rule
- 每条 anomaly 挂多条 evidence（来自不同源表）

前端点击异常详情时，后端按 anomaly.id 一次查出 anomaly 基本信息 + evidence 列表，`is_abnormal=true` 的字段红色高亮。

### 9.7 PPTX 阈值已落地，不再拍脑袋

| 规则 | PPTX 口径 | 落地位置 |
|---|---|---|
| 低毛利 | **< 0.6%** | `rule_08_low_gross_margin.py` threshold_json 默认 |
| 收付间隔 | **< 7 天 或 > 180 天** | `rule_09_pay_gap.py` threshold_json |
| 客户集中度 | **前五大 > 60%** | `rule_10_customer_concentration.py` threshold_json |
| 自循环 | 合同口径 + 资金口径并集 | `rule_07_self_loop.py` 两个查询都跑 |

---

## 10. 编码阶段立即生效的约束（来自 AdvisorTool 复核）

### 10.1 `transaction_id` 软外键分配策略（六表统一）

所有 12 条规则依赖 `transaction_id` 作为六流 JOIN 键，必须在导入时强制对齐，规则如下：

```
import_service.py 中对每个上传的 CSV：
  1) 若该行存在 transaction_id → 直接使用
  2) 若该行不存在 transaction_id，但存在 contract_no
     → 使用 contract_no 作为 transaction_id（加前缀 "TX-"）
  3) 若该行两者都不存在
     → 按 (source_table + 原始行号) 生成 transaction_id = f"TX-{table}-{row}"

aggregate_service.py 中聚合时：
  - transaction_master.transaction_id = 六表对齐后的值
  - 六表若有多条共享同一 transaction_id 的记录 → 视为同一交易的不同单据
```

**约束**：任何导入脚本不得跳过此步，否则规则会因为 JOIN 键不一致返回空结果。

### 10.2 FastAPI 必须第一天就加 CORS 中间件

开发期 Vite dev server 在 `localhost:5173`，FastAPI 在 `localhost:8000`，跨域导致前端所有 API 静默失败。在 `app/main.py` 最前面加：

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

生产环境 docker-compose 下前端走同一反向代理，可不额外加，但开发期必须有。

### 10.3 Demo CSV 必须为 12 条规则各自设计至少 1 个命中样本

| 规则 | 命中样本设计 |
|---|---|
| 1 | 1 条 approved 合同，无关联报关/付款/发票 |
| 2 | 合同签订日期 > 同合同报关放行日期 |
| 3 | 有出口报关单，无收款记录 |
| 4 | 合同 A 约定客户 X，实际付款人 Y |
| 5 | 报关币种 USD，付款币种 CNY |
| 6 | 收款合计 > 发票合计 + 0.01 |
| 7 | 口径 A：客户 = 供应商；口径 B：双向闭环付款 |
| 8 | 毛利率 = 0.3%（< 0.6%） |
| 9 | 一笔 gap_days = 3（<7）；另一笔 gap_days = 200（>180） |
| 10 | 5 个客户中前 5 占 65% 收入 |
| 11 | 转口交易 origin_port = dest_port = "HKG" |
| 12 | 合同 approved，但无 approval_record |

**验收标准**：`POST /demo/seed` + `POST /detection/run` 后，`/exceptions` 列表中 12 条规则 **全部至少命中 1 条**。

### 10.4 编码顺序（按依赖关系）

```
基础设施层 ──→ 模型层 ──→ 服务层 ──→ 规则引擎 ──→ API 层 ──→ 前端
───────────────────────────────────────────────────────────────────
[✅ done] docker-compose.yml + .env.example + README + .gitignore
[✅ done] backend/app/config.py + database.py + main.py (lifespan create_all + seed)
[✅ done] backend/app/seed_rules.py  ← rule_def 12 条 ORM bulk_insert
[✅ done] backend/app/models/*.py     ← 14 张表 ORM（Optional[] 兼容 Python 3.9+）
[✅ done] 空 __init__.py 全部加齐（routers / services / rules / schemas / demo）
[✅ done] 前端骨架（Vite + Element Plus + MainLayout + Dashboard /health + request.ts + vite 双代理）
[⏸ TODO] alembic init + 初始迁移
[✅ done] schemas/import_schema.py + services/import_service.py   ← 阶段 2 · Excel 导入
[✅ done] routers/import_router.py + main.py 注册 import_router      ← 阶段 2 · Excel 导入
[✅ done] schemas/rule_schema.py + services/rule_service.py         ← 阶段 2 · 规则配置
[✅ done] routers/rule_router.py + main.py 注册 rule_router          ← 阶段 2 · 规则配置
[✅ done] scripts/init_rules.py + seed_rules 改非破坏幂等            ← 阶段 2 · 规则初始化
[⏸ TODO] services/aggregate_service.py + POST /transaction/aggregate
[⏸ TODO] schemas/transaction_schema.py + routers/transaction_router.py
[✅ done] schemas/detect_schema.py + services/detection_service.py  ← 阶段 3 · 检测执行
[✅ done] rules/context.py + rules/evidence.py + rules/rule_01~12.py + rules/__init__.py  ← 阶段 3 · 规则 1~12
[✅ done] routers/detect_router.py + main.py 注册 detect_router       ← 阶段 3 · 检测执行
[✅ done] tests/test_detection.py（T1~T7 全绿，12 条规则）             ← 阶段 3 · 测试用例
[⏸ TODO] GET /detection/batches + /{batch_id}（批次查询，detection_service 已落库）
[✅ done] schemas/exception_schema.py + services/exception_service.py + routers/exception_router.py  ← 阶段 4 · 异常查询
[✅ done] tests/test_exception.py（E1~E5 全绿，列表/详情/状态）            ← 阶段 4 · 测试用例
[✅ done] services/report_service.py + routers/report_router.py + main.py 注册  ← 阶段 5 · 报告导出（GET /report/export）
[✅ done] tests/test_report.py（R1~R5 全绿，导出 + 审计 + 文件流）          ← 阶段 5 · 测试用例
[⏸ TODO] routers/stats_router.py（当前 Dashboard 由前端聚合现有接口，D27）
[⏸ TODO] demo/seed.py + demo CSV（12 条规则各命中 ≥ 1 条）
[✅ done] 前端数据导入页 /import（六 Tab + 模板 + 上传 + 失败行）         ← 阶段 6
[✅ done] 前端异常清单页 /exceptions（筛选/排序/分页/导出/快捷处置）     ← 阶段 6
[✅ done] 前端异常详情页 /exceptions/:id（摘要/证据/单据/处置/时间线）   ← 阶段 6
[✅ done] 前端首页 /dashboard（指标卡 + 饼图/柱图/折线 + 最近异常）      ← 阶段 6
[✅ done] 前端规则库 /rules（启停 + 阈值编辑 + 说明展开行）               ← 阶段 6
[✅ done] 前端统一 API 封装（request/import/exceptions/rules）+ 下载工具 ← 阶段 6
[⏸ TODO] 前端交易查询 /transactions、交易详情 /transactions/:id
[⏸ TODO] 前端检测执行 /detection
```

---

## 11. 阶段 1 实施日志（基础设施骨架 · 2026-10-22）

> 本文档 §1-§10 是**设计规范**（未改），本 §11 是**实施事实**（已落盘）。
> 若 §1-§10 与 §11 有出入，以 §11 为准，并应同时修正 §1-§10。

### 11.1 完成项清单

| 模块 | 产出 | 验证方式 | 状态 |
|---|---|---|---|
| docker-compose | 4 服务（postgres + backend + frontend + pgAdmin opt-in），healthcheck + 依赖顺序 + pg_isready | YAML 语法通过（本地无 Docker 未跑容器） | ✅ |
| .env.example | 12 个环境变量，**VITE_API_BASE_URL 改为相对路径 `/api/v1`** | grep 确认 | ✅ |
| FastAPI 入口 | lifespan `create_all` + seed，CORS，`/health`，`/` | Python compileall 通过 | ✅ |
| 14 张 ORM 表 | context 12 + user + audit_log，全部 `Optional[]` 类型 | SQLite 临时库 create_all 通过 | ✅ |
| rule_def 种子 | 12 条，ORM `bulk_insert_mappings` + DELETE 幂等 | SQLite 插入 + 二次 seed 仍为 12 条 | ✅ |
| 前端骨架 | Vite + Element Plus + MainLayout + Dashboard（实时 /health 联调）+ request.ts 唯一 axios | npm ls 通过（本地无 npm） | ✅ |
| 前端代理 | vite `server.proxy` 双路：`/api` + `/health`；Nginx `/api` 反代 + SPA 回退 | 配置文件就位 | ✅ |
| 空 __init__.py | routers / services / rules / schemas / demo 全部补齐 | `ls` 确认 | ✅ |
| README + .gitignore | `docker compose up --build` 启动说明 | 写好 | ✅ |

### 11.2 与原设计的关键差异（已同步回 §1-§10）

| # | 位置 | 原设计 | 实际实现 | 原因 |
|---|---|---|---|---|
| D1 | §4 / §4.3 | 11 张表 | **14 张**：transaction_master 升级为事实表 + 加 user + audit_log | 用户要求"先建起来"；context 本身写的是 11 但 list 里其实有 12，transaction_master 实际纳入后更清晰 |
| D2 | §10.4 步骤 3 | `sql/init/01_seed_rules.sql`（Postgres initdb.d） | **backend/app/seed_rules.py**（FastAPI lifespan ORM bulk_insert） | **PostgreSQL entrypoint-initdb.d 在首次建库时才跑**，且早于 FastAPI lifespan 的 create_all，rule_def 表尚不存在会报错；ORM 方式跨 SQLite 调试也能用 |
| D3 | §10.2 CORS | `.env.example` 未设 VITE_API_BASE_URL | **改为 `/api/v1` 相对路径** | 浏览器跑在宿主机不能解析 Docker 内部 hostname `backend`；Nginx proxy 只认相对路径 |
| D4 | §4 Python 类型 | `str \| None`（Python 3.10+） | **`Optional[str]` 全表替换** | 本地 Python 3.9 不支持联合类型，Docker 3.11 也 OK |
| D5 | §6 `/health` 调用 | Dashboard 用 `baseURL: '/'` 绕过 request.ts | **加 vite /health proxy**；Nginx 也加了 `/health` 透传 | request.ts baseURL 是 `/api/v1`，/health 不在里面；dev/prod 环境都要单独代理 |
| D6 | §1 alembic | 设计有 alembic init | **暂未创建**，按用户"先 create_all 不写迁移"执行 | 阶段 1 刻意排除；后续引入 alembic 再补 |
| D7 | §10.4 transaction_master | "导入后跑一次聚合" | **未实现** | 阶段 1 只建表，不写业务逻辑（§10.4 中 aggregate_service.py 仍是 TODO） |
| D8 | §4 ORM 主键 | `BIGSERIAL / BigInteger primary_key=True` | **改为 `mapped_column(Integer, primary_key=True, autoincrement=True)` 跨 DB 兼容** | SQLite 只认 `INTEGER PRIMARY KEY` 自动递增；PostgreSQL 用 INTEGER 也 OK，比 BIGSERIAL 小但 Demo 级别数量永远不会溢出 2^31-1 |
| D9 | import_task CHECK | `status IN ('pending','done','failed')` | **加 `done_with_errors`** | 语义：全部成功 vs 部分失败；更清晰 |
| D10 | import_service 取 id | `db.execute("SELECT LASTVAL()")` 裸 SQL | **ORM flush 后直接 `obj.id`** | LASTVAL 是 PG 专用，SQLite 不支持；ORM `.id` 跨 PG/SQLite/MySQL 都 OK |

### 11.3 磁盘现状（2026-10-22）

```
交易风控审计检测系统/                              ← 共 42 个文件
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
├── PROJECT_CONTEXT.md                            ← 本文件
│
├── backend/
│   ├── requirements.txt
│   ├── Dockerfile
│   └── app/
│       ├── __init__.py
│       ├── config.py                             ← pydantic-settings
│       ├── database.py                           ← engine + SessionLocal + Base + 模型 import 触发
│       ├── main.py                               ← lifespan create_all + seed + CORS + /health + /
│       ├── seed_rules.py                         ← ⭐ 12 条 rule_def ORM bulk_insert（新增）
│       ├── models/__init__.py + 14 个表文件       ← ⭐ 全 Optional[] 兼容
│       ├── routers/__init__.py                   ← 空包，待开发
│       ├── schemas/__init__.py                   ← 空包
│       ├── services/__init__.py                  ← 空包
│       ├── rules/__init__.py                     ← 空包
│       └── demo/__init__.py                      ← 空包
│
└── frontend/
    ├── package.json                              ← 含 @element-plus/icons-vue
    ├── tsconfig.json + tsconfig.node.json
    ├── vite.config.ts                            ← ⭐ server.proxy 双路 /api + /health
    ├── Dockerfile                                ← 多阶段 node + nginx
    ├── nginx.conf                                ← ⭐ /api 反代 backend + SPA 回退 + /health 透传
    ├── .gitignore
    └── src/
        ├── main.ts + App.vue
        ├── env.d.ts                              ← Vite 类型声明（新增）
        ├── router/index.ts                       ← 8 路由（Dashboard + 7 _Placeholder）
        ├── api/request.ts                        ← ⭐ 唯一 axios 实例，拦截器统一 code=0
        ├── layouts/MainLayout.vue                ← 侧边栏 + 顶栏
        └── views/
            ├── Dashboard.vue                     ← ⭐ 已实现（12 规则清单 + 六类逻辑卡 + /health 实时状态）
            └── _Placeholder.vue                  ← 统一占位组件（新增）
```

### 11.4 本地验证

| 验证项 | 命令 | 结果 |
|---|---|---|
| Python 语法 | `python3 -m compileall -q backend/app/` | ✅ 通过 |
| create_all（SQLite 临时库） | `Base.metadata.create_all(bind=engine)` | ✅ 14 张表 |
| rule_def seed | `bulk_insert_mappings` + 二次 seed 幂等 | ✅ 12 条 + 幂等 |
| model sed 补丁无损 | spot-check anomaly.py / logistics.py / transaction_master.py | ✅ 字段完整、Optional[] 替换正确 |
| docker-compose.yml 语法 | `docker compose config --quiet` | ⚠️ 本地无 Docker，无法验证 |

### 11.5 遗留问题（必须在后续阶段解决）

| # | 问题 | 影响 | 优先级 | 计划解决 |
|---|---|---|---|---|
| T1 | **Docker 端到端未跑** | 最大风险：postgres healthcheck / backend create_all / nginx proxy / vite 代理在真实容器网络里可能有问题 | 🔴 高 | 第一次有 Docker 的机器上跑 `docker compose up --build`，预期验证：backend /health 200、frontend :5173 加载、rule_def 12 条在 PostgreSQL 内 |
| T2 | **frontend/Dockerfile VITE_API_BASE_URL 默认值** | 写死 `http://localhost:8000/api/v1`（host 名），虽然生产跑 Nginx proxy 时不生效，但 build arg 传值错了就坑 | 🟡 中 | 改成 `${VITE_API_BASE_URL:-/api/v1}` 与 .env.example 对齐 |
| T3 | ~~routers / services / rules / schemas 全空包~~ | — | ✅ 已解决 | 阶段 2 已填充 import / rule 两套（schemas + services + routers），剩余见 §12.5 |
| T4 | **用户表 / 审计日志表只有骨架** | 只有 id + username + display_name / id + actor + action + target，完全空 | 🟢 低 | §1.2 明确排除，后续需要时再扩展 |
| T5 | **alembic 未创建** | 所有表靠 create_all，开发期 OK；若后续加迁移要补 | 🟢 低 | 阶段 2 或 3 引入 |
| T6 | **DOCKER 本地验证：postgres_data 卷已脏** | 阶段 2 起 `seed_rule_def` 改为**非破坏幂等**（只补插缺失 id），不再 DELETE；但主键已从 BIGSERIAL 改 INTEGER，若卷里是旧表结构需 `docker compose down -v` 重建 | 🟢 低 | README 已说明 `down -v`；表结构变更时一律重建 |

### 11.6 阶段 2 起手顺序（承接 §10.4）

> **状态说明（2026-10-22）**：本节是阶段 1 结束时留下的计划，其中"规则引擎"部分已顺延；阶段 2 实际执行的是 **Excel 导入 + 规则配置** 两个模块（见 §12）。下面这份 handler 实施顺序仍然有效，作为**阶段 3** 的起手清单。

```
阶段 2 · 规则引擎（§10.4 的顺序：schemas → services → rules）
────────────────────────────────────────────────────────────────
  ① 写 rules/base.py —— BaseRuleHandler(ABC).execute(db_session, rule_def) -> list[HitDict]
     HitDict 结构固定：
       { "transaction_id": str,
         "summary": str,
         "detail_json": dict,
         "risk_level": str,
         "evidence": [ { source_table, source_id, source_no,
                         field_name, field_value, is_abnormal, description } ] }

  ② 写 rules/rule_01~12.py —— 逐个，SQL 查询 + 命中 + 组装 evidence
     每个 handler 必须对应 PROJECT_CONTEXT.md §5 某一条规则

  ③ 单测：12 条 handler 各准备至少 1 条 demo 数据 + 跑一次确认返回 > 0 条命中

  ④ 后端验证：sqlite:///tmp/demo.db + 构造 demo 数据 + 跑 handler → 全部 12 条至少命中 1 条
```

---

## 12. 阶段 2 实施日志（数据导入 + 规则配置 · 2026-10-22）

> 阶段 2 实际交付**两个后端模块**：Excel 数据导入（§6.2）与规则配置 API（§6.4）。本 §12 是实施事实汇总，与 §1-§11 冲突时以本 §12 为准。

### 12.1 完成项清单

| 模块 | 文件 | 说明 | 状态 |
|---|---|---|---|
| 导入 · 契约 | `backend/app/schemas/import_schema.py` | `ImportErrorItem` / `ImportResultData` / `ImportResultResponse` / `ImportTaskListItem` | ✅ |
| 导入 · 业务 | `backend/app/services/import_service.py` | `DATA_TYPE_TO_MODEL` / `DATA_TYPE_TO_TABLE` / `HEADER_ALIASES` / `REQUIRED_FIELDS` / `ENUM_VALUES` / `DATE_FIELDS` / `AMOUNT_FIELDS` + `do_import()` / `generate_template()` | ✅ |
| 导入 · 路由 | `backend/app/routers/import_router.py` | POST `/import/{data_type}`、GET `/import/template/{data_type}` | ✅ |
| 规则 · 契约 | `backend/app/schemas/rule_schema.py` | `RuleItem` / `RuleListData` / `RuleListResponse` / `RuleDetailResponse` / `RulePatchRequest` | ✅ |
| 规则 · 业务 | `backend/app/services/rule_service.py` | `CATEGORY_LABELS` / `list_rules` / `update_rule` / `RuleNotFoundError` / `RuleValidationError` | ✅ |
| 规则 · 路由 | `backend/app/routers/rule_router.py` | GET `/rules`、PATCH `/rules/{rule_id}` | ✅ |
| 规则 · 初始化 | `backend/scripts/init_rules.py` | `--check` / 默认幂等补齐 / `--force` 重置 | ✅ |
| 规则 · 种子 | `backend/app/seed_rules.py` | `SEED_ROWS` 12 条 + `seed_rule_def(db, force_reset=False)` 非破坏幂等 | ✅ |
| 注册 | `backend/app/main.py` | `api_v1.include_router(import_router.router)` + `include_router(rule_router.router)` | ✅ |
| 模型 · 跨库兼容 | `backend/app/models/*.py`（14 个） | 主键 `BigInteger` → `Integer`；`import_task.status` CHECK 加 `done_with_errors` | ✅ |

### 12.2 与原设计的关键差异（已同步回 §4 / §6）

| # | 位置 | 原设计 | 实际实现 | 原因 |
|---|---|---|---|---|
| D8 | §4 ORM 主键 | `BIGSERIAL / BigInteger primary_key=True` | **`mapped_column(Integer, primary_key=True, autoincrement=True)`** | SQLite 只认 `INTEGER PRIMARY KEY` 自增，否则 `NOT NULL constraint failed: <table>.id`；PG 用 INTEGER 亦 OK |
| D9 | §4.3 `import_task` | `status IN ('pending','done','failed')` | **加 `done_with_errors`** | 区分"全部成功"与"部分行失败" |
| D10 | `import_service` 取 id | `db.execute("SELECT LASTVAL()")` 裸 SQL | **ORM `db.add(obj); db.flush(); obj.id`** | `LASTVAL()` 是 PG 专用；SQLAlchemy 2.0 也强制裸字符串套 `text()` |
| D11 | §6.4 | `PUT /rules/{rule_id}` | **`PATCH /rules/{rule_id}`** | 部分更新语义：只传要改的字段，未传字段保持原值 |
| D12 | §6.4 | 列表无筛选项 | **GET 支持 `?category=&enabled=&risk_level=`** | 前端规则页按维度筛选/分组 |
| D13 | §4.2 `category` | 只有六类底层代码 | **响应额外给 `category_label` 中文名** | 前端直接显示中文维度，不用维护映射表 |
| D14 | §5 种子 | `seed_rule_def` = `DELETE + bulk_insert`（每次启动重置） | **非破坏幂等：只补插缺失 id** | 原实现会让用户改的阈值/启停在重启后被静默重置，与"规则可配置"冲突 |
| D15 | §4.2 `detection_batch.status` | `CHECK IN ('running','done','failed')` | **`CHECK IN ('running','success','failed')`** | 与用户"完成后为 success/failed"口径对齐；阶段 3 前该表从未写入过数据，无需兼容 |
| D16 | §6.5 状态集 | 批次 `done` | **`success`** | 同上，路由与 service 统一用 `success` |
| D17 | §6.5 规则写法 | §10.4 计划用 `BaseRuleHandler(ABC)` + `handler_class` 字符串反射 | **每条规则一个文件 + 统一签名 `def check_xxx(context) -> list[dict]`，`rules/__init__.py` 显式注册** | 用户明确要求"独立函数统一签名"；显式注册比字符串反射更易调试，`rule_def.handler_class` 字段保留但**不再用于反射** |
| D18 | §5 规则 6 | `sum(receive) > sum(invoice) + 0.01`（无发票时 sum=0 也算命中） | **该交易完全没有发票记录时本规则不判定** | 避免与"有收款无发票"类问题重叠误报；Demo 数据里 `TX-R3` 就属于这种情况 |
| D19 | §6.5 `total_transactions` | 设计的 `transaction_master` 行数 | **按日期范围内六流 `transaction_id` 去重计数** | `transaction_master` 聚合尚未实现（R7），改用真实数据口径，语义等价 |

### 12.3 阈值合并语义（重要）

`PATCH` 的 `threshold_json` 为 **key 级合并**，不是整体替换：

```jsonc
// 规则 9 原阈值 {"min_gap_days": 7, "max_gap_days": 180}
PATCH /api/v1/rules/9  {"threshold_json": {"max_gap_days": 90}}
// 结果 {"min_gap_days": 7, "max_gap_days": 90}   ← min_gap_days 保留
```

### 12.4 本地验证（SQLite 临时库，两模块各一套）

**A. Excel 导入**（`sqlite:////tmp/tradeaudit_test.db`）

| 项 | 结果 |
|---|---|
| contract 表头映射（10 列中英文） | ✅ 5 行样本 → 3 成功 / 6 条错误 |
| 必填校验 | ✅ `contract_no 必填字段为空` 等 |
| 日期解析 | ✅ `2025-01-15` / `2025/02/20` 通过；`not-a-date` → `日期无法解析` |
| 金额解析 | ✅ 去千分位、字符串 `"9999.99"` 通过；`abc元` → `金额无法解析` |
| 枚举校验 | ✅ `approval_status=xxx` → `枚举值非法，允许值：['approved','pending','rejected']` |
| transaction_id 对齐 | ✅ `TX-HT2025001` / `TX-HT2025002` 自动生成；已有 `TX-ABC-99` 原样保留 |
| 入库 | ✅ `contract` 3 条 |
| import_task | ✅ `table=contract, success=3, error=6, status=done_with_errors` |
| audit_log | ✅ `actor=system, action=import, target=contract:test_contract.xlsx`，detail 含完整结果 JSON |
| customs → declaration | ✅ `db_table=declaration, success=1` |
| 模板下载 | ✅ `contract_import_template.xlsx`，表头 ≥6 列 + 1 行示例 |
| 非法 data_type | ✅ `ValueError` → HTTP 400 |

**B. 规则配置**（`sqlite:////tmp/rules_api.db`）

| 项 | 结果 |
|---|---|
| `python scripts/init_rules.py` | ✅ 12 条，六维分布 5/2/2/1/1/1 |
| GET 全量 | ✅ 12 条，`RuleItem` 11 个业务字段 + `category_label` 齐全 |
| 筛选 | ✅ `category=profit`→[8]；`risk_level=HIGH`→4 条；`category=xxx`→4003 |
| PATCH enabled | ✅ 规则 8 → `false` |
| PATCH 阈值合并 | ✅ 规则 8 `{gross_margin_pct: 0.5}`；规则 9 保留 `min_gap_days` |
| PATCH 多字段 | ✅ 规则 10 `risk_level` 归一为 HIGH、`suggestion` 更新 |
| PATCH 回滚安全 | ✅ 非法 `risk_level` 时整体回滚，`enabled` 未被部分写入 |
| 审计日志 | ✅ 4 条 `action=rule_update`，detail 含 `changed_fields / before / after` |
| 错误码 | ✅ 4001 不存在 / 4002 空 body / 4003 枚举非法 |
| 重启幂等 | ✅ 二次 seed 插入 0 条，用户改动不被重置 |
| 脚本三模式 | ✅ `--check`（空库友好提示）/ 幂等补齐 / `--force` 重置 |
| 路由 | ✅ `GET /api/v1/rules`、`PATCH /api/v1/rules/{rule_id}` |

> 本机未装 `python-multipart` / `uvicorn` / `httpx`，HTTP 层用「路由表断言 + service 直调」验证；容器内 `requirements.txt` 已含 `python-multipart`，端到端 curl 在容器内执行（命令见 §12.7）。

### 12.5 遗留问题（阶段 2 新增 + 阶段 1 状态更新）

| # | 问题 | 影响 | 优先级 | 计划解决 |
|---|---|---|---|---|
| R1 | `PUT /rules/{id}` 旧契约未保留兼容别名 | 前端尚未开发，无历史调用方 | 🟢 低 | 若前端已按 PUT 写死再补别名 |
| R2 | 阈值 JSON 未做「按规则 handler 的 schema」强校验（如只允许数字） | 可写入语义错误的阈值，规则执行时才暴露 | 🟡 中 | 规则引擎落地后在 handler 侧校验 |
| R3 | `audit_log.actor` 固定 `'system'` | 无法区分操作人 | 🟢 低 | §1.2 排除认证，接入登录后从 token 取 |
| R4 | `GET /import/tasks` 未实现 | 导入历史查不到（数据已写入 `import_task` 表） | 🟡 中 | 阶段 3 与交易查询一起做 |
| R5 | 导入 `bulk_insert_mappings` 整批失败即全批回滚 | 单行脏数据不影响其他行，但**约束冲突**（如 UNIQUE 撞车）会整批丢弃，错误只报 `__batch__` | 🟡 中 | 改为逐行 `session.add()` + 捕获单行异常，或预先查重 |
| R6 | 导入未去重：同一 Excel 重复上传会因 UNIQUE（`contract_no` 等）整批失败 | 幂等性差 | 🟡 中 | 加 `on_conflict` 语义或"跳过已存在"开关 |
| R7 | `transaction_master` 聚合未实现 | 规则 8 / 10 / 11 依赖该表，目前为空 | 🔴 高 | 阶段 3 写 `aggregate_service.py` |
| R8 | T1 Docker 端到端仍未跑 | 见 §11.5 T1 | 🔴 高 | 有 Docker 的机器上 `docker compose up --build` |
| R9 | alembic 仍未创建（T5） | 表结构靠 `create_all`；主键类型已改，若有旧库需 `down -v` 重建 | 🟢 低 | 阶段 3 引入 |

### 12.6 磁盘现状（阶段 2 增量，相对 §11.3）

```
backend/
├── scripts/                                  ← ⭐ 新增目录
│   └── init_rules.py                         ← ⭐ 规则初始化脚本（三种模式）
└── app/
    ├── main.py                               ← 改：include import_router + rule_router
    ├── seed_rules.py                         ← 改：seed_rule_def 非破坏幂等
    ├── models/                               ← 改：14 个文件主键 BigInteger → Integer
    │   └── import_task.py                    ← 改：CHECK 加 done_with_errors
    ├── schemas/
    │   ├── import_schema.py                  ← ⭐ 新增
    │   └── rule_schema.py                    ← ⭐ 新增
    ├── services/
    │   ├── import_service.py                 ← ⭐ 新增（~530 行）
    │   └── rule_service.py                   ← ⭐ 新增
    └── routers/
        ├── import_router.py                  ← ⭐ 新增（2 端点）
        └── rule_router.py                    ← ⭐ 新增（2 端点）
```

**文件计数**：阶段 1 为 42 个文件，阶段 2 新增 **7 个** Python 文件（2 schema + 2 service + 2 router + 1 script），修改 **16 个**（`main.py` + `seed_rules.py` + 14 个 models）。当前仓库实际文件数（排除 `node_modules` / `.git`）为 **57 个**，其中 backend Python 文件 **32 个**。

### 12.7 端到端 curl 速查（容器内 / 本地有 uvicorn 时）

```bash
# ---- 规则配置 ----
curl 'http://localhost:8000/api/v1/rules'
curl 'http://localhost:8000/api/v1/rules?category=PROFIT'
curl 'http://localhost:8000/api/v1/rules?risk_level=HIGH'
curl -X PATCH http://localhost:8000/api/v1/rules/8 \
     -H 'Content-Type: application/json' \
     -d '{"enabled": false}'
curl -X PATCH http://localhost:8000/api/v1/rules/8 \
     -H 'Content-Type: application/json' \
     -d '{"threshold_json": {"gross_margin_pct": 0.5}}'
curl -X PATCH http://localhost:8000/api/v1/rules/99 \
     -H 'Content-Type: application/json' -d '{"enabled": true}'   # 预期 404 / code 4001

# ---- 数据导入（FormData 不要手动指定 Content-Type）----
curl -o contract_template.xlsx http://localhost:8000/api/v1/import/template/contract
curl -X POST http://localhost:8000/api/v1/import/contract -F "file=@contract_template.xlsx"
curl -X POST http://localhost:8000/api/v1/import/customs  -F "file=@customs_template.xlsx"
curl http://localhost:8000/api/v1/import/template/xxx            # 预期 400

# ---- 检测执行 ----
curl -X POST http://localhost:8000/api/v1/detect \
     -H 'Content-Type: application/json' \
     -d '{"date_from": "2025-01-01", "date_to": "2025-12-31"}'

curl -X POST http://localhost:8000/api/v1/detect \
     -H 'Content-Type: application/json' \
     -d '{"date_from": "2025-01-01", "date_to": "2025-12-31", "rule_ids": [1,2,3,4,5,6]}'

curl -X POST http://localhost:8000/api/v1/detect \
     -H 'Content-Type: application/json' \
     -d '{"date_from": "2025-12-31", "date_to": "2025-01-01"}'   # 预期 400 / code 4003

curl -X POST http://localhost:8000/api/v1/detect \
     -H 'Content-Type: application/json' \
     -d '{"date_from": "2025-01-01", "date_to": "2025-12-31", "rule_ids": [99]}'  # 预期 404 / 4001
```

---

## 13. 阶段 3 实施日志（检测执行 · 2026-10-22）

### 13.1 完成项清单

| 模块 | 文件 | 说明 | 状态 |
|---|---|---|---|
| 契约 | `backend/app/schemas/detect_schema.py` | `DetectRequest` / `RuleHitStat` / `SkippedRule` / `DetectResultData` / `DetectResponse` | ✅ |
| 规则基础设施 | `backend/app/rules/context.py` | `DetectionContext`：六流**懒加载** + 日期区间过滤（NULL 保留）+ 通用索引 + 阈值读取 | ✅ |
| 规则基础设施 | `backend/app/rules/evidence.py` | `ev()` 证据项构造，保证 `anomaly_evidence` 字段口径统一 | ✅ |
| 规则 1~6 | `backend/app/rules/rule_0{1..6}_*.py` | 每条一个文件、一个 `check_<snake>(context)` 函数 | ✅ |
| 规则 7~12 | `backend/app/rules/rule_{07..12}_*.py` | 自循环 / 低毛利 / 收付间隔 / 客户集中度 / 转口无位移 / 留痕缺失 | ✅ |
| 注册表 | `backend/app/rules/__init__.py` | `RULE_FUNCTIONS`（id→函数）+ `IMPLEMENTED_RULE_IDS` | ✅ |
| 引擎 | `backend/app/services/detection_service.py` | `_resolve_rules` / `_persist_hits` / `run_detection` | ✅ |
| 路由 | `backend/app/routers/detect_router.py` | `POST /detect` | ✅ |
| 注册 | `backend/app/main.py` | `api_v1.include_router(detect_router.router)` | ✅ |
| 模型 | `backend/app/models/detection_batch.py` | `status` CHECK → `running/success/failed` | ✅ |
| 测试 | `backend/tests/test_detection.py` | T1~T7 共 7 组，`python tests/test_detection.py` 直接跑 | ✅ |

### 13.2 12 条规则的实现口径（与 §5 对照）

| 规则 | 文件 | 判断逻辑 | 关联键 | 命中识别 |
|---|---|---|---|---|
| 1 有合同无执行 | `rule_01_contract_no_exec.py` | `approval_status='approved'` 且报关/付款/发票三者全无 | `contract_no` + `transaction_id` 双主键集合求交 | `TX-{contract_no}` |
| 2 合同晚于报关 | `rule_02_contract_after_decl.py` | `contract_date > customs_date` | `declaration.contract_no` 优先，回退 `transaction_id` | 报关单所属交易 |
| 3 有报关无付款 | `rule_03_decl_no_payment.py` | `export→需 receive`、`import→需 pay`，无匹配则命中 | `transaction_id` 优先，回退 `contract_no` | 报关单所属交易 |
| 4 第三方代付 | `rule_04_third_party_pay.py` | `receive` 比 `payer_name` vs `customer_name`；`pay` 比 `payee_name` vs `supplier_name` | `payment.contract_no` 优先，回退 `transaction_id` | 付款单所属交易 |
| 5 币种不一致 | `rule_05_currency_mismatch.py` | `payment.currency != declaration.customs_currency`（`strip().upper()` 归一） | `transaction_id` 优先，回退 `contract_no` | 付款单所属交易 |
| 6 实收超发票 | `rule_06_receive_over_invoice.py` | 按 `transaction_id` 聚合 `sum(receive)` vs `sum(invoice.total_amount)`，差额 > `min_diff` | `transaction_id` | 该交易 |
| 7 自循环交易 | `rule_07_self_loop.py` | **口径 A**：`customer_name == supplier_name`；**口径 B**：同 `transaction_id` 存在 `payer==payee` 的反向资金对（**两口径取并集**） | 合同主键 / `transaction_id` | 合同所属交易 / 付款对所属交易 |
| 8 低毛利/负毛利 | `rule_08_low_gross_margin.py` | 按 `transaction_id` 聚合：`(sum_receive - sum_pay) / sum_receive * 100 < gross_margin_pct` | `transaction_id` | 该交易 |
| 9 收付间隔异常 | `rule_09_pay_gap.py` | `(max(payment_date) - min(payment_date)).days` 小于 `min_gap_days`（快进快出）或大于 `max_gap_days`（长期占用）；**至少 2 笔有效收付才判定** | `transaction_id` | 该交易 |
| 10 客户集中度 | `rule_10_customer_concentration.py` | 按 `customer_name` 聚合 `contract.amount`，前 `top_n` 名占比 > `threshold_pct` → **每个前 N 名客户各 1 条** | `customer_name`（命中挂该客户金额最大合同的 `transaction_id`） | 该客户最大合同所属交易 |
| 11 转口无位移 | `rule_11_entrepot_no_movement.py` | `logistics.origin_port == logistics.dest_port`（`strip` 后精确匹配） | `transaction_id` | 物流单所属交易 |
| 12 留痕缺失 | `rule_12_trace_missing.py` | `approval_status='approved'` 的合同：无 `approval_type='合同审批'` 记录，或有记录但 `approve_date` 全为 NULL | `contract_no` 优先，回退 `transaction_id` | 合同所属交易 |

**阈值来源**：规则 4 读 `exclude_counterparty`（白名单），规则 6 读 `min_diff`（默认 0.01），规则 7 读 `run_payment_loop`，规则 8 读 `gross_margin_pct`（0.6），规则 9 读 `min_gap_days`/`max_gap_days`（7/180），规则 10 读 `top_n`/`threshold_pct`（5/60），规则 11 读 `same_port`，全部通过 `context.rule_threshold(rule_id)` 从 `rule_def` 实时读取 —— 用户在 §6.4 PATCH 后立即影响下一次检测。

**风险等级 / 建议动作**：规则函数给默认值，**引擎用 `rule_def` 覆盖**（D17 结论），保证"规则配置"真的能改变检测结论。

#### 实现差异（阶段 3 补规则 7~12 时新增）

| 编号 | 差异 | 原因 / 兜底口径 |
|---|---|---|
| D20 | 规则 8 不读 `transaction_master.gross_margin_pct`，改为按 `payment` 现算 | 聚合表未实现（S3）；公式与 §5 一致，后续只需换数据源 |
| D21 | 规则 10 不读 `transaction_master.customer/total_amount`，改为按 `contract.amount` 聚合；命中粒度为前 N 名客户各 1 条 | 同上；按客户产出便于逐客户核实，`transaction_id` 取该客户最大合同，保证可追溯到具体交易 |
| D22 | 规则 11 不按 `transaction_type='entrepot'` 预筛，对全量物流单做同港判定 | `transaction_master` 无数据；命中后由核查人确认是否转口业务，后续接入聚合表时在函数前加类型过滤即可 |
| D23 | 规则 9 要求同一 `transaction_id` 至少 2 笔有效收付，单笔不判定 | 单笔无法计算间隔，避免"有付款无收款"被误报（那属于规则 3 的口径） |
| D24 | 规则 12 只实现"合同审批"分支，付款审批分支暂不做 | `approval_record` 尚无可靠的 `payment_no` / 付款审批类型约定；待数据规范落地后在 `check_trace_missing` 内补第二条分支 |
| D25 | 处置记录不新增独立表，复用 `audit_log`（`action='exception_status'`） | 与 §4.2 `anomaly` 内联处置字段的设计一致，避免破坏既有表结构；详情按 `log_id` 升序还原处置轨迹 |
| D26 | Excel 导出复用 `build_anomaly_query`，证据无落库行时回退 `detail_json.evidence` | 保证导出与列表筛选口径零漂移；兼容早期数据 / 规则直调产生的无证据行记录 |
| D27 | 首页统计不新增后端接口，前端基于 `GET /exceptions` 聚合 | 指标卡与风险分布用 `total` 精确计数（5 次轻量查询）；六维分布与 7 天趋势基于最近 100 条聚合，满足 Demo 展示，真实数据量下需专用统计接口 |
| D28 | 规则阈值编辑采用「现有键可改、新键可加、不可删」 | 后端 PATCH `threshold_json` 为合并语义，删除 key 无法传播；页面明确提示仅覆盖提交参数，避免误导 |

### 13.3 本地验证（SQLite `detect_test.db`，`backend/tests/test_detection.py`）

| 编号 | 用例 | 结果 |
|---|---|---|
| T1 | 12 条规则直调：每条命中且命中项含 5 字段 + 证据合法 | ✅ 合计 20 条（1/2/4/5/6 各 1，3=2，7=2，8=1，9=2，10=5，11=1，12=2） |
| T2 | 全量执行：`status=success`、20 条 anomaly、78 条 evidence、audit_log 留痕 | ✅ |
| T3 | `rule_ids=[2]` → 只跑 1 条规则，命中 1 条 | ✅ |
| T4 | `rule_def.risk_level` 改 HIGH → 命中结果变 HIGH（配置生效） | ✅ |
| T5 | 日期倒挂 / 规则不存在 / 空 `rule_ids` / 规则已禁用 | ✅ 4003 / 4001 / 4003 / 4003 |
| T6 | 批次状态 `success`、`hit_count`、`total_transactions`、`finished_at` | ✅（并入 T2 断言） |
| T7 | `rule_ids=[1,7,12]` → 3 条全部执行（1/2/2），`skipped_rules=[]` | ✅ |
| T2b | 修正数据后 `total_hits` 20→15，规则 1/2/6/12 归零（无误杀） | ✅ |

> 测试数据集覆盖 14 个合同交易（`TX-OLD` 因日期在范围外被过滤）+ `TX-R7B`（仅资金、无合同）+ `TX-R11`（仅物流），`total_transactions=16`。

> **调试中修掉的 2 个实现缺陷**：
> 1. `DetectionContext` 日期过滤最初写成 `col IS NULL OR col >= from OR col <= to`（**区间恒真**），导致范围外数据漏进来 → 改为 `col IS NULL OR col BETWEEN from AND to`。
> 2. 规则 6 在"交易完全没有发票"时把 `sum(invoice)=0` 当作分母，产生误报 → 改为跳过无发票交易（D18）。

### 13.4 阶段 3 遗留

| # | 问题 | 影响 | 优先级 |
|---|---|---|---|
| S1 | ~~规则 7~12 未实现~~ | **已关闭**：12 条规则全部实现并在 `RULE_FUNCTIONS` 注册（见 13.2） | ✅ 已完成 |
| S1b | 规则 12 付款审批分支未实现（D24） | 付款无审批的留痕缺失目前检测不出来；合同分支已可用 | 🟡 中 |
| S2 | `GET /detection/batches` 未实现 | 前端只能拿到本次返回的 `batch_id`，无法回看历史批次 | 🟡 中 |
| S3 | `transaction_master` 聚合仍未实现（承 R7） | 规则 8/10/11 已按 D20~D22 降级为按时点表现算；聚合表落地后可切回统一口径 | 🟡 中 |
| S4 | 同步执行，无任务队列 | 数据量大时请求会阻塞；Demo 数据量可接受 | 🟢 低 |
| S5 | 未做「同批次重复命中」去重 | 同一交易多规则命中会产生多条 anomaly（这本身是期望行为，但跨批次重复检测会产生重复记录） | 🟡 中（后续加 `batch` 唯一约束或按需清理） |
| S6 | 规则函数无单元测试覆盖异常分支（如 `direction` 为 NULL） | 数据脏时行为未验证 | 🟢 低 |
| S7 | 规则 10 命中粒度 = 前 N 名客户各 1 条 | 一次集中度超阈值会产生 N 条 anomaly（当前 N=5），需前端按批次聚合展示 | 🟢 低 |

---

## 14. 阶段 4~5 实施日志（异常查询 + 报告导出 · 2026-10-22）

> 按用户口径落地：异常查询挂 `/exceptions`（3 端点），报告导出挂 `/report/export`（GET 文件流）。
> 原设计中的 `POST /exceptions/export`（body 传 `rule_ids`）**不再实现**，统一改为 GET + 查询参数，与列表筛选同口径。

### 14.1 完成项清单

| 阶段 | 模块 | 文件 | 说明 | 状态 |
|---|---|---|---|---|
| 4 | 契约 | `backend/app/schemas/exception_schema.py` | `STATUS_LABELS` / 规则快照 / 证据项 / 关联单据 / 处置记录 / 列表·详情·状态更新模型 | ✅ |
| 4 | 服务 | `backend/app/services/exception_service.py` | `build_anomaly_query` / `list_exceptions` / `get_exception` / `update_exception_status` / `normalize_status` | ✅ |
| 4 | 路由 | `backend/app/routers/exception_router.py` | `GET /exceptions`、`GET /exceptions/{id}`、`PATCH /exceptions/{id}/status` | ✅ |
| 4 | 测试 | `backend/tests/test_exception.py` | E1~E5，`python tests/test_exception.py` 直接跑 | ✅ |
| 5 | 服务 | `backend/app/services/report_service.py` | `build_exception_report`：查询 → 汇总/明细工作簿 → 审计留痕 | ✅ |
| 5 | 路由 | `backend/app/routers/report_router.py` | `GET /report/export`，`StreamingResponse` 文件流 + 中文文件名 | ✅ |
| 5 | 注册 | `backend/app/main.py` | `include_router(exception_router)` / `include_router(report_router)` | ✅ |
| 5 | 测试 | `backend/tests/test_report.py` | R1~R5，`python tests/test_report.py` 直接跑 | ✅ |
| 5 | 文档 | `PROJECT_CONTEXT.md` | §6.6 / §8 目录 / §10.4 顺序 / §13.2 D25~D26 / 本 §14 | ✅ |

### 14.2 接口清单（统一前缀 `/api/v1`）

| 方法 | 路径 | 入参 | 出参 | 错误码 |
|---|---|---|---|---|
| GET | `/exceptions` | `page`（默认 1）、`page_size`（默认 20，上限 100）、`batch_id`、`rule_id`、`risk_level`、`status`、`date_from`、`date_to` | `ExceptionListData`：`items[] / total / page / page_size` | 4003 参数/枚举非法 |
| GET | `/exceptions/{id}` | path `id` | `ExceptionDetailData`：规则快照 / 描述 / 证据 / 六流单据 / 建议 / 状态 / 处置记录 | 4001 记录不存在（HTTP 404） |
| PATCH | `/exceptions/{id}/status` | body：`status`（必填，中文或英文码）、`assignee`、`remark` | `ExceptionStatusData`：`previous_status / status / status_label / assignee / remark / resolved_at / changed` | 4001 / 4002 空体 / 4003 枚举非法 |
| GET | `/report/export` | 与 `GET /exceptions` 相同的 6 个筛选参数（无分页） | Excel 文件流（`汇总` + `异常明细`） | 4003 参数/枚举非法 |

**统一响应**（JSON 接口）：`{"code": 0, "message": "ok", "msg": "ok", "data": {...}}`
- `message` 为阶段 4 新增，`msg` 保留兼容既有调用方；失败时 `data=null`，HTTP 与 code 对齐：4003→400、4001→404。
- 导出成功时**不返回 JSON 信封**，直接返回二进制流；失败时仍返回上述 JSON 信封（code 4003）。

**导出响应头**：

| Header | 值 |
|---|---|
| `Content-Type` | `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` |
| `Content-Disposition` | `attachment; filename="exception_report_YYYYMMDD_HHMMSS.xlsx"; filename*=UTF-8''异常清单_YYYYMMDD_HHMMSS.xlsx` |
| `Content-Length` | 字节数 |
| `X-Export-Total` | 本次导出异常条数 |

### 14.3 字段与结构变更

**数据库：本阶段无新表、无字段变更。**

| 表 | 变更 |
|---|---|
| `anomaly` | 处置字段沿用 `status / assignee / resolved_at / remark`，未新增列 |
| `anomaly_evidence` | 未变更；详情/导出读取时按 `anomaly_id` 批量查 |
| `audit_log` | 未变更；新增两种 action 约定（见下表） |
| `detection_batch` | 未变更；导出「任务信息」直接读 `id / triggered_by / started_at / finished_at / status / total_transactions / hit_count` |

**`audit_log` action 约定**：

| action | target | detail JSON 字段 |
|---|---|---|
| `exception_status` | `anomaly:{id}` | `anomaly_id`, `transaction_id`, `from_status`, `to_status`, `status_label`, `assignee`, `remark`, `changed_fields` |
| `report_export` | `report:exceptions` | `filename`, `total`, `batch_ids`, `filters`, `risk_distribution`, `file_size` |

**接口字段**：

- 列表项：`id, batch_id, transaction_id, rule_id, rule_code, rule_name, category, category_label, risk_level, status, status_label, summary, assignee, resolved_at, remark, created_at, evidence_count`
- 详情：`rule`（`rule_id/rule_code/rule_name/category/category_label/risk_level/threshold_json/enabled/suggestion`）+ `summary / suggestion / status / status_label / assignee / resolved_at / remark / created_at` + `evidence[]`（`source_table, source_id, source_no, field_name, field_value, is_abnormal, description`）+ `related_documents`（`contracts / declarations / logistics / payments / invoices / approvals`）+ `disposition_records[]`（`log_id, actor, from_status(_label), to_status(_label), assignee, remark, created_at`）
- 状态更新请求：`{"status": "确认异常", "assignee": "张三", "remark": "已核实"}`
- 导出 Excel 明细列（9 列）：序号、业务对象（交易号）、规则编号、规则名称、命中描述、证据、风险等级、处置状态、建议动作

**共用函数（阶段 5 抽取）**：

```python
build_anomaly_query(db, batch_id=None, rule_id=None, risk_level=None,
                    status=None, date_from=None, date_to=None)
```

作为列表与导出唯一的筛选入口（含 4003 校验），保证两者口径零漂移；`list_exceptions` 行为与阶段 4 完全一致（E1~E5 回归通过）。

**状态枚举映射**：`pending` / `verified` / `false_positive` / `closed` ↔ 待核查 / 确认异常 / 误报 / 已整改；接口同时接受中文与英文码，统一小写入库。

### 14.4 关键实现口径

1. **处置记录不建表**：读取 `audit_log(action='exception_status', target='anomaly:{id}')`，按 `log_id` 升序还原（D25）。
2. **状态副作用**：改为 `pending` 时清空 `resolved_at`；改为非 `pending` 且 `resolved_at` 为空时补当前时间；无实质变化返回 `changed=false` 且不写日志。
3. **证据兜底**：详情优先 `anomaly_evidence`；无落库行时回退 `detail_json.evidence`（`id=0`）。导出拼接证据文本时遵循同一兜底（D26）。
4. **导出范围**：不传 `page`，按筛选条件全量导出，排序 `created_at desc, id desc`；空结果仍生成仅含表头的文件。
5. **汇总口径**：异常总数 = 命中行数；风险分布固定输出 HIGH/MEDIUM/LOW 三项（含 0 值）及占比；任务信息取结果涉及批次的去重集合，按批次 ID 升序。
6. **事务**：导出成功后与 `audit_log` 同事务 `commit`；筛选参数非法时在生成前抛错，不产生导出日志。
7. **文件名**：本地时间 `YYYYMMDD_HHMMSS`，中文名按 RFC 5987 编码，并提供 ASCII 兜底名。

### 14.5 本地验证

**异常查询（`exception_test.db`，`backend/tests/test_exception.py`）**

| 编号 | 用例 | 结果 |
|---|---|---|
| E1 | 列表：4 条 / created_at 倒序 / 状态中文映射 / evidence_count | ✅ |
| E2 | 筛选：任务 / 规则 / 风险（大小写）/ 中文与英文状态 / 时间范围 / 分页 / 组合 | ✅ 非法值 4003 |
| E3 | 详情：规则快照 / 证据对比 / 六流关联单据 / 建议动作 / 处置记录为空 | ✅ 含证据兜底 `id=0` |
| E4 | 状态更新：中文枚举入库 / 处置人备注 / resolved_at / 处置记录 / 幂等 / 非法拦截 | ✅ |
| E5 | 路由：3 端点注册 / 统一响应 code·message·msg·data / 4001·4003 | ✅ |

**报告导出（`report_test.db`，`backend/tests/test_report.py`）**

| 编号 | 用例 | 结果 |
|---|---|---|
| R1 | 两个 Sheet / 异常总数 4 / 风险分布 2·1·1（50%·25%·25%）/ 任务信息 2 行 / 明细 9 列 | ✅ |
| R2 | 任务 / 规则 / 风险 / 状态 / 时间范围 / 空结果 / 非法参数 | ✅ 空结果出表头，非法值 4003 |
| R3 | 审计日志：每次成功导出留痕，筛选快照 / 总数 / 批次 / 文件名 / 大小 | ✅ 8 次导出 8 条日志 |
| R4 | 路由：文件流 / 中文文件名+时间戳 / X-Export-Total / 4003 统一响应 | ✅ |
| R5 | 文件名 `异常清单_YYYYMMDD_HHMMSS.xlsx` | ✅ |

**回归**：`tests/test_detection.py` T1~T7 全部通过（20 命中 / 78 证据 / 16 transactions，无误杀）；`tests/test_exception.py` 在抽取 `build_anomaly_query` 后 E1~E5 全绿。

> 说明：本机缺少 `uvicorn` / `httpx` / `python-multipart`，验证方式为「服务层直调 + 路由函数直调 + 路由表断言 + openpyxl 回读文件流」，未跑真实 HTTP 端口。

### 14.6 目录变化（相对 §13）

**新增**：

```
backend/app/schemas/exception_schema.py
backend/app/services/exception_service.py
backend/app/services/report_service.py
backend/app/routers/exception_router.py
backend/app/routers/report_router.py
backend/tests/test_exception.py
backend/tests/test_report.py
```

**修改**：

| 文件 | 变更 |
|---|---|
| `backend/app/main.py` | 新增 `exception_router` / `report_router` 的 import 与 `api_v1.include_router(...)` |
| `backend/app/services/exception_service.py` | 抽取 `build_anomaly_query`（列表与导出共用），列表逻辑与行为不变 |
| `PROJECT_CONTEXT.md` | §6.6 接口表与实施状态、§6.7/§6.8 阶段号、§8 目录树、§10.4 顺序清单、§13.2 D25~D26、本 §14 |

**未落地**：原规划的 `backend/app/services/export_service.py` 未创建，导出能力统一落在 `report_service.py`（§8 目录树已标注）。

### 14.7 遗留问题（阶段 4~5 新增）

| # | 问题 | 影响 | 优先级 |
|---|---|---|---|
| S8 | 导出为全量一次性生成，`Workbook` + `BytesIO` 全在内存 | 数据量大时内存占用高；Demo 量级可接受，后续可分批写临时文件或设行数上限 | 🟡 中 |
| S9 | 导出同步执行，无异步任务 / 下载 URL | 大导出会阻塞请求；与 S4 同源，后续需要任务队列时一并解决 | 🟢 低 |
| S10 | CORS 未配置 `expose_headers` | 跨域前端读不到 `Content-Disposition` / `X-Export-Total`（同源或 Nginx 反代不受影响） | 🟢 低 |
| S11 | 导出仅包含异常清单，未附六流单据明细 Sheet | 核查底稿需回详情页查看；按需可扩展第三张 Sheet | 🟢 低 |
| S12 | JSON 接口同时返回 `message` 与 `msg` | 字段冗余；前端统一读 `message` 后可删除 `msg` | 🟢 低 |
| S13 | 异常/导出接口无鉴权，`audit_log.actor` 固定 `system` | Demo 阶段符合范围；接入用户体系后应改传操作人 | 🟡 中 |
| S14 | `GET /detection/batches` 仍未实现（承 S2） | 导出「任务信息」只能展示结果涉及的批次，无法主动按历史批次筛选 | 🟡 中 |

### 14.8 curl 速查

```bash
# 异常列表 / 详情 / 处置
curl "http://127.0.0.1:8000/api/v1/exceptions?page=1&page_size=10&batch_id=1&risk_level=HIGH&status=待核查"
curl "http://127.0.0.1:8000/api/v1/exceptions/1"
curl -X PATCH "http://127.0.0.1:8000/api/v1/exceptions/1/status" \
  -H "Content-Type: application/json" \
  -d '{"status":"确认异常","assignee":"张审核","remark":"已核实"}'

# 报告导出（-OJ 按 Content-Disposition 保存为中文时间戳文件名）
curl -OJ "http://127.0.0.1:8000/api/v1/report/export?batch_id=1&risk_level=HIGH"
curl -L -o report.xlsx \
  "http://127.0.0.1:8000/api/v1/report/export?date_from=2026-10-01&date_to=2026-10-31"
```

---

## 15. 阶段 6 实施日志（前端页面 · 2026-10-22）

> 本阶段**未新增或修改后端接口**，全部基于既有 API 实现页面；接口前缀仍为 `/api/v1`。
> 完成 5 个页面：首页 `/dashboard`、规则库 `/rules`、数据导入 `/import`、异常清单 `/exceptions`、异常详情 `/exceptions/:id`。
> 剩余 3 个路由仍为占位：`/transactions`、`/transactions/:id`、`/detection`。

### 15.1 完成项清单

| 页面 / 模块 | 文件 | 能力 | 状态 |
|---|---|---|---|
| 首页 `/dashboard` | `frontend/src/views/Dashboard.vue` | 4 指标卡 + 风险饼图 + 六维柱图 + 7 天折线 + 最近 5 条异常 | ✅ |
| 规则库 `/rules` | `frontend/src/views/RuleLibrary.vue` | 12 条规则表格、启停、阈值编辑、说明展开行 | ✅ |
| 数据导入 `/import` | `frontend/src/views/ImportView.vue` | 六 Tab、模板下载、Excel 上传、导入统计、失败行分页 | ✅ |
| 异常清单 `/exceptions` | `frontend/src/views/ExceptionList.vue` | 五类筛选、排序、分页、导出、快捷处置、行点击进详情 | ✅ |
| 异常详情 `/exceptions/:id` | `frontend/src/views/ExceptionDetail.vue` | 风险摘要、命中说明、证据高亮、六流单据、建议动作、处置表单、处置时间线 | ✅ |
| 图表组件 | `frontend/src/components/BaseChart.vue` | ECharts 初始化、option 更新、ResizeObserver 自适应、卸载销毁 | ✅ |
| 展示常量 | `frontend/src/constants/enums.ts` | 风险等级 / 处置状态 / 六维 / 阈值中文映射与标签类型 | ✅ |
| API 封装 | `frontend/src/api/{request,import,exceptions,rules}.ts` | 统一 axios、导入、异常、规则、文件流下载 | ✅ |
| 下载工具 | `frontend/src/utils/download.ts` | `Content-Disposition` 解析（含 RFC 5987）、Blob 保存、时间戳文件名 | ✅ |
| 路由 | `frontend/src/router/index.ts` | `/import`、`/rules`、`/exceptions`、`/exceptions/:id` 指向真实页面 | ✅ |
| 布局 | `frontend/src/layouts/MainLayout.vue` | 菜单索引改绝对路径；详情页仍高亮「异常清单」 | ✅ |

### 15.2 前端 → 后端接口调用矩阵

| 页面 | 调用接口 | 用途 | 说明 |
|---|---|---|---|
| `/dashboard` | `GET /exceptions` | 待核查、确认异常、HIGH、MEDIUM、LOW 各查 1 次（`page_size=1` 只取 `total`） | 5 次轻量计数 |
| `/dashboard` | `GET /exceptions` | 最近 100 条命中 | 最近异常 Top5 + 六维分布聚合 |
| `/dashboard` | `GET /exceptions` | 近 7 天（`date_from`/`date_to`）最多 100 条 | 按 `created_at` 日期聚合趋势 |
| `/rules` | `GET /rules` | 加载 12 条规则 | 按 `id` 升序 |
| `/rules` | `PATCH /rules/{id}` | 启停（`enabled`）、阈值（`threshold_json`） | 阈值按 key 合并，写 `audit_log` |
| `/import` | `GET /import/template/{data_type}` | 下载六类模板 | 文件流，解析 `Content-Disposition` |
| `/import` | `POST /import/{data_type}` | 上传 Excel（multipart） | 不手写 `Content-Type`；返回统计与失败行 |
| `/exceptions` | `GET /exceptions` | 分页 + 任务/规则/风险/状态/时间筛选 | 与导出同口径 |
| `/exceptions` | `PATCH /exceptions/{id}/status` | 快捷处置 | 仅传 `status`，沿用当前处置人 |
| `/exceptions` | `GET /report/export` | 按当前筛选导出 Excel | 文件流，读取 `X-Export-Total` 可扩展 |
| `/exceptions` | `GET /rules` | 规则下拉选项 | 失败不阻塞列表 |
| `/exceptions/:id` | `GET /exceptions/{id}` | 详情全量数据 | 规则快照 / 证据 / 六流 / 处置记录 |
| `/exceptions/:id` | `PATCH /exceptions/{id}/status` | 提交处置（状态 + 处置人 + 备注） | 成功后重新拉详情 |

**统一响应**：JSON 接口仍为 `{code, message, msg, data}`；`request.ts` 优先取 `message`，兼容 `msg`、FastAPI `detail`。文件流接口返回 `AxiosResponse`，由 API 层拆出 `{blob, filename}`。

### 15.3 字段与类型变更

**后端：无表结构变更、无接口字段变更。** 本阶段只消费既有字段：

| 数据 | 使用字段 |
|---|---|
| 异常列表 | `id, batch_id, transaction_id, rule_id, rule_code, rule_name, category, category_label, risk_level, status, status_label, summary, assignee, resolved_at, remark, created_at, evidence_count` |
| 异常详情 | 上述字段 + `rule{rule_code, rule_name, category_label, risk_level, threshold_json, enabled, suggestion}` + `evidence[]` + `related_documents{contracts,declarations,logistics,payments,invoices,approvals}` + `disposition_records[]` |
| 规则 | `id, rule_code, rule_name, category, category_label, risk_level, threshold_json, enabled, description, suggestion, handler_class` |
| 状态更新 | 请求 `status / assignee / remark`；响应 `previous_status / status / status_label / assignee / remark / resolved_at / changed` |
| 导入结果 | `data_type, db_table, file_name, row_count, success_count, error_count, errors[], skipped, import_task_id, audit_log_id` |

**前端类型新增 / 调整**：

| 文件 | 变更 |
|---|---|
| `api/exceptions.ts` | 新增 `DocumentRecord`、`RelatedDocuments`、`DispositionRecord`；`ExceptionDetailData.related_documents` 由宽泛 `Record` 收紧为六流显式结构；`DownloadFile` |
| `api/import.ts` | `DataType`、`ImportErrorItem`、`ImportResultData`、`DownloadFile` |
| `api/rules.ts` | 新增 `RulePatchPayload`、`updateRule()` |
| `api/request.ts` | Blob 响应返回完整 `AxiosResponse`；错误提示支持 `detail`；Blob 错误体先 `text()` 再解析 JSON |
| `constants/enums.ts` | 集中 `STATUS_OPTIONS / RISK_LABELS / RISK_TAGS / CATEGORY_META / THRESHOLD_LABELS` 及 `riskLabelOf / riskTagOf / statusTagOf` |

**路由 / 布局变更**：

| 位置 | 变更 |
|---|---|
| `router/index.ts` | `/import` → `ImportView.vue`；`/rules` → `RuleLibrary.vue`（标题「规则库」）；`/exceptions` → `ExceptionList.vue`；`/exceptions/:id` → `ExceptionDetail.vue` |
| `MainLayout.vue` | `el-menu` 的 `index` 由相对 `item.path` 改为 `/${item.path}`；`activeMenu` 取首段路径，保证 `/exceptions/:id` 高亮 `/exceptions` |

> 口径决策：D27（首页前端聚合统计）、D28（阈值现有键可改、新键可加、不可删）已记录于 §13.2。

### 15.4 关键页面口径

1. **首页统计（D27）**：指标卡与风险分布来自 5 次 `total` 查询，**全量精确**；六维分布与近 7 天趋势基于最近 100 条命中聚合，页面已注明数据口径。
2. **趋势日期**：前端按本地时区生成连续 7 天（含今天）的 `YYYY-MM-DD`，请求后端 `date_from/date_to`，再按返回 `created_at` 的日期部分归组；无数据日期补 0。
3. **导入页**：六个 Tab 共用一个上传面板，切换 Tab 自动清空文件与结果；前端限制 `.xlsx/.xls`、≤20MB；上传后展示统计、任务ID、审计日志ID；失败行按 10 条/页分页。
4. **清单页**：筛选空值统一归一为 `undefined`（`el-select` 清空可能给空字符串，避免后端 int 解析 422）；排序为 Element Plus 当前页本地排序；导出携带当前筛选但不带分页参数。
5. **详情页**：证据优先 `anomaly_evidence`，后端已兜底 `detail_json.evidence`；`is_abnormal=true` 整行浅红、字段与值红色加粗；六流单据以 Collapse + `el-descriptions` 展示；处置提交成功后重新拉取详情与处置时间线。
6. **规则库**：`el-switch` 使用单向 `model-value`，接口成功后才翻转，失败保持原值；现有阈值参数的类型与参数名锁定，仅可改值；新增参数校验标识符、唯一性与数值合法性；保存后刷新列表。
7. **图表**：`BaseChart.vue` 使用 `ResizeObserver` 响应容器尺寸变化，`setOption(option, true)` 全量替换，卸载时 `dispose()`，避免路由切换内存泄漏。

### 15.5 构建与验证状态

| 项目 | 结果 |
|---|---|
| 后端接口回归 | 沿用阶段 4~5 结果：`test_detection` T1~T7、`test_exception` E1~E5、`test_report` R1~R5 全部通过 |
| 前端依赖 | `echarts@^5.5.0`、`element-plus@^2.7.0` 已在 `package.json`，无需新增 |
| `npm run build`（`vue-tsc --noEmit && vite build`） | ⏸ **未执行**：当前环境无 Node/npm |
| 浏览器端联调 | ⏸ **未执行**：无前端运行环境 |
| 已完成检查 | 逐文件静态审阅；请求路径、参数名、状态枚举、响应字段与后端 router/schema 对齐；路由与菜单路径核对 |

**本地验证命令**：

```bash
cd frontend
npm install
npm run build          # 类型检查 + 生产构建
npm run dev            # http://localhost:5173/dashboard
```

建议冒烟顺序：`/rules`（启停/改阈值）→ `/import`（下载模板并上传）→ `/exceptions`（筛选/导出/处置）→ `/exceptions/:id`（处置提交）→ `/dashboard`（刷新指标与图表）。

### 15.6 目录变化（相对 §14.6）

**新增**：

```
frontend/src/api/import.ts
frontend/src/api/exceptions.ts
frontend/src/components/BaseChart.vue
frontend/src/constants/enums.ts
frontend/src/utils/download.ts
frontend/src/views/ImportView.vue
frontend/src/views/ExceptionList.vue
frontend/src/views/ExceptionDetail.vue
frontend/src/views/RuleLibrary.vue
```

**修改**：

| 文件 | 变更 |
|---|---|
| `frontend/src/views/Dashboard.vue` | 由占位页重写为风险总览（指标卡 + 三图 + 最近异常） |
| `frontend/src/api/request.ts` | Blob 保留响应头；统一错误提示支持 `detail` 与 Blob 错误体 |
| `frontend/src/api/rules.ts` | 新增 `updateRule` 与 `RulePatchPayload` |
| `frontend/src/router/index.ts` | 4 个路由切到真实页面；`/rules` 标题改为「规则库」 |
| `frontend/src/layouts/MainLayout.vue` | 菜单绝对路径 + 详情页父级高亮 |
| `PROJECT_CONTEXT.md` | §7.1 / §7.2 / §8 目录 / §10.4 / §13.2 D27~D28 / 本 §15 |

**未新增**：`src/api/index.ts`（按领域拆分即可）、`src/stores/*`（页面状态均在组件内，暂不需要 Pinia）、`src/components/*Chart` 分拆组件（统一由 `BaseChart` 承载）。

### 15.7 遗留问题（阶段 6 新增）

| # | 问题 | 影响 | 优先级 |
|---|---|---|---|
| S15 | 首页六维分布与趋势仅聚合最近 100 条（D27） | 数据量超过 100 时图表会低估；指标卡与风险分布仍精确 | 🟡 中 |
| S16 | 首页一次加载发起 7 个请求（5 计数 + 2 列表） | 首屏请求偏多；后续 `stats_router` 可用 1 个接口替代 | 🟡 中 |
| S17 | 规则阈值只能改值 / 新增，不能删除已有 key（D28） | 后端 PATCH 合并语义限制；删除需后端新增替换语义 | 🟢 低 |
| S18 | 前端未执行 `vue-tsc` / 构建（无 Node 环境） | 可能存在类型或模板编译问题，需在有 Node 的环境跑 `npm run build` | 🔴 高 |
| S19 | 无前端单元测试 / E2E 测试 | 页面行为依赖人工冒烟；后续可补 Vitest + Playwright | 🟡 中 |
| S20 | 导入页不展示导入历史，也不阻止重复上传同一文件 | 重复上传会重复落库；`import_task` 已有数据，可加历史列表与幂等提示 | 🟡 中 |
| S21 | 详情页「判断逻辑」由维度 + 规则编码 + 阈值组合生成 | 详情接口未返回规则 `description`；补充该字段后可直接展示权威说明 | 🟢 低 |
| S22 | CORS 未配置 `expose_headers`（承 S10） | 跨域部署时前端读不到 `Content-Disposition` / `X-Export-Total`，将退化为本地时间戳文件名 | 🟢 低 |
| S23 | `/transactions`、`/transactions/:id`、`/detection` 仍为占位页 | 交易查询与检测执行暂只能通过 API 调用；`GET /detection/batches` 也仍未实现（承 S2/S14） | 🟡 中 |

### 15.8 前端文件速查

| 关注点 | 文件 |
|---|---|
| 统一请求 / 错误提示 | `frontend/src/api/request.ts` |
| 文件下载与文件名 | `frontend/src/utils/download.ts` |
| 风险 / 状态 / 维度文案 | `frontend/src/constants/enums.ts` |
| ECharts 生命周期 | `frontend/src/components/BaseChart.vue` |
| 路由表 | `frontend/src/router/index.ts` |
| 页面 | `frontend/src/views/{Dashboard,RuleLibrary,ImportView,ExceptionList,ExceptionDetail}.vue` |

---

**文档结束。编码阶段以此为唯一源，若需调整，先更新此文档再改代码。**
