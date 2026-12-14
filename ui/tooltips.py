"""Tooltips shared by the selection, build editor, and chat cards."""
from functools import lru_cache
from html import escape
import json
from pathlib import Path
import re

import streamlit as st
from markdown_it import MarkdownIt

from back.move_stats import move_showdown_id
from ui.battle_data import SHOWDOWN_IDS
from ui.item_icons import item_icon_data_url
from ui.move_display import move_display
from ui.pokemon_catalog import DATA_DIR, ITEM_SHOWDOWN_IDS, POKEMON, pokemon_image_url
from ui.pokemon_types import STAT_NAMES
from ui.type_icons import type_badges


@lru_cache(maxsize=1)
def _descriptions():
    data = json.loads((DATA_DIR / "tooltip_descriptions_ja.json").read_text(encoding="utf-8"))
    abilities = {row["name_ja"]: row for row in data["abilities"].values()}
    return {**data, "abilities": {**data["abilities"], **abilities}}


@lru_cache(maxsize=1)
def _level50_stats():
    return json.loads((DATA_DIR / "pokemon_level50_stats.json").read_text(encoding="utf-8"))


def _image(url, size):
    return f'<img width="{size}" height="{size}" src="{escape(url, quote=True)}" alt="">' if url else ""


def _trigger(name, body):
    label = escape(name)
    return (f'<span class="lab-tip"><button class="lab-tip-trigger" type="button" '
            f'aria-label="{label}の詳細">{label}</button>'
            f'<span hidden class="lab-tip-content"><strong>{label}</strong>{body}</span></span>')


def pokemon_content(name, profile):
    values = _level50_stats().get(SHOWDOWN_IDS.get(name))
    art = _image(pokemon_image_url(name, profile["image"]), 72)
    body = art + type_badges(profile["type"]) + '<b>Lv.50 実数値（無補正・無振り）</b>'
    if values:
        body += '<span class="lab-tip-stats">' + ''.join(
            f'<span>{stat}<b>{value}</b></span>' for stat, value in zip((*STAT_NAMES, "合計"), (*values, sum(values)))
        ) + '</span>'
    else:
        body += '能力値未登録'
    return body


def pokemon_tip(name, profile):
    return _trigger(name, pokemon_content(name, profile))


def entity_content(kind, name, *, include_icon=True):
    key = name
    if kind == "moves":
        key = move_showdown_id(name)
    elif kind == "items":
        key = ITEM_SHOWDOWN_IDS.get(name, name)
    row = _descriptions()[kind].get(key)
    if not row:
        return ""
    body = ""
    if kind == "moves":
        move = move_display(name)
        priority = next((tag[3:] for tag in move.tags or [] if re.fullmatch(r"優先度[+-]\d+", tag)), "0")
        body = (type_badges(move.type_name) if include_icon else escape(move.type_name)) + '<span>' + escape("　".join(
            (move.category, *move.details, f"優先度：{priority}")
        )) + '</span>'
    elif kind == "items" and include_icon:
        body = _image(item_icon_data_url(row["name_ja"]), 32)
    return body + '<span>' + escape(row["description_ja"]) + '</span>'


def entity_tip(kind, name):
    body = entity_content(kind, name)
    return _trigger(name, body) if body else escape(name)


@lru_cache(maxsize=1)
def _answer_names():
    kinds = {name: "pokemon" for name in POKEMON}
    for kind in ("moves", "abilities", "items"):
        for row in _descriptions()[kind].values():
            name = row["name_ja"]
            kinds[name] = kind
            kinds[name.translate(str.maketrans("０１２３４５６７８９", "0123456789"))] = kind
    pattern = re.compile("|".join(map(re.escape, sorted(kinds, key=len, reverse=True))))
    return pattern, kinds


def answer_html(answer: str) -> str:
    """Only decorate Markdown text nodes. Keep model HTML inert and links intact."""
    pattern, kinds = _answer_names()

    def decorate(match):
        name = match.group()
        if name == "ゴースト" and match.string[match.end():].startswith(("タイプ", "技", "耐性", "弱点")):
            return name
        if kinds[name] == "pokemon":
            return pokemon_tip(name, POKEMON[name])
        return entity_tip(kinds[name], name)

    parser = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    tokens = parser.parse(answer)
    for block in tokens:
        in_link = False
        for token in block.children or ():
            if token.type == "link_open":
                in_link = True
            elif token.type == "link_close":
                in_link = False
            elif token.type == "text" and not in_link:
                token.content = pattern.sub(decorate, escape(token.content, quote=False))
                token.type = "html_inline"
    return parser.renderer.render(tokens, parser.options, {})


@st.cache_resource(show_spinner=False)
def _component():
    script = Path(__file__).with_name("tooltips.js").read_text(encoding="utf-8")
    return st.components.v2.component("lab_tooltips", html="<span hidden></span>", js=script, isolate_styles=False)


def mount_tooltips():
    _component()(key="lab_tooltips")
