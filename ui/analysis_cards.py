"""Render validated snapshots without fetching data or asking the model again."""
from html import escape
from pathlib import Path
import re

from back.analysis_validator import PARTNERS, THREATS
from back.entity_references import entity_name, localize_entities
from ui.pokemon_catalog import POKEMON, pokemon_image_url
from ui.pokemon_types import STAT_NAMES
from ui.tooltips import answer_html, pokemon_tip, entity_tip
from ui.type_icons import type_badges

STYLE = Path(__file__).with_name("chat_analysis.css").read_text(encoding="utf-8-sig")
ICONS = {
    "attack": "M3 21L20 4M15 4H20V9M4 13L11 20",
    "defense": "M12 2L21 6V12Q20 19 12 22Q4 19 3 12V6Z",
    "speed": "M2 8H15a3 3 0 1 0-3-3M2 12H19a3 3 0 1 1-3 3M3 16H9",
    "coverage": "M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0M16 12a4 4 0 1 1-8 0a4 4 0 1 1 8 0",
    "support": "M12 2Q13 11 22 12Q13 13 12 22Q11 13 2 12Q11 11 12 2Z",
    "recovery": "M9 3H15V9H21V15H15V21H9V15H3V9H9Z",
    "consumption": "M12 2Q-4 21 12 22Q28 21 12 2ZM8 15H16",
    "restriction": "M5 10H19V21H5ZM8 10V6a4 4 0 0 1 8 0V10",
    "caution": "M12 2L23 21H1ZM12 9V14M12 17V18",
    "strategy": "M4 20L20 4M11 4H20V13M4 4L9 9M15 15L20 20",
}


def prose(text, emphasis=()):
    text = localize_entities(text)
    words = [localize_entities(w) for w in emphasis if w]
    if words:
        text = re.sub("|".join(map(re.escape, words)), lambda m: "**" + m.group() + "**", text)
    return answer_html(text)


def candidate(row, labels):
    name = entity_name("pokemon", row["pokemon_id"])
    profile = POKEMON[name]
    image = escape(pokemon_image_url(name, profile["image"]))
    badges = "".join(f'<span class="ba-tag">{labels[b]}</span>' for b in row["badges"])
    return (f'<div class="ba-box ba-choice"><img width="64" alt="" src="{image}"><div>'
            f'<strong>{pokemon_tip(name, profile)}</strong> {type_badges(profile["type"])}'
            f'<div>{badges}</div>{prose(row["reason"])}</div></div>')


def difference(old, new, kind=None):
    def show(v):
        if v is None:
            return "—"
        return entity_tip(kind, v) if kind else escape(str(v))
    if old == new:
        return show(old)
    return f'<del>{show(old)}</del> → <ins>{show(new)}</ins>'


def comparison(a):
    rev = a["revision"]
    if not rev["needed"]:
        return '<div class="ba-box">現在の型を維持' + prose(rev["reason"]) + '</div>'
    old, new = a["before"], a["after"]
    lines = [f'<div class="ba-box"><strong>{escape(old["name"])}　現在の設定と変更案</strong>']
    for field, label, kind in (("nature","性格",None), ("ability","特性","abilities"), ("item","持ち物","items")):
        lines.append(f'<div class="ba-row">{label}<div>{difference(old.get(field),new.get(field),kind)}</div></div>')
    for i, (x,y) in enumerate(zip(old.get("moves", []), new.get("moves", [])), 1):
        lines.append(f'<div class="ba-row">技{i}<div>{difference(x,y,"moves")}</div></div>')
    lines.append('<div class="ba-row">能力<span>SP</span><span>Lv.50 実数値</span></div>')
    for key in STAT_NAMES:
        sp = difference(old.get("stat_points", {}).get(key), new.get("stat_points", {}).get(key))
        stats = difference(old.get("actual_stats", {}).get(key), new.get("actual_stats", {}).get(key))
        d = int(a["delta"].get(key, 0))
        if d:
            stats += f' <b class="{"gain" if d > 0 else "loss"}">{d:+}</b>'
        lines.append(f'<div class="ba-row">{key}<span>{sp}</span><span>{stats}</span></div>')
    lines.append("</div>")
    for c in rev["changes"]:
        label = dict(nature="性格", ability="特性", item="持ち物", move="技", sp="SP")[c["field"]]
        targets = "・".join(entity_name("pokemon", t) for t in c["target_ids"])
        lines.append(prose(f'**{label}{int(c.get("slot",0)) or ""}**　{targets}対策'))
        lines.append(prose(c["reason"]) + prose("注意点　" + c["drawback"]))
    return "".join(lines)


def analysis_html(a, fallback):
    if not isinstance(a, dict) or a.get("schema_version") != 1 or a.get("type") != "build_analysis":
        return answer_html(fallback)
    try:
        html = [f'<style>{STYLE}</style><div class="build-analysis">']
        if a.get("features"):
            html.append("<h4>この型の特徴</h4>")
            for f in a["features"]:
                path = ICONS[f["category"]]
                html.append(f'<div class="ba-box ba-feature"><svg viewBox="0 0 24 24" aria-hidden="true">'
                            f'<path d="{path}"/></svg><div>{prose(f["text"], f.get("emphasis"))}</div></div>')
        if a.get("advice"):
            html.append('<h4>アドバイス</h4><div class="ba-box ba-advice">' + prose(a["advice"]["text"]) + '</div>')
        if a.get("threats"):
            html.append("<h4>苦手なポケモン</h4>")
            html.extend(candidate(row, THREATS) for row in a["threats"])
        if a.get("revision"):
            html.append("<h4>型の修正案</h4>" + comparison(a))
        if a.get("partners"):
            basis = "修正後の型" if a["revision"]["needed"] else "現在の型"
            html.append(f"<h4>おすすめの味方ポケモン</h4><small>{basis}を補う候補</small>")
            html.extend(candidate(row, PARTNERS) for row in a["partners"])
        if a.get("partners") or a.get("threats"):
            html.append("<small>現行ルールでの参加可否は未確認です。</small>")
        if a.get("missing"):
            html.append("<small>検証できなかった項目は省略しました。</small>")
        return "".join(html) + "</div>"
    except (TypeError, ValueError, KeyError, AttributeError, IndexError):
        return answer_html(fallback)
