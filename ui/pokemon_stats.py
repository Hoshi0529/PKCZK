from collections.abc import Mapping

from ui.pokemon_types import STAT_NAMES, StatName


NATURE_MODIFIERS: dict[str, tuple[StatName, StatName]] = {
    "さみしがり": ("こうげき", "ぼうぎょ"),
    "いじっぱり": ("こうげき", "とくこう"),
    "やんちゃ": ("こうげき", "とくぼう"),
    "ゆうかん": ("こうげき", "すばやさ"),
    "のうてんき": ("ぼうぎょ", "とくぼう"),
    "のんき": ("ぼうぎょ", "すばやさ"),
    "ようき": ("すばやさ", "とくこう"),
    "ひかえめ": ("とくこう", "こうげき"),
    "おっとり": ("とくこう", "ぼうぎょ"),
    "うっかりや": ("とくこう", "とくぼう"),
    "れいせい": ("とくこう", "すばやさ"),
    "おくびょう": ("すばやさ", "こうげき"),
    "ずぶとい": ("ぼうぎょ", "こうげき"),
    "しんちょう": ("とくぼう", "とくこう"),
    "わんぱく": ("ぼうぎょ", "とくこう"),
    "おだやか": ("とくぼう", "こうげき"),
    "おとなしい": ("とくぼう", "ぼうぎょ"),
    "なまいき": ("とくぼう", "すばやさ"),
    "むじゃき": ("すばやさ", "とくぼう"),
    "せっかち": ("すばやさ", "ぼうぎょ"),
}


def metadata_stats(metadata: dict[str, object] | None, fallback: list[int]) -> list[int]:
    if not metadata:
        return fallback
    keys = ("hp", "atk", "def", "spa", "spd", "spe")
    values = [metadata.get(key) for key in keys]
    if not all(isinstance(value, (int, float)) for value in values):
        return fallback

    # PCBD metadata stores level-50 stats with max-equivalent IVs and zero SP,
    # while this screen displays species base stats and calculates actual stats
    # separately. Undo the level-50 offsets before using metadata as base stats.
    level_50_offsets = (75, 20, 20, 20, 20, 20)
    return [int(value) - offset for value, offset in zip(values, level_50_offsets)]


def calculate_champions_stats(
    base_stats: list[int], stat_points: Mapping[StatName, int], nature: str
) -> dict[StatName, int]:
    """Calculate level-50 Champions stats with max-equivalent IVs fixed."""
    modifier = NATURE_MODIFIERS.get(nature)
    raised_stat = modifier[0] if modifier else None
    lowered_stat = modifier[1] if modifier else None
    actual_stats: dict[StatName, int] = {}
    for stat_name, base_value in zip(STAT_NAMES, base_stats):
        points = stat_points.get(stat_name, 0)
        # At level 50, fixed max-equivalent IVs simplify to base + 75 + SP.
        if stat_name == "HP":
            actual_stats[stat_name] = base_value + 75 + points
            continue

        # Other stats simplify to base + 20 + SP before the nature modifier.
        neutral_value = base_value + 20 + points
        if stat_name == raised_stat:
            actual_stats[stat_name] = neutral_value * 11 // 10
        elif stat_name == lowered_stat:
            actual_stats[stat_name] = neutral_value * 9 // 10
        else:
            actual_stats[stat_name] = neutral_value
    return actual_stats
