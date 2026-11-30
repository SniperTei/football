"""
只读查询类工具
"""
from typing import Optional

from ..api_client import call


def _fmt_team(t: dict) -> str:
    return f"[{t['id']}] {t['name']}"


def register(mcp):
    @mcp.tool()
    def list_teams(keyword: Optional[str] = None) -> str:
        """列出球队（可按关键词搜索）。返回格式：[id] 名称。球队 id 是其他工具的参数锚点。"""
        data = call("GET", "/teams", params={"page_count": 200})
        teams = data["list"] if isinstance(data, dict) else data
        if keyword:
            teams = [t for t in teams if keyword.lower() in str(t["name"]).lower()]
        if not teams:
            return f"没有找到匹配「{keyword}」的球队"
        return "\n".join(f"{_fmt_team(t)}" for t in teams)

    @mcp.tool()
    def search_players(team_id: Optional[int] = None, keyword: Optional[str] = None) -> str:
        """查询球员（可按球队 id 过滤、按姓名关键词搜索）。返回 [id] 姓名 位置 号码 所属球队。"""
        if team_id:
            data = call("GET", f"/players/team/{team_id}")
            players = data["list"] if isinstance(data, dict) else data
            if keyword:
                players = [p for p in players if keyword in str(p["name"])]
        elif keyword:
            data = call("GET", f"/players/search/{keyword}")
            players = data["list"] if isinstance(data, dict) else data
        else:
            return "请至少提供 team_id 或 keyword 之一"
        if not players:
            return "没有找到匹配的球员"
        lines = []
        for p in players:
            num = p.get("jersey_number") or p.get("number") or "-"
            pos = p.get("position") or "-"
            team = p.get("team_name") or p.get("team_id") or "-"
            lines.append(f"[{p['id']}] {p['name']} {pos} {num}号 {team}")
        return "\n".join(lines)

    @mcp.tool()
    def recent_matches(team_id: int, limit: int = 10) -> str:
        """查询某球队最近的比赛（含比分与日期）。"""
        data = call("GET", f"/matches/team/{team_id}", params={"page_count": 100})
        matches = (data["list"] if isinstance(data, dict) else data) or []
        if not matches:
            return "该球队暂无比赛记录"
        lines = []
        for m in matches[:limit]:
            lines.append(
                f"[{m['id']}] {m['match_date'][:10]} {m['home_team_name']} "
                f"{m['home_score'] if m['home_score'] is not None else '?'}:"
                f"{m['away_score'] if m['away_score'] is not None else '?'} {m['away_team_name']}"
                f"（{m.get('match_type', '')}）"
            )
        return "\n".join(lines)

    @mcp.tool()
    def top_scorers(team_id: Optional[int] = None, year: Optional[int] = None) -> str:
        """射手榜（进球排名）。可选按球队 id、年份过滤。"""
        params = {}
        if team_id:
            params["team_id"] = team_id
        if year:
            params["year"] = year
        data = call("GET", "/stats/goals", params=params or None)
        rows = (data["list"] if isinstance(data, dict) else data) or []
        if not rows:
            return "没有统计数据"
        lines = [
            f"{r['rank']}. {r['player_name']}（{r.get('team_name', '')}） 进球{r['total_goals']} 助攻{r.get('total_assists', 0)} 出场{r.get('played_matches', '?')}"
            for r in rows[:15]
        ]
        return "\n".join(lines)

    @mcp.tool()
    def top_assists(team_id: Optional[int] = None, year: Optional[int] = None) -> str:
        """助攻榜（助攻排名）。可选按球队 id、年份过滤。"""
        params = {}
        if team_id:
            params["team_id"] = team_id
        if year:
            params["year"] = year
        data = call("GET", "/stats/assists", params=params or None)
        rows = (data["list"] if isinstance(data, dict) else data) or []
        if not rows:
            return "没有统计数据"
        lines = [
            f"{r['rank']}. {r['player_name']}（{r.get('team_name', '')}） 助攻{r['total_assists']} 进球{r.get('total_goals', 0)} 出场{r.get('played_matches', '?')}"
            for r in rows[:15]
        ]
        return "\n".join(lines)

    @mcp.tool()
    def team_stats(team_id: int) -> str:
        """球队整体统计：总场次/胜平负/胜率/进失球/近期战绩（最近5场）。"""
        d = call("GET", f"/stats/team/{team_id}/stats")
        if d["total_matches"] == 0:
            return "该球队暂无已完成的比赛"
        form = " ".join(x["result"] for x in d.get("recent_form", []))
        return (
            f"总场次{d['total_matches']} 胜{d['wins']} 平{d['draws']} 负{d['losses']} "
            f"胜率{d['win_rate']}% 进球{d['goals_for']} 失球{d['goals_against']} "
            f"净胜{d['goal_difference']} 零封{d['clean_sheets']}\n"
            f"最近：{form or '无'}"
        )

    @mcp.tool()
    def head_to_head(team_id: int, opponent_name: str) -> str:
        """查询我方与某对手的历史对战记录。opponent_name 用球队中文名。"""
        teams_data = call("GET", "/teams", params={"page_count": 200})
        teams = teams_data["list"] if isinstance(teams_data, dict) else teams_data
        hits = [t for t in teams if t["name"] == opponent_name]
        if not hits:
            hits = [t for t in teams if opponent_name in str(t["name"])]
        if not hits:
            return f"没有找到对手「{opponent_name}」，请先用 list_teams 确认队名"
        if len(hits) > 1:
            cands = ", ".join(_fmt_team(t) for t in hits)
            return f"「{opponent_name}」匹配到多个球队，请确认：{cands}"
        oid = hits[0]["id"]
        if oid == team_id:
            return "对手不能是本队自己"
        d = call("GET", f"/stats/team/{team_id}/head-to-head/{oid}")
        if d["total_matches"] == 0:
            return f"与「{opponent_name}」暂无交锋记录"
        lines = [f"共交锋{d['total_matches']}次：我方胜{d['team_wins']} 平{d['team_draws']} 负{d['team_losses']}，"
                 f"进{d['team_goals_for']}球 失{d['team_goals_against']}球"]
        for m in d.get("recent_matches", [])[:5]:
            lines.append(f"  {m['date'][:10]} {m['result']} {m['score']}（{m['venue']}）")
        return "\n".join(lines)
