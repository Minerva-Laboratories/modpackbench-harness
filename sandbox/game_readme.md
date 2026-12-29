# What is in /game

| File | Content |
|---|---|
| `docs/README.md` | this file |
| `docs/quests.md` | the quest book: every quest with its text, tasks, rewards and the quests that unlock it |
| `sdk/campaign.py` | the SDK: every action of the player, with its cost and its reply |
| `sdk/recipes.py` | search in the recipe index, multiblock layouts and tooltips; also a command |
| `sdk/generated/recipes.jsonl` | one recipe, drop or world interaction per line, as JEI shows them |
| `sdk/generated/items.jsonl` | every item: name, tooltip, stack size, food and fuel values |
| `sdk/generated/fluids.jsonl` | fluid ids and names |
| `sdk/generated/ores.json` | ore dictionary: a name and the items that count as it |
| `sdk/generated/multiblocks.json` | layouts and rules of the multiblock structures |

## Reading them

- An item is written `mod:name:meta`. `3x mod:name:meta` is three of them, `:*` is any meta, `ore:name` is any item
  of that ore dictionary name, and a list means any one of its entries. A tag (NBT) can follow: `mod:name:meta{...}`.
- Fluids are in mB: `1000 water` is one bucket.
- `chance` gives percentages in the order of `out`. `energy` is in RF for one run, `ticks` is the time.
- `grid` has the rows of a shaped recipe: 1-based positions in `in`, and 0 is an empty cell.
- `layout` has layers from bottom to top, rows by z and one letter per x. `key` explains the letters, `.` is empty.
- `needs` is required beside the ingredients: gases, heat, essentia, energy, fuel, upgrades, blocks of a structure. `gives` are results that are no item
  and no fluid, such as gases.
- An item without a display name here shows its id.
- Only `kind` is in every recipe line; `in`, `out`, `fluids_in`, `fluids_out` and the rest are there when they apply.
- The game is the authority. The files were exported from its registries and do not know the state of your world.

`recipes.py` does all this for you. `r = Recipes()`, then:

| Call | What it gives |
|---|---|
| `print(r.ways(item))` | begin here. All ways to get an item, fluid or gas on one page: the information text of JEI, one line for each kind of recipe with its machine, the number of recipes and a small example, then where it is in the world and which mobs, chests and plants give it |
| `r.makes(item, kind)`, `r.uses(item, kind)` | lists of recipes. Without `kind` they have one recipe of each kind first, then the second of each, and so on, and can be hundreds long: `[:4]` shows four kinds and not all of them. When you slice this list or leave a loop over it, a line tells you what is left out; a copy such as `list(...)` or `[x for x in ... if ...]` says nothing. `kind` can be the start of a name: `crafting` gives `crafting_shapeless` too |
| `r.show(recipe)` | one recipe as text |
| `print(r.drops(name))` | the other direction: what a block, mob, chest or plant gives, and at which heights a block is |
| `r.search(words)`, `r.search(words, tips=True)` | ids by name; with `tips` also by words of the tooltips and information texts. At most 30, `limit=` gives more |
| `r.info(item)`, `r.items[id]` | the information text; everything known about an item, such as its tooltip in `tip` |
| `print(r.tree(item, count, stock))` | a rough chain of recipes down to what is found in the world. It is an estimate; `ways` has the other possibilities |
| `r.multiblock(name)` | layouts |

An item can be written as id, as `mod:name` or by its display name. Many items share a name, such as the copper ingots of ten mods: then `ways(name)` lists their ids, and the other calls ask for one of them. In examples, `{husk}` after an id is short for its NBT. When an item has no recipe, `ways` can still have a text or a place for it. The places,
mobs, chests and plants are in `sdk/generated/sources.jsonl` if the pack has that file; heights are Y levels and percentages are the share of all blocks at
the best height. JEI has no page for the mobs of most mods, so an item without any way there can still be a drop.

{{recipe_kinds}}

The quest book can also be read in the game, with your progress: `quests()` and `quest(id)` of the SDK.
