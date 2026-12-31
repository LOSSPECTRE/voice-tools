# Ragnarok OS

The user renamed it from Voice Tools (December 2026): people must see only the new name. Names nobody sees stay, so that
settings, permissions and links survive: the repository and website address, the `VoiceTools` data folders, the bundle identifier, `voice-tools.log`.

Offline, free voice typing and voice AI for this laptop. What they do and how to use them is in the
README, imported here:

@README.md

## Notes for Claude

- **Free and local only.** The user does not want paid APIs. Mention an online service only as an
  option they can choose, never as the default.
- **Weak laptop:** Intel i5-1035G1 (4 cores), 11 GB RAM, no NVIDIA GPU, disk nearly full. Ubuntu
  24.04, GNOME 46 on Wayland. Prefer small CPU models, and check free memory and disk before adding one.
- **One program does everything:** `dictate.py`, started at login by
  `~/.config/autostart/voice-dictation.desktop`. After changing `dictate.py` or `config.json`, run
  `dictation restart`, then `dictation log` to check it loaded ("parakeet ready").
- **Shared by all systems:** `core.py` (settings, `Transcriber`, `Ollama`, `Chat`, `Answers`), `swordart.py` (all cairo drawing:
  `SwordArt`, `CardArt`), `screens.py`, `names.py`, `pictures.py`, `rush.py`. `dictate.py` is the Ubuntu app (GTK) on top of them.
