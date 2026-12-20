"""
录入类工具（两步制：preview_match → confirm_match）
"""
from typing import Optional

from .. import pending
from ..api_client import call, McpApiError
from .resolver import (
    MY_TEAM_NAME,
    _fmt_team,
    _match_opponent,
    _resolve_players,
    get_my_team,
)


def register(mcp):
    @mcp.tool()
    def preview_match(
        date: str,
        opponent_name: str,
        score_for: int,
        score_against: int,
        players: Optional[list[dict]] = None,
        notice_id: Optional[int] = None,
    ) -> str:
        (
            "预览录入一场比赛（不落库）。参数：date=YYYY-MM-DD，opponent_name=对手中文名，"
            "score_for=我方进球，score_against=对方进球，"
            "players=[{name, goals, assists}] 为我方出场球员名单（name 用中文名）——"
            "只出勤没进球的球员也要列进去（goals/assists 省略即为 0），"
            "未列出的球员将不会记出勤。"
            "notice_id=报名预告 id（可选）：传了会把该预告的报名名单自动预填进出场名单，"
            "显式 players 优先于预填；爽约球员应先用 cancel_signup 从预告移除再预览。\n"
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
        mine, team_err = get_my_team()
        if mine is None:
            return team_err
        my_team_id = mine["id"]

        # 报名预告预填（非阻断：获取失败/为空时按显式名单继续）
        prefill_note = None
        prefill_signups = []
        if notice_id is not None:
            try:
                nd = call("GET", f"/notices/{notice_id}")
                prefill_signups = [s for s in nd.get("signups", []) if s["status"] == "signed_up"]
                if not prefill_signups:
                    prefill_note = f"预告 #{notice_id} 没有已报名球员，按显式名单继续"
            except McpApiError as e:
                prefill_note = f"获取预告 #{notice_id} 失败（{e}），按显式名单继续"

        # 对手
        opponent, opp_note = _match_opponent(opponent_name)
        opp_ambiguous = opponent is None and "选择" in opp_note

        # 球员解析
        resolved, missing, ambiguous, fuzzy, duplicated = _resolve_players(players or [], my_team_id)

        # 合并报名预填名单：显式 players 按 player_id 优先（带进球数据的覆盖预填）
        prefilled = []
        if prefill_signups:
            explicit_ids = {p["player_id"] for p in resolved}
            for s in prefill_signups:
                if s["player_id"] in explicit_ids:
                    continue
                prefilled.append({
                    "player_id": s["player_id"],
                    "name": s.get("player_name") or f"球员#{s['player_id']}",
                    "goals": 0,
                    "assists": 0,
                    "exact": True,
                    "prefilled": True,
                })
            resolved = resolved + prefilled

        goals_sum = sum(p["goals"] for p in resolved)
        payload = {
            "my_team": _fmt_team(mine),
            "opponent": _fmt_team(opponent) if opponent else opponent_name,
            "date": date,
            "score_for": score_for,
            "score_against": score_against,
            "players": resolved,
        }
        if notice_id is not None:
            payload["notice_id"] = notice_id

        lines = ["=== 录入预览（尚未落库） ==="]
        lines.append(f"日期：{date}")
        lines.append(f"我方（主队）：{payload['my_team']}")
        lines.append(f"对手（客队）：{payload['opponent']}")
        lines.append(f"比分：{score_for}:{score_against}")
        if notice_id is not None:
            lines.append(f"报名预填来源：预告 #{notice_id}（预填 {len(prefilled)} 人）")
        if payload["players"]:
            played = [p for p in payload["players"] if p["goals"] or p["assists"]]
            attend_only = [p for p in payload["players"] if not (p["goals"] or p["assists"])]
            lines.append(f"最终出勤名单（{len(payload['players'])} 人，以上述名单落库）：")
            for p in payload["players"]:
                mark = "" if p["exact"] else "  ← 非精确匹配，请核对是否你要的球员"
                if p.get("prefilled"):
                    mark += "（报名预填）"
                lines.append(f"  {p['name']} 进球{p['goals']} 助攻{p['assists']}{mark}")
            if attend_only:
                names = "、".join(p["name"] for p in attend_only)
                lines.append(f"  （其中仅出勤：{names}）")
            if goals_sum != score_for:
                lines.append(f"⚠ 球员进球合计（{goals_sum}）≠ 比分（{score_for}），其余为无人认领进球，请确认")
        if prefill_note:
            lines.append(f"⚠ {prefill_note}")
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

        result = (
            f"已录入比赛 #{created['id']}：{created['match_date'][:10]} "
            f"{created['home_team_name']} {created['home_score']}:{created['away_score']} "
            f"{created['away_team_name']}"
        )

        # best-effort 回填预告关联（失败不影响比赛已落库）
        if payload.get("notice_id"):
            try:
                call("POST", f"/notices/{payload['notice_id']}/link",
                     json={"match_id": created["id"]}, auth=True)
                result += f"\n已关联报名预告 #{payload['notice_id']}（可统计爽约）"
            except McpApiError as e:
                result += f"\n⚠ 关联报名预告 #{payload['notice_id']} 失败（{e}），比赛已落库不受影响；可稍后手动补关联"
        return result
