"""
录入类工具（两步制：preview_match → confirm_match）
"""
import os
from typing import Optional

from dotenv import load_dotenv

from .. import pending
from ..api_client import call, McpApiError

load_dotenv()

MY_TEAM_NAME = os.getenv("MY_TEAM_NAME", "梅州客家队")


def _fmt_team(t: dict) -> str:
    return f"[{t['id']}] {t['name']}"


def _match_opponent(name: str) -> tuple[Optional[dict], str]:
    """按名精确→包含匹配对手；返回 (球队dict|None, 提示消息)"""
    teams_data = call("GET", "/teams", params={"page_count": 200})
    teams = teams_data["list"] if isinstance(teams_data, dict) else teams_data
    hits = [t for t in teams if str(t["name"]).strip() == name.strip()]
    if not hits:
        hits = [t for t in teams if name in str(t["name"])]
    if not hits:
        return None, f"对手「{name}」不存在，确认落库后将自动创建该球队"
    if len(hits) > 1:
        cands = ", ".join(_fmt_team(t) for t in hits)
        return None, f"对手「{name}」匹配到多个球队，请让用户选择：{cands}"
    return hits[0], ""


def _resolve_players(player_specs: list, my_team_id: int) -> tuple[list, list, list, list, list]:
    """
    球员名→id 解析。
    返回 (resolved, missing, ambiguous, fuzzy, duplicated)：
      resolved: [{player_id, name, goals, assists, exact}]  exact=False 表示靠包含匹配（可能是错别字）
      missing:  [名字]
      ambiguous: [{name, candidates: [id+name]}]
      fuzzy:    [{input, matched}]  非精确匹配的输入→实际球员，供预览提示确认
      duplicated: [{input, matched}]  多个输入解析到同一球员（重复出场）
    """
    data = call("GET", f"/players/team/{my_team_id}")
    players = data["list"] if isinstance(data, dict) else data
    resolved, missing, ambiguous, fuzzy, duplicated = [], [], [], [], []
    seen_ids = set()
    for spec in player_specs:
        name = str(spec["name"]).strip()
        hits = [p for p in players if str(p["name"]).strip() == name]
        exact = True
        if not hits:
            exact = False
            hits = [p for p in players if name in str(p["name"])]
        if len(hits) == 1:
            if hits[0]["id"] in seen_ids:
                duplicated.append({"input": name, "matched": f"[{hits[0]['id']}] {hits[0]['name']}"})
                continue
            seen_ids.add(hits[0]["id"])
            if not exact:
                fuzzy.append({"input": name, "matched": f"[{hits[0]['id']}] {hits[0]['name']}"})
            resolved.append({
                "player_id": hits[0]["id"],
                "name": hits[0]["name"],
                "goals": spec.get("goals", 0),
                "assists": spec.get("assists", 0),
                "exact": exact,
            })
        elif len(hits) > 1:
            ambiguous.append({
                "name": name,
                "candidates": [f"[{p['id']}] {p['name']}" for p in hits],
            })
        else:
            missing.append(name)
    return resolved, missing, ambiguous, fuzzy, duplicated


