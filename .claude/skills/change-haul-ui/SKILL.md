---
name: change-haul-ui
description: Change how Download Manager's window looks or behaves, including wording, colours, buttons, tabs and settings.
---

# Change Download Manager's interface

- Files are in `haul/web/`. There is no build step: edit, then reload.
- Colours are the variables at the top of `style.css`. Set both the light and the dark value.
- The segmented bar is the one distinctive element. It shows which stretches of the file have arrived. Keep everything around it plain.
- The list refreshes every half second through `sync()`, which updates rows in place. Don't rebuild rows, or open menus and keyboard focus will be lost.
- A new action needs a method in `engine.py`, a route in `Handler.act` in `server.py`, and a button in `makeDownload` or `makeHistory`.
- A new setting needs a value in `DEFAULTS`, a range in `LIMITS`, a branch in `update_settings` if it isn't a number, and a field in `index.html`.
- Details that change while downloading have a `min-width` in `style.css`, so the row stays still. Give a new one the same.
- Buttons say what they do. Anything that discards progress or a file asks first, in the row.
- Check light and dark mode, a 560-pixel-wide window, and keyboard-only use.
