# PKCZK

## Start the app (Windows PowerShell)

From the project folder:

```powershell
python -m streamlit run .\streamlit_app.py
```

To use the project's Python 3.11 launcher on port 8765, run `.\run.ps1`.

## Page files

`streamlit_app.py` registers each page with `st.Page` and runs it through
`st.navigation`. The screen implementations are in `app_pages/`, shared UI
and styles are in `ui/`, and data access is in `back/`.

## Chat names and roster

Chat uses the Showdown form IDs in `data/pokemon_champions_names_all_forms.json`
as its Pokémon allowlist. On 2026-11-30 its 348 IDs covered the same 231
species as the [official M-C entry list](https://web-view.app.pokemonchampions.jp/battle/pages/events/rs178713870219xeaaio/en/pokemon.html).
This comparison is at species level. Battle transformations have separate
IDs, and eligibility for a particular regulation requires separate evidence.
PCBD metadata availability controls which detailed profiles can be fetched.

`data/pokemon_species_names.json` contains English and Japanese species names
from [PokéAPI's pinned name data](https://github.com/PokeAPI/pokeapi/blob/6b8db7f3cb31cfaa37cb74e5c3edff124bcba5ce/data/v2/csv/pokemon_species_names.csv)
(languages 9 and 1). It recognizes names outside the allowlist in questions
and drafts. Adding a name to this dictionary does not enable a recommendation.

## Battle rules RAG

The chat searches Pokémon Champions Ranked Battles Regulation M-C as of
November 16, 2026 (JST). It defaults to Singles and uses Doubles when specified.

Install `requirements.txt`, then run `python -m back.seed_battle_rag` with the
app's existing `SUPABASE_CONNECTION_STRING`. The command creates the private
`battle_rag` schema, enables `pgvector` if needed, and upserts the reviewed
records in `data/battle_rag_m_c.json` by regulation and evidence ID. The
database role needs permission to create the schema and extension on first use.
The first run downloads the `BAAI/bge-m3` model from Hugging Face. The seed
command and app should use the same Python environment and model cache.
