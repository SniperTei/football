"""
报名类工具（管理员代报模式：球员现实中报名，管理员在对话里贴名单）
"""
from typing import Optional

from ..api_client import call, McpApiError
from .resolver import _resolve_players, get_my_team


def _pick_open_notice(notice_id: Optional[int]) -> tuple[Optional[dict], str]:
    """
    定位报名预告：
      notice_id 显式给定 → 直接取（校验存在）
      否则查 open 预告：0 个提示先发预告；多个列出让用户选；恰好 1 个自动用
    返回 (预告dict|None, 错误消息)
    """
    if notice_id is not None:
        try:
            return call("GET", f"/notices/{notice_id}"), ""
        except McpApiError as e:
            return None, f"错误：{e}"

    mine, err = get_my_team()
    if mine is None:
        return None, err
    notices = call("GET", f"/notices/team/{mine['id']}")
    notices = notices["list"] if isinstance(notices, dict) else notices
    open_list = [n for n in notices if n["status"] == "open"]
    if not open_list:
        return None, "错误：当前没有进行中的报名预告，请先用 publish_match_notice 发布预告"
    if len(open_list) > 1:
        lines = ["错误：有多条进行中的报名预告，请指定 notice_id："]
        for n in open_list:
            lines.append(f"  预告 #{n['id']}：{n['match_date'][:10]} vs {n['opponent_name']}")
        return None, "\n".join(lines)
    return open_list[0], ""


def _fmt_signed(signups: list) -> str:
    names = [s.get("player_name") or f"球员#{s['player_id']}" for s in signups]
    return "、".join(names) if names else "（无）"


