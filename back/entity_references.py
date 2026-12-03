"""Validate typed chat references and display their Japanese dictionary names."""

from functools import lru_cache
import json
from pathlib import Path
import re
from unicodedata import normalize

from back.type_matchups import TYPE_NAMES


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
ENTITY_PROMPT = (
    "ユーザーに見せる文章・見出し・表の中のポケモン名・技名・特性名・持ち物名は、"
    "必ずShowdown IDの参照記号で返してください。"
    "ポケモンは {{pokemon:garchomp}}、技は {{move:shadowsneak}}、特性は {{ability:disguise}}、持ち物は {{item:lifeorb}} の形式です。"
    "日本語名・英語名・英語をカタカナにした名前を自分で書かず、説明文中の名前にも参照記号を使ってください。"
    "IDは英小文字と数字のみで、参照記号の途中に改行を入れないでください。"
    "ID専用のJSONフィールドやツール引数には参照記号を付けず、通常のIDを返してください。"
    "ポケモンは渡された対象ID一覧から正確なフォームを選び、対象外の個体を候補に含めないでください。"
    "種族の登場と特定レギュレーションへの参加可否は別です。ルールの根拠がなければ参加可能と断定しないでください。"
    "質問に出た名称の対応表がある場合は、そのIDを必ず使い、名前から別のIDを推測しないでください。"
    "名称はアプリが辞書で置き換えます。未確認の効果や採用率、出典を作らないでください。"
)
KINDS = {"pokemon": "ポケモン名未登録", "move": "技名未登録", "ability": "特性名未登録", "item": "持ち物名未登録"}
REFERENCE = re.compile(r"\{\{([a-z_]+):([^{}]*)\}\}", re.IGNORECASE)
PROTECTED = re.compile(
    r"\x60{3}[\s\S]*?(?:\x60{3}|\Z)|https?://[^\s<>\]\)]+|\x60[^\x60]*\x60",
    re.IGNORECASE,
)


def _key(value: str) -> str:
    return normalize("NFKC", value).strip().casefold()


def _id(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _key(value))


def _read(filename: str) -> dict:
    try:
        with (DATA_DIR / filename).open(encoding="utf-8-sig") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def _catalogs() -> tuple[dict, dict]:
    catalogs = {kind: {} for kind in KINDS}
    aliases = {kind: {} for kind in KINDS}
    forms = _read("pcbd_forms.json")
    for pokemon_id, row in _read("pokemon_champions_names_all_forms.json").items():
        catalogs["pokemon"][pokemon_id] = row["name_ja"]
        for name in (pokemon_id, row["name_ja"], row["name_en"]):
            aliases["pokemon"][_key(name)] = pokemon_id
        if saved_name := forms.get(pokemon_id, {}).get("saved_name"):
            aliases["pokemon"].setdefault(_key(saved_name), pokemon_id)
    for move_id, row in _read("move_names_ja_en.json").items():
        if isinstance(row, dict) and isinstance(row.get("name_ja"), str) and row["name_ja"]:
            catalogs["move"][move_id] = row["name_ja"]
            for name in (move_id, row["name_ja"], row.get("name_en")):
                if isinstance(name, str) and name:
                    aliases["move"][_key(name)] = move_id
    for english, japanese in _read("pcbd_ability_names_ja.json").items():
        if isinstance(japanese, str) and japanese:
            ability_id = _id(english)
            catalogs["ability"][ability_id] = japanese
            for name in (english, japanese, ability_id):
                aliases["ability"][_key(name)] = ability_id
    for japanese, item_id in _read("item_showdown_ids.json").items():
        if isinstance(item_id, str) and item_id:
            catalogs["item"][item_id] = japanese
            for name in (japanese, item_id):
                aliases["item"][_key(name)] = item_id
    return catalogs, aliases


def entity_id(kind: str, value: str) -> str | None:
    catalogs, aliases = _catalogs()
    known = aliases.get(kind, {}).get(_key(value))
    normalized = _id(value)
    if kind == "pokemon" and not value.isascii():
        return known
    return known or (normalized if normalized in catalogs.get(kind, {}) else None)


def entity_name(kind: str, showdown_id: str) -> str:
    if kind == "showdown_id":  # Older references used the field name as their kind.
        kind = "pokemon"
    if not re.fullmatch(r"[a-z0-9]+", showdown_id):
        return KINDS.get(kind, "名称未登録")
    return _catalogs()[0].get(kind, {}).get(showdown_id) or KINDS.get(kind, "名称未登録")


@lru_cache(maxsize=1)
def pokemon_roster_prompt() -> str:
    return "チャンピオンズの相談で使えるフォームID一覧: " + ", ".join(sorted(_catalogs()[0]["pokemon"]))


def _name_pattern(names) -> re.Pattern:
    # Japanese particles attach directly to names. Only Latin spellings need word boundaries.
    patterns = []
    for name in sorted(names, key=lambda value: (-len(value), value)):
        prefix = r"(?<![a-z0-9_])" if name[0].isascii() and name[0].isalnum() else ""
        suffix = r"(?![a-z0-9_])" if name[-1].isascii() and name[-1].isalnum() else ""
        patterns.append(prefix + re.escape(name) + suffix)
    return re.compile("|".join(patterns) or r"(?!)", re.IGNORECASE)


