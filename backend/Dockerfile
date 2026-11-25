# ============================================================
# 交易风险审计检测系统 · Backend Dockerfile
# 多阶段构建：builder 安装依赖 → production 拷贝 + 运行
# ============================================================

# ---- Stage 1: 依赖安装 ----
FROM python:3.11-slim AS builder

WORKDIR /build

# psycopg2-binary 已含预编译 wheel，无需 gcc/libpq-dev
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install \
    -i https://pypi.tuna.tsinghua.edu.cn/simple \
    -r requirements.txt

# ---- Stage 2: 生产镜像 ----
FROM python:3.11-slim AS production

WORKDIR /app

COPY --from=builder /install /usr/local

# 不执行 apt-get：psycopg2-binary 自带 libpq，无需 libpq5；
# 健康检查改用 Python 标准库，无需 curl。避免国内服务器连不上 deb.debian.org。

# 拷贝项目代码
COPY app ./app
COPY data ./data

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# 健康检查（与 docker-compose healthcheck 配合）
HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status==200 else 1)"

EXPOSE 8000

# 启动入口
CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000"]
