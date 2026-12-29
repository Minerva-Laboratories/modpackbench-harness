The manuals of the mods can be read since the run was stopped. Before that some opened empty or not at all, for example the Totempedia and the Engineer's
Manual. Hold the book and call `read_book()` of /game/sdk/campaign.py: it returns its pages, and `read_book("squeezer")` only the pages with this word. A page has its text,
the structures that it draws as layers with the direction of each block, its items, and what its pictures show in words. Written books of the game work too. Lists that
scroll in a window, such as the biomes of Nature's Compass, were empty and took no clicks; now `gui()` shows their rows, and `gui_click` and `gui_scroll` work on them.
In the recipe library only the notes about the structures of Immersive Engineering are new.
