# football-mcp-server 开发计划

> 目标：把 football_platform 的后端 REST API 封装成独立 MCP server，
> 最终部署在 **Windows 本机**，供 **Hermes / OpenClaw**（及任何 MCP 客户端）复用。
> 本计划是实施依据，按阶段推进，每阶段有验收标准。

---

## 0. 总体决策（已定，不重新讨论）

| 决策点 | 结论 | 理由 |
|---|---|---|
| 接入方式 | **MCP server 独立进程**，不直接给某个 agent 写 function calling | 工具层一次封装，多 agent 复用（Hermes、OpenClaw、Claude Code 等都只是客户端） |
| 传输协议 | **Streamable HTTP**（`http://127.0.0.1:8022/mcp`），同时支持 stdio 模式备用 | 多客户端共享一个 server 实例；stdio 每客户端各起一份，浪费且状态不共享 |
| 数据访问路径 | **只走 REST API（:8021），不直连 SQLite** | 单一事实来源，业务校验/权限/信封逻辑不重复实现 |
| 实现语言 | Python 3.10+ + 官方 `mcp` SDK（FastMCP） | Hermes 是 Python；SDK 同时支持 HTTP/stdio 两种 transport |
| 落库确认机制 | 写操作两步制：`preview_*` 返回待写数据 + pending_id（TTL 10min），`confirm_*` 才真正执行 | 所有挂上来的 agent 共享这套安全约束，防误写 |
| 工具暴露范围 | 精选高层动作，**不透传原始 30+ 端点**；**永不暴露删除类端点和 wc_* 预测端点** | 工具语义稳定是复用性的前提；降低 agent 误操作面 |
| 鉴权 | 预签发长效 JWT 放 Windows 侧环境变量 `FOOTBALL_API_TOKEN`；server 不做按调用方鉴权（单人工具） | 简单够用；前提是只挂可信 agent，端口只绑 127.0.0.1 |

## 1. 仓库与运行形态

```
football_platform/
├── tools/
│   └── football-mcp/           # 新增，独立小项目（可整体拷到 Windows）
│       ├── pyproject.toml      # uv 管理，依赖：mcp[fastmcp], httpx, pydantic
│       ├── .env.example        # FOOTBALL_API_BASE / FOOTBALL_API_TOKEN / MCP_PORT / PENDING_TTL
│       ├── src/
│       │   ├── server.py       # FastMCP 入口（HTTP + stdio 双模式，--stdio 切换）
│       │   ├── api_client.py   # httpx 封装：信封解析（code==200 取 data，否则抛出带 msg 的错误）、重试、超时
│       │   ├── pending.py      # 预览确认的进程内 pending 字典（TTL + 惰性清理）
│       │   └── tools/          # 每组工具一个模块
│       │       ├── query.py    # 只读查询类
│       │       └── record.py   # 录入类（preview/confirm）
│       └── tests/              # mock httpx（respx）单测 + MCP inspector 手测清单
├── scripts/
│   └── mint_long_lived_token.py  # 新增：为 MCP 签发长效 JWT（默认 10 年，仅本机用）
└── docs/
    └── MCP部署_Windows.md      # 部署 + Hermes/OpenClaw 接入文档（M3 产出）
```

**Windows 运行形态**（M3 落地）：
- uv 装好依赖后，NSSM 注册 `python -m src.server` 为 `FootballMcp` 服务（绑 127.0.0.1:8022），崩溃自动重启
- 依赖 football_platform 主服务（:8021）在线；server 启动时探活，API 掉线时工具返回友好错误

## 2. 工具清单（v1，9 个）

### 只读类（query.py）

| 工具 | 参数 | 对应 API | 说明 |
|---|---|---|---|
| `list_teams` | keyword? | GET /teams | 球队列表/搜索，返回 id+name（id 是其他工具的参数锚点） |
| `search_players` | team_id?, keyword? | GET /players | 球员查询（录比赛前先查 id/确认名字） |
| `recent_matches` | team_id?, limit=10 | GET /matches/team/{id} | 最近比赛列表 |
| `top_scorers` | team_id?, year? | GET /stats/goals | 射手榜 |
| `top_assists` | team_id?, year? | GET /stats/assists | 助攻榜 |
| `team_stats` | team_id | GET /stats/team/{id}/stats | 胜率/进失球/近期战绩 |
| `head_to_head` | team_id, opponent_name | 先 list_teams 解析对手名→id，再 GET /stats/team/{id}/head-to-head/{oid} | 对战历史（接受对手中文名，内部解析） |