- **Themes:** `themes.py` (colours, item, `themes.of(cfg)`), `assets/make_items.py` (draws the dragon, book, whale, crown, yin-yang,
  samurai helmet and KaizenAI sign; they break like the sword, so the code calls every item "sword"; a theme's item need not be a weapon),
  `SwordArt.LIGHTS`, `SPAN` and `PERCH` (where an item's gems, energy and Rush are), `sparks.py` (what flies off the sword), `SwordArt.half`, `_behind`, `_in_front`
  and `_impact` (each `style`'s movement), `assets/sounds/<theme>/`. Style sheets and drawings are written in the first theme's violet;
  `theme.css()` and `theme.rgb()` recolour them, so write new colours in violet too and pass them through. The sword's two colours
  are called "red" (dictation) and "violet" (asking) in every theme. Rush's colours are `rush.COATS`; his shape stays the same.
  `assets/make_thumbs.py` makes the small pictures in the panel: run it after changing an item.
  The six calm themes (`Theme.calm`) have no item, halves, wave or Rush figure: `minimal.py` draws their shape for `MinimalPopup`
  (GTK) and `Minimal` (Qt), they share `assets/sounds/calm`, and `CALM_CSS`/`CALM_STYLE` make the answer box plain. `Theme.light`
  turns light and dark around (`ink()`), but never in the panel.
  Their answer box is glass (`drop.py`, `CardArt.drop`): a drop at the top edge of the screen while the AI thinks (`hangs()`), then a tile;
  `_flow` moves it in both apps. On Ubuntu `Brim`, a click-through window, draws the part over the top bar: a window that covers the bar can't take typing.
  `edge.py` (`EdgeArt`, shown by `EdgeLight` in both apps) lights the lower half of the screen's edge while a calm theme listens; three thin
  strips, not a whole window, to stay light. `screen_wave` turns it off too.
  `Theme.dictate` and `Theme.ask` are the colours of the two modes; asking also moves differently (`SwordArt._orbit`, `sparks.rise(inward)`).
  `screens.py` (`ScreenArt`) is each theme's effect over the whole screen: always see-through, drawn small and enlarged.
  `render_sword.py OUT.png THEME` and `render_answer_box.py OUTDIR THEME` draw one theme.
- **Esc** closes the answer box though it has no focus: `Hotkey.on_escape` on Ubuntu, `system.escape_down()` elsewhere.
- **macOS and Windows:** `desktop.py` (Qt), `desktop_panel.py` (its control panel, a window of the running app, so saving needs
  no restart), `qtdraw.py` (shows cairo in Qt) and `system.py` (keys, typing, microphone). A new setting goes in both panels.
  The user reports that everything works on a real Intel Mac (December 2026, before the panel was added); nobody has reported trying
  an Apple chip Mac or Windows PC yet, so those stay "beta". The builds run it on GitHub's machines, and `tests/check_mac.py`
  presses real keys there. The Mac matters as much as Ubuntu to the user, Windows less.
  Intel Macs get their own build with onnxruntime 1.23.2, the last one made for them; don't raise that one.
  `tests/test_desktop.py [OUTDIR]` and `tests/test_desktop_panel.py [OUTDIR]` run it here with stand-ins (they need
  `requirements-desktop.txt` in a separate environment).
  `packaging/` and `.github/workflows/release.yml` build the downloads; a tag like `v1.0.0` publishes them.
- **Logo:** `assets/logo.png` (the user's picture); `assets/make_icon.py` makes every icon and the website's logo from it.
- **License:** MIT (`LICENSE`), without the names and logos.
- **Website:** `docs/index.html` (GitHub Pages, no build step). Its download buttons point at the latest release.
  `assets/make_site.py` makes its pictures and sounds of the themes: run it after changing one.
- **Names:** Parakeet spells names by ear; `names.py` puts them right by sound, from `assets/names.txt` and the user's own (`names`).
  `assets/words.txt` holds ordinary words, which stay as they are. `tests/test_names.py` must pass after any change to these.
- **Numbers:** Parakeet writes most of them well but sometimes leaves words ("Dot fifty"); `numerals.py` turns those into digits after
  the names. `tests/test_numerals.py` holds what must change and what must not.
- **Inside `dictate.py` and the shared files:**
  - `Recorder`: pw-record.
  - `Transcriber`: NVIDIA Parakeet from `models/` via onnx-asr, with Whisper as the fallback.
  - `Ollama`: streams `/api/chat`; `Stream.cancel()` stops it at once. Every request must use the same `num_ctx` (`CONTEXT`):
    another size makes Ollama load the model again, which once added 12 seconds to every question. `preload` also
    has a fresh model read its instructions while the user speaks. Tried in December 2026 and too often wrong for the default:
    gemma3 1B, qwen3.5 0.8B and 2B (the last one also slow to start).
  - `Typer`: a uinput virtual keyboard for US and UK layouts.
  - `Hotkey`: evdev. Right Ctrl dictates; both Ctrl keys ask the AI.
  - `Popup`: the pill at the bottom of the screen. `SwordPopup` (the default, `listening_style`) draws a
    sword instead, from `assets/*.png`, which `assets/make_sword.py` cuts out of the user's picture.
  - `AnswerCard` and `MarkdownView`: the answer box. It shares its colours with `Popup` (`SURFACE_RGB`, `CARD_CSS`):
    neutral dark, violet only as the accent. `_draw_frame` draws its steel frame, running lights and sword;
    `_draw_halves` shows it in two halves while the AI thinks (`apart`), and `_on_split_click` maps clicks then.
  - `add_font` loads Pirata One from `assets/fonts` for the sword's words and the box's titles.
  - `Effects`: sounds (`assets/sounds`, made by `assets/make_sounds.py`, played with pw-play) and `ScreenWave`, the window for `ScreenArt`.
    `sword-join` plays while the microphone records: after changing it, `venv/bin/python tests/test_sword_sound.py` must pass,
    or holding the key in silence types stray words.
  - `pictures.py`: spots picture questions (`subject`; `thing` guesses for "show me a ...", and the AI answers if there is no picture)
    and fetches from Wikipedia, then Openverse. The user asked
    for this; off by default (`web_pictures`). The only other thing online after setup is `updates.py`. Send nothing but the subject.
  - The chat: `AnswerCard.turns` (memory only, cleared on close), `history()` gives it to the AI, trimmed to fit its 2048 tokens.
    The AI can answer `PICTURE: name` to have a picture shown (`Ollama.PICTURE`). `tests/test_chat.py [OUTDIR]` tests all this.
  - `rush.py`: the AI's name (`NAME`) and the little violet box standing on the answer box, drawn with cairo. `AnswerCard._move_rush`
    picks his mood. He needs the room above the box (`LIFT`); `tests/render_rush.py OUT.png` draws every mood.
  - `App`: ties them together.
- **`panel.py`** is the control panel (`dictation panel`). It imports `dictate.py` for the look, defaults and
  previews, and changes only the edited keys in `config.json`. A new setting goes in `DEFAULTS`, the README
  table and, if people should find it, the panel.
- **`updates.py`** holds the app's `VERSION` (also in `packaging/windows.iss`; the test compares them) and the daily question to GitHub
  for a newer one. The panel shows the first paragraph of `packaging/whats-new.md`, which becomes the text of the release:
  rewrite it for every version, in one plain sentence first.
- **`guide.py`** holds the steps of the Guide page (speech model, permission on a Mac, dictate, Ollama, AI model, ask), shared by both
  panels; each draws them in `_show_guide`. It opens at the very first start (`dictation panel guide` on Ubuntu, from `install.sh`).
  Whether someone dictated or asked is read from the log. It suggests the small model if memory or disk is short.
- GTK windows run through XWayland (`GDK_BACKEND=x11`) so they can be placed. The answer box must
  never take the keyboard focus by itself. It opens where the user chose (`answer_box_position`).
- **Privacy:** never log or save what the user says or asks. The log holds timings and lengths only.
- **Hardware quirks:**
  - The Fn key sends nothing to Linux.
  - The internal mic distorts above about 20% input volume, so it is set to 15%.
- **The folder path has a space** ("Rays codes"): quote paths in shell commands. A `#!` line can't
  contain it, which is why `find-key.py` re-runs itself with `venv/bin/python`.
- **Testing:** you can't hear the user's voice or press their keys, so ask them to try real use. To
  test without them:
  - `venv/bin/python tests/test_markdown.py` checks how answers are formatted.
  - `venv/bin/python tests/render_answer_box.py OUTDIR` draws the box and the pill in each state as PNGs; look at them.
  - `venv/bin/python tests/test_pictures.py` tests the picture questions offline; add `--online` for a few real searches.
  - `venv/bin/python tests/test_panel.py [OUTDIR]` tests the panel on temporary settings and can draw its pages.
  - `venv/bin/python tests/render_sword.py OUT.png` draws the sword at several moments.
  - For the whole flow, make an `App()`, replace `recorder.stop` and `transcriber.transcribe` with
    stand-ins, and call `_finish("prompt")`. Replace `ollama.answer` and `ollama.is_loaded` too:
    loading the real AI model (about 4 GB) in a test once ran the laptop out of memory and killed VS Code.
  - Four picture-drawing scripts at once did the same. Run heavy ones one at a time, with a limit:
    `systemd-run --user --scope -p MemoryMax=700M -p MemorySwapMax=0 …`.
