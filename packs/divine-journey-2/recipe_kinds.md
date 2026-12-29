`sdk/generated/kinds.json` explains every kind of recipe: `{kind: {"title", "mod", "machines": [items that make it], "structure": [blocks of it, if the page has them], "recipes": how many,
"tab": the place of the page in the recipe viewer}}`. The title is what the viewer writes above the recipe. Pages that the pack hides in its viewer are not here.

| Kind of recipe | What it is |
|---|---|
| `crafting`, `crafting_shapeless`, `furnace`, `brewing_stand` | vanilla stations; `grid` has the rows of a shaped recipe |
| `extendedcrafting_table_crafting_5x5`, `_7x7`, `_9x9`, `avaritia_extreme_crafting` | larger crafting tables; `grid` has 5, 7 or 9 rows |
| `extendedcrafting_ender_crafting`, `_combination_crafting`, `_compressor` | the other machines of Extended Crafting |
| `tconstruct_melting`, `_alloy`, `_casting`, `_dryingrack` | smeltery and drying rack; the fuel of the smeltery is in `needs`, and the note of a casting says if it is on a table or in a basin |
| `ie_mixer`, `ie_bottling_machine`, `thermalexpansion_brewer` with `potion` | the note names the potion that goes in and the one that comes out |
| `thermalexpansion_*`, `ie_*`, `enderio*`, `mekanism_*`, `actuallyadditions_*`, `alchemistry_*`, `appliedenergistics2_*`, `galacticraft_*`, `xu2_machine_*`, `lightningcraft_*` | machines |
| `modularmachinery_recipes_*` | Modular Machinery; the rest of the name is the machine, and `multiblock(name)` of `recipes.py` has its layout. `needs` has amounts such as `more than 500 heat`: it has to be that hot, and no heat is used up |
| `thermalexpansion_transposer_extract` | empties a container. A tank or a cell stands there once with every fluid, so it is no way to make one: the container must hold the fluid already |
| `draconic_evolution_fusion` | fusion crafting: the first item goes into the core, the others on injectors |
| `roots_*`, `botania_*`, `bloodmagic_*`, `evilcraft_*`, `abyssalcraft_*`, other `astralsorcery_*`, `thaumcraft_*`, `bewitchment_*` | altars, rituals and machines of the magic mods; the altar, flower, book or catalyst is in `needs` |
| `astralsorcery_altar_*` | the four altars of Astral Sorcery; `grid` has 3 or 5 rows, `on_relays` are items on spectral relays around the altar |
| `aether_legacy_enchantment`, `aether_legacy_freezable` | the Altar and the Freezer of the Aether, with their fuel in `needs`; the first also repairs |
| `agricraft_produce`, `agricraft_mutation` | what a crop gives, and which two crops make another one; the soil is in `needs` |
| `requious_*`, `inworldcrafting_*` | things that this pack does in the world: a click on a block, an item in a fluid, an explosion, the veins of the excavator |
| `thrown_in_fluid` | throw the items into a source block of the fluid |
| `lightning_conversion` | the items lie on the ground and lightning strikes them |
| `altar_upgrades` | only a list: what changes the power of the Witches' Altar of Bewitchment, and by how much |
| `matrix_stabilizers` | only a list: what changes the stability of a Runic Matrix of Thaumcraft, and by how much |
| `tinkersjei_tool_stats`, `enderiomachines_grinding_ball`, `bewitchment_brew`, `modularmachinery_preview`, `extrautils2_block_patterns` | only lists too: what a tool material, a grinding ball or an ingredient of a brew does, and pictures of machines. The note of a tool material has its numbers as head, handle, extra and so on |
| `thaumcraft_compound_aspects` | only a list: the two aspects that make another one |
| `pe_collector` | what the Energy Collector of ProjectE turns a fuel into |
| `chisel_chiseling` | variants of a block |

`note` has conditions such as energy, research, altar tier, the weather, the animal, or the chalk circles of a ritual. `Mana: 10/100 of the bar` is how far the bar on a page of Botania is filled; the viewer
shows no number.

In `items.jsonl` (and for a few fluids) `info` is the information page of the viewer, `burn_ticks` the time that a fuel burns in a furnace, `emc` the value for
ProjectE, `food` and `saturation` what eating it gives, and `hidden` marks what the viewer does not list.

`sdk/generated/sources.jsonl` has the page World Gen of the viewer: one line for a block in a dimension, with the first and the last height, the best height and the share there, whether the block itself needs
silk touch, and `drops`: `[item, average without Fortune, with Fortune I, II, III]`, or empty when the page names no drops. `also` names the same ore in other stones.
The other lines are its pages of mobs, chests and plants: `drops` or `items` with `[item, least, most, chance in percent]`, for a mob also the conditions, all without Looting. The viewer has pages
for the mobs of Minecraft, DivineRPG and Mystical World only.

The structures in `multiblocks.json` are those of Immersive Engineering, Modular Machinery, Astral Sorcery, Thaumcraft, Botania, AbyssalCraft, the altar of Blood Magic and the ritual circles of Bewitchment.
