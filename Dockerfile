# ============================================================
# Cloud Run 用マルチステージビルド(/)
#   Stage1: Reactフロントをビルド → dist
#   Stage2: Python(FastAPI) にdistを載せて配信
# ============================================================

# ---- Stage 1: フロントbuild ----
FROM node:20-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: ランタイム ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY data/recipes ./data/recipes
COPY --from=frontend /app/frontend/dist ./frontend/dist

# Cloud Run は $PORT(=8080) を注入する
ENV PORT=8080
CMD exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT}
