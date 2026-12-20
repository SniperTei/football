# football-mcp 部署指南（Windows）

> 把 football_platform 的球队数据工具以 MCP server 形式暴露给 AI agent（Hermes / OpenClaw / Claude Code 等）。
> 架构：AI agent → football-mcp（:8022，本机回环）→ football_platform 后端（:8021，REST API）→ SQLite。
> MCP server 不直连数据库，只走 REST API；前置条件是主服务已按《部署_单机Windows.md》跑通。

---

## 1. 前置条件

- 主服务已部署并可访问 `http://127.0.0.1:8021/api`（见《部署_单机Windows.md》）
- uv 已安装（同主服务）
- 确认库里有你绑定的球队：登录后端 UI 能看到「我方球队」（种子用户 cangming 绑定梅州客家队）

## 2. 安装 football-mcp

```powershell
cd D:\football_platform\tools\football-mcp
uv sync
```

## 3. 签发长效 token

> 关键：token 必须是**绑定了你球队的用户**（如 cangming），不能用 admin——
> 录入比赛时后端用当前用户的 `my_team_id` 当主队，admin 没绑球队会被拒。

```powershell
cd D:\football_platform\backend-server
# 在主服务的 Python 环境里执行（默认 admin，改成你的用户名）
python scripts\mint_long_lived_token.py --user cangming --years 10
```

输出即 JWT，下一节用。

## 4. 配置 .env

在 `tools\football-mcp\` 下创建 `.env`（可从 `.env.example` 复制）：

```ini
FOOTBALL_API_BASE=http://127.0.0.1:8021/api
FOOTBALL_API_TOKEN=上一步签发的 JWT
MY_TEAM_NAME=梅州客家队
MCP_HOST=127.0.0.1
MCP_PORT=8022
PENDING_TTL=600
```

## 5. 启动

手动启动（前台，调试用）：

```powershell
cd D:\football_platform\tools\football-mcp
uv run python -m src.server
```

看到 `Uvicorn running on http://127.0.0.1:8022` 即成功。加 `--stdio` 参数可切换 stdio 模式（给只支持 stdio 的客户端用）。

### 注册为 Windows 服务（NSSM，可选）

```powershell
# 安装 NSSM（如尚未安装）：winget install nssm 或从 nssm.cc 下载
nssm install FootballMCP "D:\football_platform\tools\football-mcp\.venv\Scripts\python.exe" "-m src.server"
nssm set FootballMCP AppDirectory D:\football_platform\tools\football-mcp
nssm set FootballMCP AppStdout D:\football_platform\tools\football-mcp\logs\out.log
nssm set FootballMCP AppStderr D:\football_platform\tools\football-mcp\logs\err.log
nssm start FootballMCP
```

> 服务只监听 127.0.0.1，不暴露到局域网；不要改成 0.0.0.0（token 虽长效但 MCP 无鉴权，工具含写操作）。

## 6. AI agent 接入

### Hermes Agent

MCP 页面 → **ADD SERVER**：

| 字段 | 值 |
|---|---|
| Name | `football` |
| Transport | `streamable-http`（HTTP） |
| URL | `http://127.0.0.1:8022/mcp` |

保存后点测试，应列出 9 个工具。

### OpenClaw

```powershell
openclaw mcp set football '{"url":"http://127.0.0.1:8022/mcp","transport":"streamable-http"}'
openclaw mcp probe football      # 实时连接并列出工具
openclaw mcp status --verbose    # 查看整体状态
```

### Claude Code（调试对比用）

```powershell
claude mcp add football --transport http http://127.0.0.1:8022/mcp
```

## 7. 验收清单

接入后对 agent 说：

1. 「查一下射手榜前三」→ 洗衣服 / 智星 / 啊原（数值与前端一致）
2. 「上周我们和 XX 队踢了一场，2:1，洗衣服进了两个，帮我记一下」
   → agent 应先调 preview_match 给你预览（含 pending_id），你确认后才调 confirm_match 落库
3. 「我们和 STCY 历史交锋怎样」→ head_to_head 返回交锋记录

## 8. 故障排查

| 现象 | 原因 / 处理 |
|---|---|
| 工具报「无法连接主服务」 | 后端 :8021 没启动，或 .env 的 FOOTBALL_API_BASE 写错 |
| 报 401/403 或「您还没有球队」 | token 失效或用了 admin；重新用绑球队的用户签发（第 3 步） |
| confirm 说 pending_id 过期 | 预览超过 10 分钟（PENDING_TTL），让 agent 重新 preview |
| 端口占用 | 改 .env 的 MCP_PORT，客户端 URL 同步改 |
| OpenClaw 连不上 | `openclaw mcp doctor football --probe` 看详细错误；确认 transport 是 streamable-http 不是 sse |

## 9. 升级

```powershell
cd D:\football_platform
git pull
cd tools\football-mcp
uv sync
nssm restart FootballMCP
```

> 注意：pending 预览存在 MCP server 进程内存里，重启后未确认的预览会失效，需重新 preview。
