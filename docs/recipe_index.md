# Recipe index

The recipe index contains what a human player finds in the recipe viewer of the game (JEI). The model uses it through `sdk/recipes.py`. The rule: the index contains all that JEI shows, and nothing that JEI does not show.

The harness makes the index from the running game, after the scripts of the modpack changed the recipes. The files go to `packs/NAME/generated/`. Git ignores them, because they contain texts of the mods.

```sh
python3 harness/export_jei.py LANE               # Divine Journey 2: export and import
python3 harness/import_jei.py divine-journey-2 FOLDER   # make the index again from an export
python3 harness/export_recipes.py LANE           # Compact Claustrophobia
```

| File | Contents |
|---|---|
| `recipes.jsonl` | One recipe for each line: `kind`, `in`, `out`, and also `needs` (energy, heat, an altar), `gives` and `note` |
| `items.jsonl` | Each item: name, tooltip, durability, food value and burn time |
| `sources.jsonl` | How to get an item without a recipe: places in the world, mobs, chests and plants |
| `multiblocks.json` | The structures that machines need |
| `stations.json`, `kinds.json` | Which machine makes which kind of recipe |
| `fluids.jsonl`, `ores.json` | The fluids and the ore dictionary |
| `counts.json` | The quantities, and what the export could not read |
| `hidden.jsonl` | What the modpack hides from JEI. The model does not get this file |

For Divine Journey 2, the index has 39,678 recipes of 259 kinds and 47,149 items.

`harness/jei_pages.py` makes the pages that exist only in a client, from the files of the modpack. A run keeps the index with which it started. Use `--new-library` to give it a newer one.
