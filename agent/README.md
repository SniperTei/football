# football-agent（简化版）

最小 tool-calling CLI agent：DeepSeek（OpenAI 兼容协议）+ football-mcp 工具。
不依赖任何 agent 框架，核心就是一个对话循环（chat.py，~150 行）。

```
你（终端）→ chat.py → DeepSeek
                ↓ tool_calls
           football-mcp (:8022) → 主服务 REST API (:8021) → SQLite
```

## 使用

```bash
# 1. 启动主服务 + MCP server
bash scripts/dev.sh start

# 2. 配置 key
cp .env.example .env   # 填入 AI_API_KEY（DeepSeek）

# 3. 安装依赖并进入对话
uv sync
uv run python chat.py
```

命令行内：`/reset` 清空会话，`/exit` 退出。

## 特性

- 15 个 MCP 工具全部可用（7 查询 + 2 录入 + 6 报名），工具列表启动时自动发现
- 录入比赛遵守两步制：preview_match 预览给你确认后才会 confirm_match；
  存在报名预告时传 notice_id，出勤名单按报名名单自动预填
- 报名代报流程：发预告 → 贴名单整批报名（错别字带警告核对）→ 取消/补报 → 爽约统计
- 权限说明：MCP 使用 cangming 的 token（梅州客家队 owner），只能操作本队数据，
  队隔离与 team_role 校验都在后端完成
- 每次工具调用在终端打印 `⚙ 调用工具 xxx(...)`，过程透明
- 单轮支持 LLM 连续调用多个工具（如先 list_teams 再 head_to_head）

## 配置项（.env）

| 变量 | 默认 | 说明 |
|---|---|---|
| `AI_API_KEY` | 必填 | DeepSeek key，勿提交 git |
| `AI_BASE_URL` | `https://api.deepseek.com` | OpenAI 兼容服务地址 |
| `AI_MODEL` | `deepseek-chat` | 模型名 |
| `FOOTBALL_MCP_URL` | `http://127.0.0.1:8022/mcp` | MCP server 地址 |