### 录入类（record.py，两步制）

| 工具 | 参数 | 说明 |
|---|---|---|
| `preview_match` | date(YYYY-MM-DD), opponent_name, score_for, score_against, players[{name, goals, assists}] | 不落库：解析我方 team_id（环境变量 `MY_TEAM_NAME`，默认「梅州客家队」）、对手名精确→ilike 匹配（无则标记将自动建队）、球员名→id（找不到的列出让 agent 追问）；返回待写预览 + pending_id |
| `confirm_match` | pending_id | 校验 TTL 后走 POST /matches 落库（我方恒 home，match_type=friendly, status=completed），返回创建结果 |

> 球员名→id 的解析放在 preview 阶段失败即返回 missing，不进 LLM 猜测；这是原 P2 状态机思路的最小子集（不要 NL2SQL、不要意图路由）。

## 3. 阶段计划

### M1：脚手架 + 只读工具（先证明链路通）
1. 建项目骨架（uv + FastMCP + httpx 封装 + 信封解析）
2. 实现 7 个只读工具
3. `scripts/mint_long_lived_token.py`（读 .env SECRET_KEY 签发长效 JWT）
4. 验收：
   - `mcp dev` / MCP Inspector 里 7 个工具全部调用成功
   - Claude Code 里挂上 `http://127.0.0.1:8022/mcp`，问「射手榜前三」能答对且数值与前端一致
   - API 掉线时工具返回中友好错误而非堆栈

### M2：录入工具（preview/confirm 闭环）
1. pending 字典（TTL 10min、惰性清理）
2. `preview_match` / `confirm_match` 实现（对手名匹配、球员名解析、将自动建队提示）
3. respx 单测：正常/缺球员/对手不存在/confirm 过期
4. 验收：
   - Claude Code 实测一句话录入：「11月30号对测试队3比1，XX进2球」→ 预览 → 确认 → 前端可见该场比赛
   - 故意写错球员名，agent 能转述 preview 返回的 missing 列表并追问
   - 主服务端 pytest 全量回归不受影响（MCP 不改动主服务代码）

### M3：Windows 部署 + 客户端接入
1. `docs/MCP部署_Windows.md`：uv 安装 → 拷贝 tools/football-mcp → .env（API base/token/my_team）→ NSSM 注册（AppDirectory、日志轮转）→ 验证
2. Hermes 接入：Python mcp 客户端配置示例（streamable HTTP URL）
3. OpenClaw 接入：按其 MCP server 配置格式写示例
4. 验收：Windows 上 NSSM 服务常驻；Hermes 与 OpenClaw **同时**连同一实例各成功调用一个只读工具 + 一次完整录入

### M4：打磨
1. 工具结果中文化、字段裁剪（只返回 agent 需要的字段，控制 token 消耗）
2. 日志（工具调用审计：谁在何时调了什么、preview/confirm 轨迹）
3. README：工具清单与参数说明

## 4. 风险与预案

| 风险 | 预案 |
|---|---|
| 多 agent 并发写撞 SQLite 锁 | 主服务已设 timeout=30；单人频率极低，M4 日志里观察，真出现再排队 |
| 长效 JWT 泄漏 = 写权限泄漏 | token 只存 Windows 本机环境变量；server 只绑 127.0.0.1；文档明示不要把 .env 提交/外传 |
| OpenClaw 对 streamable HTTP 兼容性 | server.py 保留 `--stdio` 模式，接不上就按其配置各起 stdio 实例（放弃共享 pending，preview/confirm 需在同会话完成，本来也是同会话） |
| 主服务未启动 | server 启动探活 + 每次调用失败时返回「请先启动 FootballPlatform 服务」 |
| 球员重名/对手名脏数据（尾随空格） | preview 阶段列出全部候选让 agent 向人确认，绝不静默取第一个 |

## 5. 明确不做（non-goals）

- 不做 NL2SQL（查询走结构化工具）
- 不做意图路由（分类是调用方 agent 的职责，MCP 只提供能力）
- 不做流式（工具调用天然一问一答）
- 不改主服务代码（v1 纯外挂；若后续需要聚合端点如「按名字批量录球员」，在主服务加，MCP 跟着调）
- 不做多用户/按 agent 鉴权
