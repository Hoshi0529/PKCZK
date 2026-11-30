# Item icons

These PNGs are bundled for the held-item picker so the app does not request
item images from an external host at runtime. Most files come from Pokémon
Showdown's item icon directory; icons without a standalone file are cropped
from its item icon sheet using the corresponding `spritenum` in `data/items.ts`.

To refresh the bundle, run:

```powershell
python scripts/sync_item_icons.py
```

The source images are served by [Pokémon Showdown](https://play.pokemonshowdown.com/sprites/).
