"""Validate each section independently, then validate its dependencies."""
from copy import deepcopy
import re

from langsmith import traceable
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator

from back.candidate_selector import catalog, resistances
from back.entity_references import entity_id, entity_name, reference_errors, REFERENCE
from ui.pokemon_stats import calculate_champions_stats
from ui.pokemon_types import STAT_NAMES

FEATURES = "attack defense speed coverage support recovery consumption restriction caution strategy".split()
THREATS = dict(weakness="弱点", speed="素早さ", physical_wall="物理耐久", special_wall="特殊耐久",
               resistance="耐性", priority="先制技", status="状態異常", ability="特性", setup="起点化")
PARTNERS = dict(coverage="攻撃補完", defense="耐久補完", support="補助", pivot="交代補助",
                speed="素早さ操作", resistance="耐性補完", recovery="回復")


class Checked(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    @field_validator("text", "reason", "drawback", check_fields=False)
    @classmethod
    def prose(cls, value):
        # Normalize only exact, unambiguous Japanese dictionary matches.
        for name in reference_errors(value):
            if name.isascii() or "{" in name:
                continue
            matches = [(kind, code) for kind in ("pokemon", "move", "item", "ability")
                       if (code := entity_id(kind, name)) and entity_name(kind, code) == name]
            if len(matches) == 1:
                value = value.replace(name, "{{" + ":".join(matches[0]) + "}}")
        plain = REFERENCE.sub("", value)
        errors = reference_errors(value)
        if errors:
            raise ValueError("無効な参照を削除: " + str(errors))
        if (not value or len(value) > 500
                or re.search(r"[<>{}\[\]`]|https?:|\d+\s*(?:倍|%|％|ダメージ)|候補外|確定|必ず勝|参加可能|使用可能", plain)):
            raise ValueError("名称・数値・断定表現を確認")
        return value


class Feature(Checked):
    category: str
    text: str
    emphasis: list[str] = Field(default_factory=list, max_length=3)


class Advice(Checked):
    text: str


class Candidate(Checked):
    pokemon_id: str
    badges: list[str] = Field(min_length=1, max_length=3)
    reason: str


class Partner(Candidate):
    covers: str
    basis: list[str]


class Change(Checked):
    field: str
    slot: int | None = None
    value: str | list[int]
    target_ids: list[str] = Field(min_length=1, max_length=3)
    reason: str
    drawback: str


class Revision(Checked):
    needed: bool
    changes: list[Change] = Field(default_factory=list, max_length=8)
    reason: str | None = None

    @field_validator("reason", mode="before")
    @classmethod
    def optional_reason(cls, value):
        if value is None:
            raise ValueError("理由を記入するか省略")
        return value


SCHEMA = dict(features=TypeAdapter(list[Feature]), advice=TypeAdapter(Advice),
              threats=TypeAdapter(list[Candidate]), revision=TypeAdapter(Revision),
              partners=TypeAdapter(list[Partner]))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_points(values):
    return (len(values) == 6 and all(type(x) is int and 0 <= x <= 32 for x in values)
            and sum(values) <= 66)


def build_diff(before, revision, threats, options):
    after = deepcopy(before)
    keys = []
    if not revision.needed:
        require(not revision.changes and revision.reason, "変更不要の理由が必要")
        return after, {}, keys
    require(revision.changes, "変更内容が必要")
    pid = before["showdown_id"]
    for change in revision.changes:
        field, value = change.field, change.value
        require(set(change.target_ids) <= threats, "target_idsは苦手な相手のみ")
        require(field in ("move", "item", "nature", "ability", "sp"), "変更項目が不正")
        key = field + (str(change.slot) if field == "move" else "")
        require(key not in keys, "変更が重複")
        if field == "sp":
            require(isinstance(value, list) and valid_points(value), "SPは各0〜32、計66以内")
            points = dict(zip(STAT_NAMES, value))
            require(points != before.get("stat_points"), "SPが同じ")
            after["stat_points"] = points
        else:
            require(isinstance(value, str) and value in options[field], "候補外の変更")
            name = value if field == "nature" else entity_name(field, value)
            if field == "move":
                require(change.slot and 1 <= change.slot <= len(after.get("moves", [])) <= 4, "技枠が不正")
                require(name != after["moves"][change.slot - 1], "同じ技")
                after["moves"][change.slot - 1] = name
            else:
                require(name != before.get(field), "変更なし")
                after[field] = name
                if field != "nature":
                    after[field + "_id"] = value
        keys.append(key)
    moves = after.get("moves", [])
    ids = [entity_id("move", m) for m in moves]
    require(len(set(ids)) == len(ids) <= 4 and set(ids) <= set(catalog("pokemon_moves").get(pid, [])),
            "習得不可または重複技")
    after["move_ids"] = dict(zip(moves, ids))
    points = after.get("stat_points")
    if after.get("ability") and options["ability"]:
        require(entity_id("ability", after["ability"]) in options["ability"], "特性が対象外")
    if after.get("item"):
        require(after["item"] in catalog("items").get("items", []), "持ち物が未登録")
    if after.get("nature"):
        require(after["nature"] in catalog("natures").get("natures", []), "性格が未登録")
    if points is not None:
        require(valid_points([points.get(k) for k in STAT_NAMES]), "SP未確認")
    delta = {}
    if {"sp", "nature"} & set(keys):
        levels = catalog("pokemon_level50_stats").get(pid)
        require(levels and points is not None and all(k in before.get("actual_stats", {}) for k in STAT_NAMES),
                "能力値の根拠が不足")
        base = [x - y for x, y in zip(levels, (75, 20, 20, 20, 20, 20))]
        stats = calculate_champions_stats(base, points, after.get("nature", ""))
        after["actual_stats"] = stats
        delta = {k: stats[k] - before["actual_stats"][k] for k in STAT_NAMES}
    return after, delta, keys


TYPE_ALIASES = {"こおり":"氷", "ほのお":"炎", "みず":"水", "いわ":"岩", "くさ":"草",
                "でんき":"電気", "はがね":"鋼", "じめん":"地面", "かくとう":"格闘",
                "どく":"毒", "むし":"虫", "ひこう":"飛行", "あく":"悪", "ドラゴン":"竜"}


def check_references(text, build, other=None):
    moves = {entity_id("move", m) for m in build.get("moves", [])}
    allowed = {"move": moves, "pokemon": {build["showdown_id"]},
               "ability": {entity_id("ability", build.get("ability", ""))},
               "item": {entity_id("item", build.get("item", ""))}}
    if other:
        allowed["pokemon"].add(other)
        allowed["move"].update(catalog("pokemon_moves").get(other, []))
    for kind, token in REFERENCE.findall(text):
        require(token in allowed.get(kind, set()), "設定にない参照: " + token)
        if other and kind == "move" and "無効" in text:
            m = catalog("move_names_ja_en").get(token, {})
            defender = other if token in {entity_id("move", n) for n in build.get("moves", [])} else build["showdown_id"]
            require(resistances(defender).get(m.get("type_ja")) == 0, "無効の根拠が不足")


@traceable(name="Validate build analysis")
def validate(raw, before, options):
    good, errors = {}, {}
    basis = []
    for section, adapter in SCHEMA.items():
        try:
            value = adapter.validate_python(raw.get(section), strict=True)
            if section == "features":
                require(1 <= len(value) <= 5 and len({f.text for f in value}) == len(value), "特徴の数・重複")
                for f in value:
                    check_references(f.text, before)
                    require(f.category in FEATURES, "特徴の分類")
                    f.emphasis = [w for w in f.emphasis if w and w in f.text]
            elif section == "advice":
                check_references(value.text, before)
            elif section in ("threats", "partners"):
                require(len({p.pokemon_id for p in value}) == len(value) <= 3, "候補数・重複")
                labels = PARTNERS if section == "partners" else THREATS
                if section == "partners":
                    require("revision" in good, "修正案と一緒に再検証")
                for p in value:
                    info = options[section].get(p.pokemon_id)
                    require(info and set(p.badges) <= labels.keys(), "候補またはバッジが不正")
                    check_references(p.reason, good["after"] if section == "partners" else before, p.pokemon_id)
                    if section == "partners":
                        require(p.basis == basis, f"basisは{basis}を使用")
                        require(p.covers in info["covers"] and (p.covers in p.reason or
                                TYPE_ALIASES.get(p.covers, p.covers) in p.reason), "補完タイプを理由に反映")
            elif section == "revision":
                targets = {p["pokemon_id"] for p in good.get("threats", [])}
                after, delta, basis = build_diff(before, value, targets, options)
                good.update(after=after, delta=delta)
            good[section] = adapter.dump_python(value, exclude_none=True)
        except ValidationError as exc:
            errors[section] = [{"field": list(e["loc"]), "error": e["msg"][:90]}
                               for e in exc.errors(include_input=False)[:4]]
        except ValueError as exc:
            errors[section] = str(exc).splitlines()[0][:100]
    return good, errors