def register(mcp):
    @mcp.tool()
    def preview_match(
        date: str,
        opponent_name: str,
        score_for: int,
        score_against: int,
        players: Optional[list[dict]] = None,
    ) -> str:
        (
            "预览录入一场比赛（不落库）。参数：date=YYYY-MM-DD，opponent_name=对手中文名，"
            "score_for=我方进球，score_against=对方进球，"
            "players=[{name, goals, assists}] 为我方出场球员名单（name 用中文名）——"
            "只出勤没进球的球员也要列进去（goals/assists 省略即为 0），"
            "未列出的球员将不会记出勤。\n"
            "返回待写数据预览（含最终出勤名单及每人进球/助攻）和 pending_id；"
            "若球员名/对手名有问题会在 missing/ambiguous/fuzzy 中列出，"
            "需先向用户澄清后重新预览；必须把预览全文（尤其出勤名单）展示给用户并得到明确同意后，"
            "才能调用 confirm_match(pending_id) 落库。"
        )
        # 数据合理性校验：比分/进球/助攻必须是非负整数
        errors = []
        for label, v in (("score_for", score_for), ("score_against", score_against)):
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                errors.append(f"比分参数 {label}={v} 不合理（须为非负整数）")
        for spec in players or []:
            pname = str(spec.get("name", "")).strip()
            for k in ("goals", "assists"):
                v = spec.get(k)
                if v is None:
                    continue
                if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                    errors.append(f"球员「{pname}」的 {k}={v} 不合理（须为非负整数）")
        if errors:
            return "错误：比赛数据不合理，本次未生成 pending_id，请修正后重新 preview_match：\n" + "\n".join(
                f"- {e}" for e in errors
            )
        # 我方球队
        teams_data = call("GET", "/teams", params={"page_count": 200})
        teams = teams_data["list"] if isinstance(teams_data, dict) else teams_data
        mine = [t for t in teams if t["name"] == MY_TEAM_NAME]
        if not mine:
            return f"错误：找不到我方球队「{MY_TEAM_NAME}」，请检查 .env 的 MY_TEAM_NAME"
        my_team_id = mine[0]["id"]

        # 对手
        opponent, opp_note = _match_opponent(opponent_name)
        opp_ambiguous = opponent is None and "选择" in opp_note

        # 球员解析
        resolved, missing, ambiguous, fuzzy, duplicated = _resolve_players(players or [], my_team_id)

        goals_sum = sum(p["goals"] for p in resolved)
        payload = {
            "my_team": _fmt_team(mine[0]),
            "opponent": _fmt_team(opponent) if opponent else opponent_name,
            "date": date,
            "score_for": score_for,
            "score_against": score_against,
            "players": resolved,
        }

        lines = ["=== 录入预览（尚未落库） ==="]
        lines.append(f"日期：{date}")
        lines.append(f"我方（主队）：{payload['my_team']}")
        lines.append(f"对手（客队）：{payload['opponent']}")
        lines.append(f"比分：{score_for}:{score_against}")
        if payload["players"]:
            played = [p for p in payload["players"] if p["goals"] or p["assists"]]
            attend_only = [p for p in payload["players"] if not (p["goals"] or p["assists"])]
            lines.append(f"最终出勤名单（{len(payload['players'])} 人，以上述名单落库）：")
            for p in payload["players"]:
                mark = "" if p["exact"] else "  ← 非精确匹配，请核对是否你要的球员"
                lines.append(f"  {p['name']} 进球{p['goals']} 助攻{p['assists']}{mark}")
            if attend_only:
                names = "、".join(p["name"] for p in attend_only)
                lines.append(f"  （其中仅出勤：{names}）")
            if goals_sum != score_for:
                lines.append(f"⚠ 球员进球合计（{goals_sum}）≠ 比分（{score_for}），其余为无人认领进球，请确认")
        if opp_note:
            lines.append(f"⚠ {opp_note}")
        if fuzzy:
            for f in fuzzy:
                lines.append(f"⚠ 「{f['input']}」不是精确匹配，按包含匹配到 {f['matched']}，若为错别字请用正确姓名重新预览")
        if missing:
            lines.append(f"✘ 未找到球员：{('、'.join(missing))}，请确认姓名后重新预览")
        if duplicated:
            for d in duplicated:
                lines.append(f"✘ 「{d['input']}」与已列球员重复（都解析到 {d['matched']}），同一球员只列一次，请修正后重新预览")
        if ambiguous:
            for a in ambiguous:
                lines.append(f"✘ 「{a['name']}」匹配到多个：{', '.join(a['candidates'])}，请让用户选择后重新预览")

        if missing or ambiguous or opp_ambiguous or duplicated:
            lines.append("存在未解决问题，本次未生成 pending_id，澄清后请重新调用 preview_match")
            return "\n".join(lines)

        pid = pending.put(payload)
        lines.append(f"pending_id：{pid}（10 分钟内有效）")
        lines.append("请把以上预览展示给用户确认；用户同意后调用 confirm_match 落库。")
        return "\n".join(lines)

    @mcp.tool()
    def confirm_match(pending_id: str) -> str:
        (
            "确认落库预览过的比赛。pending_id 来自 preview_match 的返回，过期需重新预览。\n"
            "调用前提：已经把 preview_match 的完整预览（日期/比分/最终出勤名单及进球助攻）展示给用户，"
            "且用户明确表示确认。用户对任何球员名或数字有异议时，禁止调用本工具，"
            "应修正后重新 preview_match。"
        )
        payload = pending.take(pending_id)
        if payload is None:
            return f"pending_id「{pending_id}」不存在或已过期，请重新 preview_match"

        # 后端 POST /matches 支持按 away_team_name 自动查找/创建对手球队，
        # 这里直接传名字即可，无需手动建队
        opp_name = payload["opponent"].split("] ", 1)[-1]

        body = {
            "away_team_name": opp_name,
            "match_type": "friendly",
            "match_date": f"{payload['date']}T00:00:00",
            "home_score": payload["score_for"],
            "away_score": payload["score_against"],
            "venue": "",
            "player_stats": [
                {
                    "player_id": p["player_id"],
                    "played": True,
                    "goals": p["goals"],
                    "assists": p["assists"],
                }
                for p in payload["players"]
            ],
        }
        try:
            created = call("POST", "/matches", json=body, auth=True)
        except McpApiError as e:
            return f"落库失败：{e}（预览已失效，解决问题后请重新 preview_match）"
        return (
            f"已录入比赛 #{created['id']}：{created['match_date'][:10]} "
            f"{created['home_team_name']} {created['home_score']}:{created['away_score']} "
            f"{created['away_team_name']}"
        )
