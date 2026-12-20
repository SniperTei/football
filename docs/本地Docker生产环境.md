# 本地双环境：dev（裸进程）+ 生产（Docker）

> 以后主要在 Windows 电脑上跑。所有命令都是 docker compose，PowerShell 直接可用，无需 bash。

## 环境划分

| | dev（测试） | 本地生产（Docker） |
|---|---|---|
| 启动方式 | `bash scripts/dev.sh start`（或手动 uvicorn） | `docker compose` 一键 |
| 端口 | 后端+前端 8021，MCP 8022 | 后端 8031，前端 8032 |
| 数据库 | `backend-server/data/football.db` | `backend-server/data_prod/football.db` |
| SECRET_KEY | dev 自己的 | `.env.local-prod` 里独立的 |

两个环境完全隔离：不同端口、不同数据库文件、不同签名密钥。

## 各部分的「环境」语义（心智模型）

代码全是同一套，区别在实例与指向：

| | 实例数 | 端口 | 区别在哪 |
|---|---|---|---|
| **backend** | 2 个实例同时存在 | dev :8021 / 生产 :8031 | dev 是 uvicorn 裸进程，生产是 Docker 容器；连不同的数据库文件（`data/` vs `data_prod/`），SECRET_KEY 不同，token 不通用 |
| **frontend** | 2 份部署产物 | dev :8021 / 生产 :8032 | 代码无差别、无环境配置（全是相对路径 `/api`）；dev 由 backend :8021 托管 dist，生产是构建进 nginx 容器镜像的 dist；**连哪个后端取决于谁服务它** |
| **MCP** | 1 个进程，二选一 | 固定 :8022 | 监听端口不变，指向由 `.env` 决定（dev→:8021，生产→:8031），见下文切换方法，重启即切换 |

Hermes / agent 只认 MCP（:8022），所以切换环境 = 拨 MCP 的 `.env` 开关，其他都不用动。

## 生产环境操作（PowerShell）

```powershell
# 启动（首次或代码有改动时加 --build）
docker compose -f docker-compose.local-prod.yml --env-file .env.local-prod up -d --build

# 停止
docker compose -f docker-compose.local-prod.yml --env-file .env.local-prod down

# 状态 / 日志
docker compose -f docker-compose.local-prod.yml --env-file .env.local-prod ps
docker compose -f docker-compose.local-prod.yml logs -f backend

# 前端：http://localhost:8032    API：http://localhost:8031
```

## MCP server 切环境（dev ↔ 生产）

MCP 用哪个环境由 `tools/football-mcp/.env` 的两个变量决定：

```
FOOTBALL_API_BASE=http://127.0.0.1:8021/api   # dev
FOOTBALL_API_BASE=http://127.0.0.1:8031/api   # 本地生产
FOOTBALL_API_TOKEN=eyJ...                     # 各环境的 token 不通用！
```

仓库里放了两份模板：`tools/football-mcp/.env.dev` 和 `.env.prod`，切换 = 把对应文件复制为 `.env` 然后重启 MCP：

```powershell
# 切到本地生产
Copy-Item tools\football-mcp\.env.prod tools\football-mcp\.env -Force
# 切回 dev
Copy-Item tools\football-mcp\.env.dev tools\football-mcp\.env -Force

# 重启 MCP（先杀再起）
Get-NetTCPConnection -LocalPort 8022 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess }
cd tools\football-mcp; uv run python -m src.server
```

## 签发环境 token（每个环境各自签一次）

生产 token 在生产容器里签（用生产的 SECRET_KEY 和数据库）：

```powershell
docker compose -f docker-compose.local-prod.yml --env-file .env.local-prod exec backend `
  python scripts/mint_long_lived_token.py --user cangming
```

把输出填进 `tools/football-mcp/.env.prod` 的 FOOTBALL_API_TOKEN。

## 数据管理

- 数据落在 `backend-server/data_prod/football.db`（bind mount），直接拷贝文件即可备份
- **从 dev 导数据到生产**：dev 停止后，把 `backend-server/data/football.db`（连同 -wal/-shm，如有）复制到 `backend-server/data_prod/`，重启容器
- 注意：容器重建**不会**丢数据（数据库在挂载目录，不在容器层）；但球队 logo 图片如果 docker cp 进过前端容器，重建会丢

## Windows 注意事项

- 需要 Docker Desktop（WSL2 后端）；compose 里的相对路径挂载 Docker Desktop 会自动转换
- 后端镜像已内置 wqy-zenhei 字体，中文 PDF 月报可直接用
- dev 环境（uvicorn 裸进程）如需在 Windows 跑：Python + `pip install -r requirements.txt`，前端 `npm run dev`；参考 scripts/dev.sh 里的端口约定

## 端口冲突排查与修改

用到的端口：8021（dev 后端+前端）、8022（MCP）、8031（生产后端）、8032（生产前端）。
都不是 Windows 常用端口，冲突概率低；唯一要留意的是 Hyper-V/WSL2 的动态端口保留（每次重启可能变化，偶尔砸中 8000+ 段）。

排查（PowerShell）：

```powershell
# 查看 Windows 保留的端口区间（若覆盖 8021/8022/8031/8032 则需换端口）
netsh interface ipv4 show excludedportrange protocol=tcp

# 查看端口是否被进程占用
netstat -ano | findstr "8021 8022 8031 8032"
```

修改端口（改完重启对应服务）：

| 端口 | 改哪里 |
|---|---|
| 生产 backend :8031 | `docker-compose.local-prod.yml` 中 `"8031:8000"` 的左边 |
| 生产 frontend :8032 | 同文件中 `"8032:80"` 的左边 |
| MCP :8022 | `tools/football-mcp/.env` 的 `MCP_PORT`；**且要同步**：Hermes 重新注册（`hermes mcp remove football` + `hermes mcp add football --url http://127.0.0.1:新端口/mcp`）、agent 的 `FOOTBALL_MCP_URL` |
| dev 后端+前端 :8021 | `scripts/dev.sh` 的 `BACKEND_PORT`（MCP `.env.dev` 的 `FOOTBALL_API_BASE` 也要同步） |

注意：compose 里冒号左边是宿主机端口（改这个），右边是容器内端口（别动）；MCP 改端口要连着 Hermes 注册和 agent 配置一起改。
