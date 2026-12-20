# 单机部署指南（Windows）

> football_platform 单人工具版部署说明。数据库为 SQLite 单文件，前后端由同一个 uvicorn 进程托管，浏览器直连后端端口，无需 Docker / nginx / PostgreSQL。
> 局域网内其他设备（如手机）也可通过本机 IP 访问。

---

## 1. 安装 uv 与 Python 环境

```powershell
# 安装 uv（Windows PowerShell）
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 在项目 backend-server 目录创建 venv 并安装依赖
cd backend-server
uv venv
uv pip install -r requirements.txt
```

## 2. 前端构建

```powershell
cd frontend-pc
npm install
npm run build
```

产物在 `frontend-pc/dist/`，后端默认从这里托管（`FRONTEND_DIST` 可改路径）。

## 3. 配置 .env

在 `backend-server/` 下创建 `.env.dev`（默认 ENV=dev 加载它）：

```ini
ENV=dev
DATABASE_URL=sqlite:///./data/football.db
SECRET_KEY=用 openssl rand -hex 32 或 Python secrets 生成
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# 单机部署
FRONTEND_DIST=../frontend-pc/dist
BACKUP_TOKEN=自己生成一个随机串
BACKUP_DIR=./data/backups
BACKUP_KEEP=30

# AI（可选，暂未启用 AI 模块可留默认）
AI_API_KEY=
AI_BASE_URL=https://api.deepseek.com
AI_MODEL=deepseek-chat
```

首次启动自动建表 + 种子数据（admin/admin234、cangming/cangming234、梅州客家队）。

## 4. 数据迁移（从旧 PG 库一次性导入）

在装了 psycopg 和项目依赖的环境里：

```bash
cd backend-server
python scripts/migrate_pg_to_sqlite.py --pg-url postgresql+psycopg://用户@localhost:5432/football_platform_dev
```

脚本输出各表行数对照（teams/users/players/matches/match_players/wc_*）。没有旧库则跳过此步。

## 5. 启动服务

```powershell
cd backend-server
.\.venv\Scripts\activate
uvicorn main:app --host 0.0.0.0 --port 8021
```

浏览器访问 `http://localhost:8021` 即为完整前端（SPA），`/api/*` 为接口，`/docs` 为 API 文档。
局域网其他设备访问 `http://<本机IP>:8021`（需放行防火墙 8021 端口）。

> ⚠️ **无鉴权风险提示**：本工具的读写接口大多只需登录（种子账号密码是公开的），局域网内任何知道地址的人都能改数据。仅在自己的家庭/私人网络开放，不要暴露到公网。

## 6. NSSM 注册 Windows 服务（崩溃自动重启）

从 https://nssm.cc/download 下载 nssm.exe（放到 PATH 内）：

```powershell
nssm install FootballPlatform "C:\path\to\backend-server\.venv\Scripts\uvicorn.exe" main:app --host 0.0.0.0 --port 8021
nssm set FootballPlatform AppDirectory "C:\path\to\backend-server"
nssm set FootballPlatform AppStdout "C:\path\to\backend-server\logs\service.log"
nssm set FootballPlatform AppStderr "C:\path\to\backend-server\logs\service.log"
nssm set FootballPlatform AppRotateFiles 1
nssm start FootballPlatform
```

卸载：`nssm remove FootballPlatform confirm`

## 7. 计划任务每日备份

备份通过 `POST /api/system/backup` 触达（请求头 `X-Local-Token` 等于 `.env` 里的 `BACKUP_TOKEN`，备份到 `BACKUP_DIR`，自动保留最近 `BACKUP_KEEP` 份）。

创建 `scripts\daily_backup.ps1`：

```powershell
$token = "与 .env 中 BACKUP_TOKEN 一致"
try {
    Invoke-RestMethod -Uri "http://localhost:8021/api/system/backup" -Method Post -Headers @{ "X-Local-Token" = $token } -TimeoutSec 60 | Out-File "$env:USERPROFILE\backups\backup_last.log"
} catch {
    $_ | Out-File "$env:USERPROFILE\backups\backup_last.log"
}
```

注册计划任务（每天 02:30，需先建目录 `%USERPROFILE%\backups`）：

```powershell
schtasks /create /tn "FootballDailyBackup" /tr "powershell -ExecutionPolicy Bypass -File C:\path\to\scripts\daily_backup.ps1" /sc daily /st 02:30
```

**数据搬迁到新机器**：拷贝整个 `backend-server/data/` 目录（含 football.db 及 backups/）即可。

## 8. 旧部署方式（已退役）

- Docker / nginx / PostgreSQL 多容器部署：代码保留但不再使用
- `scripts/backup_db.sh`（pg_dump + crontab）：已废弃，见文件头部注释
- 生产服务器 115.191.30.167（:8031/:8032）：PG 时代部署，改造后不再更新