@lru_cache(maxsize=1)
def _chat_names() -> tuple[re.Pattern, set[str]]:
    catalogs, aliases = _catalogs()
    # Match longest across kinds: e.g. the move ゴーストダイブ contains ゴースト.
    vocabulary = set().union(*(entries.keys() for entries in aliases.values()))
    base_names = {name.split("（")[0] for name in catalogs["pokemon"].values()}
    unavailable = set()
    for english, japanese in _read("pokemon_species_names.json").items():
        hiragana = "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in japanese)
        names = {_key(value) for value in (english, japanese, hiragana)}
        vocabulary.update(names)
        if base_names and japanese not in base_names:
            unavailable.update(names)
    return _name_pattern(vocabulary), unavailable


def unavailable_species(text: str) -> list[str]:
    pattern, unavailable = _chat_names()
    names = []
    for match in pattern.finditer(normalize("NFKC", text)):
        name = _key(match.group())
        if name in unavailable and not _type_word(match):
            names.append(match.group())
    return names


def _type_word(match: re.Match) -> bool:
    # ゴースト also names a species (Haunter). Type descriptions are common in advice.
    if match.group() not in {"ゴースト", "ごーすと"}:
        return False
    before, after = match.string[:match.start()], match.string[match.end():]
    if re.match(r"(?:タイプ|技|耐性|弱点|に対して|に弱|に強|[（(]?\d+倍)", after):
        return True
    return any(before.endswith(t + sep) or after.startswith(sep + t)
               for t in TYPE_NAMES.values() for sep in ("・", "/", "／"))


def reference_errors(text: str) -> list[str]:
    """Inspect the complete model draft, including table cells and code spans."""
    errors = []
    catalogs, _ = _catalogs()
    pattern, unavailable = _chat_names()
    if not catalogs["pokemon"] or not unavailable:
        return ["ポケモン名の照合用辞書を読み込めませんでした"]

    def check(match):
        kind, value = match.groups()
        if value not in catalogs.get(kind, {}):
            errors.append(match.group())
        return " "

    plain = normalize("NFKC", REFERENCE.sub(check, text))
    if "{{" in plain or "}}" in plain:
        errors.append("参照記号の形式")
    plain = re.sub(r"https?://[^\s<>\])]+", " ", plain)
    errors.extend(match.group() for match in pattern.finditer(plain) if not _type_word(match))
    errors.extend(match.group() for match in _alias_pattern()[0].finditer(plain))
    return list(dict.fromkeys(errors))[:12]


def mentioned_entities(question: str) -> list[dict]:
    from back.move_stats import move_stats

    references = {}
    question = normalize("NFKC", question)
    matches = [
        match for pattern in (_chat_names()[0], _alias_pattern()[0])
        for match in pattern.finditer(question)
    ]
    for match in sorted(matches, key=lambda item: item.start()):
        for kind in KINDS:
            showdown_id = entity_id(kind, match.group())
            if showdown_id is None or (kind, showdown_id) in references:
                continue
            entry = {
                "kind": kind, "id": showdown_id, "name_ja": entity_name(kind, showdown_id),
                "reference": "{{" + kind + ":" + showdown_id + "}}",
            }
            if kind == "move":
                entry["move_stats"] = move_stats(showdown_id)
            references[kind, showdown_id] = entry
            if len(references) == 20:
                return list(references.values())
    return list(references.values())


@lru_cache(maxsize=1)
def _alias_pattern() -> tuple[re.Pattern, dict]:
    catalogs, aliases = _catalogs()
    names = {}
    for kind, entries in aliases.items():
        for name, showdown_id in entries.items():
            if name.isascii() and re.search(r"[a-z]", name):
                names.setdefault(name, entity_name(kind, showdown_id))
    patterns = [re.escape(name) for name in sorted(names, key=len, reverse=True)]
    # The item dictionary contains IDs, so also accept spaced English spellings.
    for item_id in catalogs["item"]:
        patterns.append(r"[\s'’-]*".join(re.escape(char) for char in item_id))
    return re.compile(r"(?<![a-z0-9_])(?:" + "|".join(patterns) + r")(?![a-z0-9_])", re.IGNORECASE), names


def _localize_plain(text: str) -> str:
    pattern, names = _alias_pattern()

    def replace(match):
        value = match.group()
        known = names.get(_key(value))
        if known:
            return known
        item_id = entity_id("item", value)
        return entity_name("item", item_id) if item_id else value

    return pattern.sub(replace, text)


def _resolve_references(text: str) -> str:
    return REFERENCE.sub(lambda match: entity_name(match[1].lower(), match[2].strip()), text)


def localize_entities(text: str) -> str:
    text = _resolve_references(text)
    text = re.sub(r"\{\{[^\n]*$", "名称を確認できませんでした", text)
    parts = []
    start = 0
    for match in PROTECTED.finditer(text):
        parts.extend((_localize_plain(text[start:match.start()]), match.group()))
        start = match.end()
    parts.append(_localize_plain(text[start:]))
    return "".join(parts)


class EntityTextStream:
    """Buffer a line so split reference markers never appear on screen."""

    def __init__(self, emit):
        self.emit = emit
        self.buffer = ""
        self.parts = []
        self.received = False
        self.fenced = False

    def _write(self, text: str) -> None:
        fence = text.lstrip().startswith("\x60\x60\x60")
        rendered = _resolve_references(text) if self.fenced or fence else localize_entities(text)
        if fence and text.count("\x60\x60\x60") % 2:
            self.fenced = not self.fenced
        self.parts.append(rendered)
        self.emit(rendered)

    def feed(self, chunk: str) -> None:
        self.received = True
        self.buffer += chunk
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            self._write(line + "\n")

    def finish(self, fallback: str = "") -> str:
        if not self.received and fallback:
            self.feed(fallback)
        if self.buffer:
            self._write(self.buffer)
            self.buffer = ""
        return "".join(self.parts)
