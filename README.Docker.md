# Docker 部署指南

## 快速开始

### 使用 Docker Compose（推荐）

```bash
# 构建并启动容器
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止容器
docker-compose down
```

访问游戏：http://localhost:8080/index.html

---

### 使用 Docker

```bash
# 构建镜像
docker build -t neon-drift:latest .

# 运行容器
docker run -d \
  --name neon-drift-game \
  -p 8000:8000 \
  -p 8080:8080 \
  -v $(pwd)/data:/app/data \
  neon-drift:latest

# 查看日志
docker logs -f neon-drift-game

# 停止容器
docker stop neon-drift-game
docker rm neon-drift-game
```

---

## 端口说明

- **8000**: FastAPI 后端 API
  - API 文档: http://localhost:8000/docs
- **8080**: 前端游戏页面
  - 游戏入口: http://localhost:8080/index.html

---

## 数据持久化

数据库文件会保存在 `./data/neon_drift.db`，即使容器重启，用户数据和排行榜也会保留。

---

## 健康检查

容器会自动检查后端 API 的健康状态，确保服务正常运行。

---

## 自定义配置

如需修改数据库路径或其他配置，请编辑 `docker-compose.yml` 中的环境变量。
