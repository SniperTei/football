# football-mcp

football_platform 的 MCP server：把球队数据能力暴露给 AI agent（Hermes / OpenClaw / Claude Code 等）。

数据路径只走主服务 REST API（http://127.0.0.1:8021/api）+ 长效 JWT，不直连数据库。
部署见 `docs/MCP部署_Windows.md`（仓库根 docs/ 目录）。

## 快速开始

```bash
uv sync
cp .env.example .env   # 填入 FOOTBALL_API_TOKEN（用 backend-server/scripts/mint_long_lived_token.py 签发）
uv run python -m src.server        # streamable HTTP，http://127.0.0.1:8022/mcp
uv run python -m src.server --stdio  # stdio 模式
```

## 工具清单

### 查询（只读）

| 工具 | 参数 | 说明 |
|---|---|---|
| `list_teams` | `keyword?` | 列出球队（`[id] 名称`），id 是其他工具的参数锚点 |
| `search_players` | `team_id?`, `keyword?` | 查球员，至少提供其一 |
| `recent_matches` | `team_id`, `limit?=10` | 某队最近比赛（含比分/日期） |
| `top_scorers` | `team_id?`, `year?` | 射手榜（前 15） |
| `top_assists` | `team_id?`, `year?` | 助攻榜（前 15） |
| `team_stats` | `team_id` | 总场次/胜平负/进失球/近期战绩 |
| `head_to_head` | `team_id`, `opponent_name` | 与指定对手的历史交锋（名字精确匹配优先，包含匹配兜底，多命中会列出候选） |

### 录入（两步制，防误写）

| 工具 | 参数 | 说明 |
|---|---|---|
| `preview_match` | `date`(YYYY-MM-DD), `opponent_name`, `score_for`, `score_against`, `players?[{name, goals?, assists?}]`, `notice_id?` | 生成预览 + `pending_id`（10 分钟有效）；预览含**最终出勤名单**（每人进球/助攻，仅出勤单独标注）。校验：比分/进球/助攻须为非负整数（非法拒绝）；球员名须在名册中（查不到拒绝）；非精确匹配（疑似错别字）标 ⚠ 放行但提示核对，落库用名册 id + 规范名。传 `notice_id` 时按该预告报名名单**自动预填**出勤名单（显式 players 优先，爽约者先 cancel_signup 再 preview），confirm 后自动回填预告关联 |
| `confirm_match` | `pending_id` | 确认落库；对手不存在时由后端按名自动创建 |

录入约定：agent 必须先把预览全文（尤其出勤名单）展示给用户，用户对任何球员名/数字有异议时禁止 confirm，须修正后重新 preview；用户明确同意后才调 `confirm_match`。

### 报名（预告 + 管理员代报 + 爽约统计）

| 工具 | 参数 | 说明 |
|---|---|---|
| `publish_match_notice` | `date`(YYYY-MM-DD), `opponent_name`, `deadline?`(YYYY-MM-DD), `venue?`, `notes?` | 发布报名预告（不建比赛），返回预告 id |
| `signup_players` | `names[]`, `notice_id?` | 按姓名批量报名（管理员代报）。notice_id 省略时：恰 1 条 open 预告自动用；多条列出让用户选；0 条提示先发预告。**整批拒绝**：名单有任一找不到/歧义姓名则全部不写入 |
| `cancel_signup` | `name`, `notice_id?` | 取消报名（「XX 不去了」）；取消是状态翻转，历史保留，之后可重报 |
| `list_signups` | `notice_id?` | 查看预告的已报名/已取消名单 |
| `close_notice` | `notice_id` | 关闭预告（停止报名） |
| `signup_stats` | 无 | 爽约率统计表：每人的报名/出场/爽约次数、爽约率、报名率（爽约率降序）。爽约 = 报名了但没出场，以已关联比赛的出勤记录为准 |

报名约定：预告录入比赛时（preview_match 传 notice_id）才会产生爽约统计；未关联比赛的预告永远 open，记得在录入时带上 notice_id。设计详见 [docs/比赛报名功能设计.md](../../docs/比赛报名功能设计.md)。

## 审计日志

每次工具调用写入 `logs/audit.log`（目录可用 `AUDIT_LOG_DIR` 改）：

```
2026-12-01 21:00:00,123 | preview_match | args={"date": "2026-02-15", ...} | 340ms | ok
```

## 配置项（.env）

| 变量 | 默认 | 说明 |
|---|---|---|
| `FOOTBALL_API_BASE` | `http://127.0.0.1:8021/api` | 主服务地址 |
| `FOOTBALL_API_TOKEN` | 无 | 长效 JWT，须用绑定了主队的用户签发；**各环境 token 不通用** |
| `MY_TEAM_NAME` | `梅州客家队` | 录入时的主队名 |
| `MCP_HOST` / `MCP_PORT` | `127.0.0.1` / `8022` | 监听地址（保持回环） |
| `PENDING_TTL` | `600` | 预览有效期（秒） |
| `AUDIT_LOG_DIR` | `logs` | 审计日志目录 |

### dev / 生产环境切换

仓库（本地）备有两份模板：`.env.dev`（指 dev :8021）和 `.env.prod`（指本地 Docker 生产 :8031），切换 = 复制为 `.env` 后重启 MCP。详见 [docs/本地Docker生产环境.md](../../docs/本地Docker生产环境.md)。

## 测试

```bash
uv run pytest --ignore=tests/manual_client_test.py   # respx mock 主服务，61 个用例，不依赖后端运行
```

`tests/manual_client_test.py` 是连真实 server 的手动冒烟脚本。
