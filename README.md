# 交易风险审计检测系统 · Demo

> **四流一致性审计** —— 合同流 / 货物流 / 资金流 / 票据流 + 信息流留痕
> **技术栈**：Vue 3 + Element Plus + FastAPI + PostgreSQL + Docker Compose
> **设计文档**：[PROJECT_CONTEXT.md](./PROJECT_CONTEXT.md) —— 所有字段、接口、规则以此为准

---

## 📦 快速启动（推荐：Docker Compose）

### 0. 前置
- Docker ≥ 24
- Docker Compose ≥ v2.20

### 1. 复制环境变量
```bash
cp .env.example .env
# 按需修改密码 / 端口，默认值开箱即用
```

### 2. 一键启动
```bash
# 首次构建 + 启动
docker compose up -d --build

# 查看日志
docker compose logs -f backend
docker compose logs -f frontend
```

### 3. 访问

| 服务 | URL |
|---|---|
| 前端页面 | http://localhost:5173 |
| 后端 Swagger | http://localhost:8000/docs |
| 后端健康检查 | http://localhost:8000/health |
| PostgreSQL | `localhost:5432`（用户 tradeaudit / 密码 tradeaudit_pwd） |
| pgAdmin（可选） | `docker compose --profile pgadmin up -d` → http://localhost:8888 |

### 4. 停止
```bash
docker compose down              # 停止容器，保留数据卷
docker compose down -v           # 彻底清除（包括 PostgreSQL 数据）
```

---

## 🧱 项目结构

```
交易风控审计检测系统/
├── docker-compose.yml          # Compose 编排
├── .env.example                # 环境变量模板
├── PROJECT_CONTEXT.md          # ⭐ 设计文档（所有接口/字段以此为准）
├── sql/init/
│   └── 01_seed_rules.sql       # PostgreSQL 首次启动自动灌入 12 条规则种子
│
├── backend/                    # FastAPI
│   ├── requirements.txt
│   ├── Dockerfile
│   └── app/
│       ├── main.py             # 入口 + CORS + create_all + /health
│       ├── config.py           # pydantic-settings
│       ├── database.py         # engine / SessionLocal / Base + 模型 import 触发
│       ├── models/             # 13 张表 ORM（见 §3）
│       ├── routers/            # API 路由（开发中）
│       ├── services/           # 业务服务（开发中）
│       └── rules/              # 12 个规则 Handler（开发中）
│
└── frontend/                   # Vue3 + Vite + Element Plus
    ├── package.json
    ├── vite.config.ts
    ├── Dockerfile + nginx.conf
    └── src/
        ├── main.ts + App.vue
        ├── router/index.ts
        ├── api/request.ts      # ⭐ 唯一 axios 实例，禁止页面直接 import axios
        ├── layouts/MainLayout.vue
        └── views/              # Dashboard + 7 个占位路由
```

---

## 🗄️ 数据库（13 张表，create_all，无迁移工具）

首次启动时 FastAPI lifespan 自动执行 `Base.metadata.create_all(bind=engine)`，PostgreSQL 首次建库后 `docker-entrypoint-initdb.d/01_seed_rules.sql` 灌入 12 条 rule_def 种子。

完整字段见 [PROJECT_CONTEXT.md §4](PROJECT_CONTEXT.md#4-数据库表结构设计)。

| 分类 | 表 | 说明 |
|---|---|---|
| **业务事实（六流）** | `contract` · `declaration` · `logistics` · `payment` · `invoice` · `approval_record` | 合同/报关/物流/资金/发票/审批 |
| **规则 & 检测** | `rule_def` · `detection_batch` · `anomaly` · `anomaly_evidence` | 规则定义 · 检测批次 · 异常 · 证据链 |
| **辅助** | `import_task` · `transaction_master` | 导入任务 · 交易主表（规则引擎主力） |
| **预留** | `user` · `audit_log` | Demo 暂不启用，空模型占位 |

---

## 🧪 本地开发（非 Docker）

```bash
# ---- 后端 ----
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL="postgresql+psycopg2://tradeaudit:tradeaudit_pwd@localhost:5432/tradeaudit"
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# ---- 前端 ----
cd frontend
npm install
npm run dev          # Vite dev server → http://localhost:5173
# vite.config.ts 里 proxy 默认 target = http://backend:8000（容器）
# 本地开发把 target 改成 http://localhost:8000
```

本地开发需要自己先起 PostgreSQL（或临时用 `docker run -p 5432:5432 -e POSTGRES_USER=... -e POSTGRES_PASSWORD=... -e POSTGRES_DB=... postgres:16-alpine`）。

---

## 📋 开发路线图

按 [PROJECT_CONTEXT.md §10.4 编码顺序](PROJECT_CONTEXT.md#104-编码顺序按依赖关系)：

- [x] **阶段 1 · 基础设施**（当前已完成）
  - docker-compose + .env
  - FastAPI 骨架（CORS + create_all + /health）
  - Vue3 骨架（Vite + Element Plus + MainLayout + 占位 Dashboard）
  - 13 张表 ORM
  - rule_def 12 条种子 SQL
- [ ] 阶段 2 · 规则引擎：`rules/base.py` + `rules/rule_01~12.py`
- [ ] 阶段 3 · 导入 & 聚合服务：`import_service.py` + `aggregate_service.py`（§10.1 transaction_id 对齐）
- [ ] 阶段 4 · 检测服务：`detection_service.py`（父先子后写库）
- [ ] 阶段 5 · API 路由：6 组 router 全部
- [ ] 阶段 6 · 前端页面：8 个 views 全部
- [ ] 阶段 7 · Demo 数据：12 条规则各命中 ≥ 1 条的 CSV
- [ ] 阶段 8 · 联调验收：`docker compose up` 端到端跑通

---

## ⚠️ 纪律

> 所有编码 **严格对齐** [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) 的字段和接口。
> 发现文档有误？先改文档再改代码，不要口头约定。

