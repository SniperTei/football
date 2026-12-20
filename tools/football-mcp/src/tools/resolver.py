"""
共享解析工具：我方球队定位、对手匹配、球员名→id 解析
（自 record.py 抽取，供录入/报名类工具复用）
"""
import os
from typing import Optional

from dotenv import load_dotenv

from ..api_client import call

load_dotenv()

MY_TEAM_NAME = os.getenv("MY_TEAM_NAME", "梅州客家队")


def _fmt_team(t: dict) -> str:
    return f"[{t['id']}] {t['name']}"


def get_my_team() -> tuple[Optional[dict], str]:
    """按 MY_TEAM_NAME 查找我方球队；返回 (球队dict|None, 错误消息)"""
    teams_data = call("GET", "/teams", params={"page_count": 200})
    teams = teams_data["list"] if isinstance(teams_data, dict) else teams_data
    mine = [t for t in teams if t["name"] == MY_TEAM_NAME]
    if not mine:
        return None, f"错误：找不到我方球队「{MY_TEAM_NAME}」，请检查 .env 的 MY_TEAM_NAME"
    return mine[0], ""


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
