# ============================================================
# Frontend Dockerfile —— 多阶段：Node 构建 → Nginx 生产
# ============================================================

# ---- Stage 1: Builder ----
FROM node:20-alpine AS builder

WORKDIR /app

# 先装依赖，利用 layer cache；国内服务器用淘宝镜像
COPY package*.json ./
RUN npm config set registry https://registry.npmmirror.com && \
    npm install --no-audit --no-fund

# 再拷贝源码
COPY . .

# 构建产物
ARG VITE_API_BASE_URL
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL:-http://localhost:8000/api/v1}
RUN npm run build

# ---- Stage 2: Nginx 生产镜像 ----
FROM nginx:1.27-alpine AS production

# 默认配置：SPA 路由回退到 index.html
COPY nginx.conf /etc/nginx/conf.d/default.conf

COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
