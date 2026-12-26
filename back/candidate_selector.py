"""Rank local forms without fetching the entire PCBD roster."""
import json
from functools import lru_cache

from langsmith import traceable

from back.entity_references import entity_id
from back.pokemon_metadata import DATA_DIR, pokemon_catalog
from back.type_matchups import defensive_matchups


@lru_cache
def catalog(name):
    try:
        return json.loads((DATA_DIR / (name + ".json")).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def attacks(ids):
    moves = catalog("move_names_ja_en")
    meta = catalog("move_metadata").get("moves", {})
    return {moves[m]["type_ja"] for m in ids if m in moves
            and meta.get(m, {}).get("category") in ("Physical", "Special")}


def resistances(pid):
    return defensive_matchups(pokemon_catalog()[pid]["type_en"]).get("multipliers", {})


def ranked(rows):
    result = {}
    seen = set()
    for score, pid, info in sorted(rows, key=lambda row: -row[0]):
        species = pokemon_catalog()[pid]["metadata_id"]
        if species not in seen and score > 0:
            result[pid] = info
            seen.add(species)
        if len(result) == 10:
            break
    return result


@traceable(name="Select build candidates")
def select_candidates(data):
    forms = pokemon_catalog()
    primary, *others = data["selected"]
    pid = primary["showdown_id"]
    learn = catalog("pokemon_moves")
    levels = catalog("pokemon_level50_stats")
    if pid not in forms or not learn.get(pid):
        return {}
    stats = (data["statistics"].get("results") or [{}])[0].get("categories", {})
    popular = {k: [r.get(key) for r in stats.get(k, [])[:5]] for k, key in
               (("move", "move_id"), ("teammate", "pokemon_id"), ("held_item", "item_id"))}
    used = {forms[p["showdown_id"]]["metadata_id"] for p in data["selected"] if p["showdown_id"] in forms}
    weak = {t for t, x in resistances(pid).items() if x > 1}
    extra = {t for p in others if p.get("showdown_id") in forms
             for t, x in resistances(p["showdown_id"]).items() if x > 1}
    current = [entity_id("move", m) for m in primary.get("moves", [])]
    offense = attacks(current)
    threats, partners = [], []
    for key, form in forms.items():
        if key not in levels or key not in learn or form.get("eligible") is False:
            continue
        chart = resistances(key)
        hits = attacks(learn[key]) & weak
        walls = sorted(t for t in offense if chart.get(t, 1) < 1)
        cover = sorted(t for t in weak | extra if chart.get(t, 1) < 1)
        info = dict(types=form["type_ja"], speed_sp0=levels[key][-1])
        if hits or walls:
            fast = levels[key][-1] > primary.get("actual_stats", {}).get("すばやさ", 999)
            threats.append((len(hits) + len(walls) + fast + len(hits & set(form["type_ja"])),
                            key, dict(info, learnable_hits=sorted(hits), resists=walls)))
        if form["metadata_id"] not in used and cover:
            partners.append((len(cover) + len(weak.intersection(cover)) + (key in popular["teammate"]),
                             key, dict(info, covers=cover)))
    threats = ranked(threats)
    charts = [resistances(k) for k in threats]

    actual = primary.get("actual_stats", {})
    physical = actual.get("こうげき", 0) > actual.get("とくこう", 0)
    preferred = "Physical" if physical else "Special"
    categories = catalog("move_metadata").get("moves", {})

    def score(m):
        types = attacks([m])
        bonus = 3 if actual and categories.get(m, {}).get("category") == preferred else 0
        return bonus + 5 * (m in popular["move"]) + sum(c.get(t, 1) > 1 for c in charts for t in types)

    moves = sorted((m for m in learn[pid] if m not in current), key=score, reverse=True)
    items = [entity_id("item", n) for n in catalog("items").get("items", [])[1:21]]
    items = [i for i in items if i and i not in [p.get("item_id") for p in data["selected"]]]
    items.sort(key=lambda i: i not in popular["held_item"])
    profile = next((p for p in data["profiles"] if p["showdown_id"] == pid), {})
    return dict(threats=threats, partners=ranked(partners), move=moves[:15], item=items[:10],
                nature=catalog("natures").get("natures", [])[1:],
                ability=[i for n in profile.get("abilities", []) if (i := entity_id("ability", n))])
