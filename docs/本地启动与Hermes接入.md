# 本地服务启停 + Hermes 接入速查

> 备忘用，免得每次问。端口：后端+前端 8021，MCP server 8022。
> 另有本地 Docker 生产环境（后端 :8031 / 前端 :8032），MCP 切环境方法见 [本地Docker生产环境.md](本地Docker生产环境.md)。

## 1. 服务启停（scripts/dev.sh）

```bash
bash scripts/dev.sh start     # 后台启动 后端(:8021) + MCP(:8022)，日志在 logs/
bash scripts/dev.sh stop      # 全部停止
bash scripts/dev.sh status    # 查看状态
bash scripts/dev.sh restart   # 重启
```

日志：`logs/backend.log` / `logs/mcp.log`。

单独停/启 MCP（不动后端）：

```bash
kill $(lsof -ti :8022 -sTCP:LISTEN)     # 停
cd tools/football-mcp && nohup uv run python -m src.server >> logs/mcp.log 2>&1 &   # 启
```

## 2. Hermes 接入 football MCP（只需做一次）

```bash
hermes mcp add football --url http://127.0.0.1:8022/mcp
hermes mcp test football    # 应列出 9 个工具
hermes mcp list
```

之后每次使用前只需确保服务已启动（第 1 步），然后 `hermes chat` 直接聊：
- 查询：「今年射手榜前三是谁？」
- 录入：「帮我记录：2026年12月10日和XX队踢了一场，3比1，张三进2个……」（预览确认后才落库）

## 3. Hermes 配置（排错用）

| 内容 | 位置 |
|---|---|
| 配置文件 | `~/.hermes/config.yaml`（模型等） |
| API key | `~/.hermes/.env`（`DEEPSEEK_API_KEY`） |
| 模型名 | `deepseek-chat`（不要用 deepseek-v4-flash，会报 550） |

改模型：`hermes config set model.default deepseek-chat`

## 4. 常见问题

- **API 报 401 / HTTP 550**：DeepSeek key 失效或模型名不对。验证 key：
  ```bash
  KEY=$(grep '^DEEPSEEK_API_KEY=' ~/.hermes/.env | cut -d= -f2)
  curl -s -o /dev/null -w '%{http_code}\n' --noproxy '*' https://api.deepseek.com/models -H "Authorization: Bearer $KEY"
  ```
  返回 200 即 key 可用。可用的 key 备份在 `agent/.env` 的 `AI_API_KEY`。
- **Connection error 混在其中**：可能被本机代理干扰，`env | grep -i proxy` 查看，必要时 unset 后再启动。
- **MCP 工具调用失败**：服务没启动，先 `bash scripts/dev.sh start`。
- **录入时说"您还没有球队"**：MCP 用的 token 固定是 cangming（绑定了梅州客家队），正常不会出现；出现说明 `tools/football-mcp/.env` 的 FOOTBALL_API_TOKEN 被改了。

## 5. agent CLI（另一条路，可不用 Hermes）

```bash
cd agent && uv run python chat.py    # 前提：服务已启动 + agent/.env 已填 AI_API_KEY
```