def register(mcp):
    @mcp.tool()
    def publish_match_notice(
        date: str,
        opponent_name: str,
        deadline: Optional[str] = None,
        venue: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> str:
        (
            "发布比赛报名预告（不建比赛，比赛打完后由 preview_match/confirm_match 录入）。"
            "参数：date=预计比赛日期 YYYY-MM-DD，opponent_name=对手中文名，"
            "deadline=报名截止日期 YYYY-MM-DD（可选，须早于比赛日期），venue/notes 可选。"
            "发布成功后把预告 id 和信息告诉用户，让球员在群里报名。"
        )
        body = {
            "match_date": f"{date}T00:00:00",
            "opponent_name": opponent_name,
        }
        if deadline:
            body["deadline"] = f"{deadline}T23:59:59"
        if venue:
            body["venue"] = venue
        if notes:
            body["notes"] = notes
        try:
            notice = call("POST", "/notices", json=body, auth=True)
        except McpApiError as e:
            return f"错误：发布预告失败：{e}"
        lines = [
            f"已发布报名预告 #{notice['id']}",
            f"比赛：{notice['match_date'][:10]} vs {notice['opponent_name']}",
        ]
        if notice.get("venue"):
            lines.append(f"场地：{notice['venue']}")
        if notice.get("deadline"):
            lines.append(f"报名截止：{notice['deadline'][:10]}")
        lines.append("报名方式：把报名球员名单贴给我（signup_players），或单独说「XX 报名 / XX 不去了」")
        return "\n".join(lines)

    @mcp.tool()
    def signup_players(names: list[str], notice_id: Optional[int] = None) -> str:
        (
            "按姓名批量报名（管理员代报）。names=球员中文名列表，notice_id=预告 id（省略时："
            "恰好 1 条 open 预告自动使用；多条 open 列出让用户选；0 条提示先发预告）。"
            "整批拒绝语义：名单里有任何一个找不到/歧义的名字，本次全部不写入，"
            "错误信息会列出问题姓名，向用户转述修正后重新提交即可。"
            "错别字唯一命中会报名成功但带 fuzzy_warnings 提示，需向用户核对。"
        )
        notice, err = _pick_open_notice(notice_id)
        if notice is None:
            return err
        try:
            result = call("POST", f"/notices/{notice['id']}/signups", json={"names": names}, auth=True)
        except McpApiError as e:
            return f"错误：{e}（本次未写入任何名单）"
        lines = [f"预告 #{notice['id']}（{notice['match_date'][:10]} vs {notice['opponent_name']}）报名成功："
                 f"{'、'.join(result['added'])}"]
        for f in result.get("fuzzy_warnings", []):
            lines.append(f"⚠ 「{f['input']}」非精确匹配，按包含匹配到「{f['matched']}」，请向用户核对是否为错别字")
        lines.append(f"当前已报名（{len(result['signed_up'])} 人）：{_fmt_signed(result['signed_up'])}")
        return "\n".join(lines)

    @mcp.tool()
    def cancel_signup(name: str, notice_id: Optional[int] = None) -> str:
        (
            "取消报名（如「XX 不去了」）。name=球员中文名，notice_id=预告 id（省略时自动定位 open 预告）。"
            "姓名会先按名单解析，找不到/歧义时直接报错不发请求。"
            "取消只是状态翻转，历史保留，之后仍可重新报名。"
        )
        mine, err = get_my_team()
        if mine is None:
            return err
        resolved, missing, ambiguous, _fuzzy, _dup = _resolve_players([{"name": name}], mine["id"])
        if missing:
            return f"错误：未找到球员「{missing[0]}」，请确认姓名"
        if ambiguous:
            return f"错误：「{ambiguous[0]['name']}」匹配到多个球员：{', '.join(ambiguous[0]['candidates'])}，请让用户选择"
        player = resolved[0]

        notice, err = _pick_open_notice(notice_id)
        if notice is None:
            return err
        try:
            result = call("DELETE", f"/notices/{notice['id']}/signups/{player['player_id']}", auth=True)
        except McpApiError as e:
            return f"错误：{e}"
        return (f"已取消 {player['name']} 在预告 #{notice['id']}（{notice['match_date'][:10]} vs "
                f"{notice['opponent_name']}）的报名。\n"
                f"当前已报名（{len(result['signed_up'])} 人）：{_fmt_signed(result['signed_up'])}")

    @mcp.tool()
    def list_signups(notice_id: Optional[int] = None) -> str:
        (
            "查看报名预告的名单。notice_id=预告 id（省略时自动定位 open 预告；"
            "多条 open 会列出让用户选）。返回已报名/已取消名单。"
        )
        notice, err = _pick_open_notice(notice_id)
        if notice is None:
            return err
        signed = [s for s in notice.get("signups", []) if s["status"] == "signed_up"]
        cancelled = [s for s in notice.get("signups", []) if s["status"] == "cancelled"]
        lines = [
            f"预告 #{notice['id']}：{notice['match_date'][:10]} vs {notice['opponent_name']}（{notice['status']}）",
            f"已报名（{len(signed)} 人）：{_fmt_signed(signed)}",
        ]
        if cancelled:
            lines.append(f"已取消（{len(cancelled)} 人）：{_fmt_signed(cancelled)}")
        if notice.get("match_id"):
            lines.append(f"已关联比赛 #{notice['match_id']}")
        return "\n".join(lines)

    @mcp.tool()
    def close_notice(notice_id: int) -> str:
        (
            "关闭报名预告（停止接受报名）。notice_id=预告 id。"
            "关闭后不能再报名，比赛录入时仍可用该预告预填名单。"
        )
        try:
            notice = call("POST", f"/notices/{notice_id}/close", json={}, auth=True)
        except McpApiError as e:
            return f"错误：{e}"
        return f"预告 #{notice['id']}（{notice['match_date'][:10]} vs {notice['opponent_name']}）已关闭"

    @mcp.tool()
    def signup_stats() -> str:
        (
            "查看球队报名可靠性统计：每名球员的报名次数、出场次数、爽约次数、爽约率、报名率，"
            "按爽约率从高到低排序。爽约 = 报名了但没出场（以已关联比赛的出勤记录为准）。"
        )
        mine, err = get_my_team()
        if mine is None:
            return err
        data = call("GET", f"/notices/reliability/{mine['id']}")
        players = data.get("players", [])
        if not players:
            return "还没有报名数据（先 publish_match_notice 发预告并收集报名）"
        linked = [p for p in players if p["linked_signed"] > 0]
        lines = [f"=== 报名可靠性统计（预告共 {data['total_notices']} 条） ==="]
        lines.append(f"{'球员':<8} 报名 出场 爽约 爽约率  报名率")
        for p in players:
            lines.append(
                f"{p['player_name']:<8} {p['signed_up']:>3} {p['played']:>4} {p['no_show']:>4} "
                f"{p['no_show_rate']:>5}% {p['signup_rate']:>5}%"
            )
        if data["total_notices"] > 0 and not linked:
            lines.append("⚠ 还没有预告关联到比赛：录入比赛时给 preview_match 传 notice_id，才有爽约统计")
        return "\n".join(lines)
