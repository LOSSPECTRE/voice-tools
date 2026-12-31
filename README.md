# Ragnarok OS (offline, free)

Voice typing and a voice AI. It was called Voice Tools before; this folder and the web address keep that name.

Everything lives in this folder: `~/Rays codes/voice-tools`. Don't move or
rename it on its own: the login startup entry and the `dictation` / `say`
commands point here (see "If you move this folder" at the end).

## Install on another computer

| System | How |
|---|---|
| **Ubuntu 24.04 (GNOME)** | Download or clone this project, open a terminal in its folder and run `./install.sh` |
| **Windows 10/11** (beta) | Run `RagnarokOS-Windows.exe` from the [latest release](https://github.com/LOSSPECTRE/voice-tools/releases/latest) |
| **macOS 14+, Apple chip** (beta) | Open `RagnarokOS-macOS.dmg` from the same page and drag the app to Applications |
| **macOS 13.4+, Intel chip** | The same with `RagnarokOS-macOS-Intel.dmg`. Rush answers more slowly there |

The first time, the control panel opens on its **Guide**. It downloads the speech model (about 620 MB), lets you try
dictating, and helps you get [Ollama](https://ollama.com) and the AI, ticking off each step by itself.

If you had Voice Tools on a Mac, quit it and delete it from Applications: your settings are kept.
On Windows and macOS the app sits beside the clock or in the menu bar. **Control panel…** in its menu, or opening the app
again, shows the same [control panel](#control-panel) as on Ubuntu; what you save there is used at once. Windows uses the
same keys as Ubuntu. On a Mac, hold **Right Option** to dictate and **Right Command + Right Option** to ask Rush.
Only `say` is not included (a Mac has its own). The rest of this page is about Ubuntu.

## Dictation: hold Right Ctrl and speak

1. Click in any text box (VS Code, WhatsApp, Chrome, YouTube search…).
2. Hold **Right Ctrl** on its own. A red sword appears at the bottom of the screen:
   its halves snap together, and the energy around it surges when you speak.
   Words show on the blade only if something is wrong.
3. Speak, then let go. The words are typed where your cursor is.

- Left Ctrl and all your shortcuts work as before. Right Ctrl shortcuts still work
  too: if another key follows quickly, the microphone never switches on, and
  pressing another key later cancels the recording.
- The laptop's Fn key cannot be used: it never reaches Linux.
- It starts by itself when you log in. To control it from a terminal:
  `dictation start`, `dictation stop`, `dictation restart`, `dictation status`, `dictation log`.
- It also appears in the app menu as **Ragnarok OS Dictation**.

## Control panel

Press **Ctrl + Alt + P**, open **Ragnarok OS** from the app menu, or run `dictation panel`. There you can start and
stop dictation, choose the look, sounds, keys and AI model, download an AI model, and try it all out before saving.
The panel can also wear its own colours and larger letters (**Look and sound > This panel**).
It changes `config.json` for you and restarts dictation to apply the changes.

### Themes

In **Look and sound** you choose a theme. Each has its own item, colours, animations and sounds, in both boxes,
the control panel, the see-through effect over the whole screen and Rush. Asking Rush has other colours and movements than dictating.

| Theme | Item | Energy | Over the screen | Sound |
|---|---|---|---|---|
| **Crimson and violet** | Sword | Lightning and embers | Lightning, or rings when asking | A heavy boof |
| **Kaizen** | The KaizenAI sign, black and gold | Print dots and flashes | Comic lines and dots | A punch and a bright chime |
| **Samurai** | Helmet and mask, with a katana | A red sun and falling petals | Petals and blade cuts, or a rising sun | War drums and a plucked string |
| **Dark purple** | Spell book | Rising runes and a spinning magic circle | Magic circles | A deep, haunted pull |
| **Teal** | Whale | Flowing water, ripples and bubbles | Rising water, or light and drops | An underwater thud and the whale's song |
| **Dragon fire** | Horned dragon with burning wings | Flames, fiery breath and sparks | Flames, blue ones when asking | A burst of fire |
| **Frost** | Ice crown | Growing ice and drifting snow | Ice from the corners, or northern lights | A cold blow and breaking ice |
| **Yin and yang** | The turning sign | Black and white streams, and the eight signs | A great turning sign, or a spiral of ink | Two breaths that meet in a deep drum |

If you like it simple, there are six **calm** themes. A small shape without words shows that it listens, the answer box is a
tile of glass at the top of the screen (a drop hangs there while Rush thinks: click it to see your question or to stop him), the sounds are soft, and instead of an effect over the whole screen, the lower half of its edge
lights up softly while you speak, brighter with your voice. Rush answers, but doesn't show himself.

| Calm theme | Colours | While it listens |
|---|---|---|
| **Graphite** | Dark grey | Bars |
| **Paper** | Black on white | Five dots |
| **Sky** | Blue | A flowing line |
| **Mint** | Green | A single dot |
| **Blush** | Pink | A microphone in a ring |
| **Sand** | Warm and light | A line that grows |

Rush wears the colour of the theme, or one of thirteen colours you choose for him.

## Ask the AI: hold Left Ctrl + Right Ctrl and ask a question

Hold both Ctrl keys, ask a question out loud, and let go. A dark steel box
with the violet sword on top appears in the middle of the screen in two halves, held apart while the AI thinks.
They snap together when the answer starts, which is written word by word, the box
growing downwards. Nothing is typed into your text box.

- **Rush** is the AI's name, and the tiny violet box with white eyes standing on the sword. He scratches his head
  while he thinks, points at the words as he writes, jumps when he is done and looks sad if something fails.
- The sword is violet while it listens.
  Pressing Right Ctrl first and adding Left Ctrl also works.
- The title is what it heard (so you can check it), with the answer below.
- Buttons in its top bar: **minimize** it to a small "Answer ready" button in
  the bottom right corner (click it to open it again), and **close** it (or press Esc, also while you are in another window). Closing it while the AI is still writing stops the AI.
- Button at the bottom: **Stop** while the AI is writing (keeps what it has written
  so far), then **Copy** to copy the answer.
- Drag the top bar to move the box. It never takes the keyboard away from the
  app you are typing in.
- **Keep chatting:** while the box is open (or minimized), your next question continues the chat, so "how
  tall is it?" works. Hold both Ctrl keys again, or click the reply field, type and press Enter.
  The arrows go back to earlier answers. **New chat** or closing the box makes the AI forget the chat;
  it is never saved. In a long chat it only remembers the latest part.
- It runs on your laptop with Ollama (free, offline) using the `gemma4:e2b-it-qat`
  model, which loads and gets ready while you are still speaking. It then stays in memory for 5 minutes,
  so the next questions are answered sooner than the first one. In a hurry? Choose `gemma3:1b-it-qat`
  in the control panel: it is the fastest, but gets more facts wrong.
- **Pictures:** say "show me a red panda", "show me a picture of a red panda" or "what does a red
  panda look like?" and the box shows one from Wikipedia or Openverse (free, no account). Only
  what you want to see is sent. It is off until
  you turn it on: control panel > Ask the AI > Pictures from the internet.
- Small local models make mistakes. Double-check facts that matter.

The old behaviour (rewrite what you said as a tidy AI prompt and type it into
the text box) is still there: set `"prompt_action": "type"`.

**First-time setup** (once; asks for your password):

    sudo bash ~/"Rays codes/voice-tools/setup-permissions.sh"

### Settings: `config.json`

The control panel changes most of these for you.

| Setting | Default | Meaning |
|---|---|---|
| `hotkey` | `rightctrl` | Key(s) to hold: `rightctrl`, `leftctrl`, `ctrl+alt`, `f9`… Run `./find-key.py` in this folder and press a key to see its name |
| `theme` | `classic` | Colours, sounds and animations: `classic`, `purple`, `teal`, `ember`, `frost`, `yinyang`, `kaizen`, `samurai`, or a calm one: `graphite`, `paper`, `sky`, `mint`, `blush`, `sand` (see [Themes](#themes)) |
| `rush_colour` | `theme` | Rush's colour: `theme` follows the theme, or `violet`, `purple`, `teal`, `orange`, `blue`, `red`, `green`, `gold`, `pink`, `black`, `yinyang`, `kaizen`, `samurai` |
| `listening_style` | `sword` | How the listening box looks: `sword` (the item or shape of the theme), or `pill` for a plain one with words that uses less processor power |
| `sound_volume` | `0.9` | Sound effects: `0` turns them off, `1` is loudest |
| `screen_wave` | `true` | The see-through effect over the whole screen when the halves meet, or the light along the screen's edge in the calm themes; `false` turns it off |
| `panel_colours` | `theme` | Colours of the control panel: `theme` follows the theme, or the name of another one |
| `panel_text` | `1.0` | Size of the panel's letters, `0.8` to `1.6` |
| `update_check` | `true` | Asks GitHub once a day for the newest version and shows it in the control panel. Nothing about you is sent, and nothing is installed by itself |
| `panel_hotkey` | `ctrl+alt+p` | Opens the control panel; `""` turns it off |
| `prompt_hotkey` | `leftctrl+rightctrl` | Keys for asking the AI; `""` turns it off |
| `prompt_action` | `answer` | `answer`: show the answer in the box. `type`: rewrite what you said as a prompt and type it |
| `prompt_model` | `gemma4:e2b-it-qat` | Any Ollama model (`ollama list`). Smaller is faster, bigger is smarter |
| `answer_box_position` | `center` | Where the answer box opens (not in the calm themes, where it hangs from the top of the screen): `"center"`, or its top-right corner in pixels from the right edge and the top of the screen, e.g. `{"right": 143, "top": 452}` |
| `answer_instructions` | (built in) | What the AI is told before your question (answer length, style) |
| `web_pictures` | `false` | `true`: "show me a picture of…" fetches one from the internet |
| `prompt_instructions` | (built in) | For `type`: how to rewrite what you said |
| `prompt_keep_alive` | `5m` | How long the AI model stays in memory after use (it needs about 4 GB); `-1` keeps it loaded |
| `start_delay_seconds` | `0.2` | How long the hotkey must be held alone before recording starts (use 0.35 for a busy key like Left Ctrl) |
| `known_names` | `true` | Puts about 230 well-known names right that were spelled by ear (English only) |
| `names` | `[]` | Your own names and words, e.g. `["Losspectre", "Anja = anya"]`: after `=` how it sounds |
| `engine` | `parakeet` | `parakeet` (NVIDIA, English only, most accurate, ~1 GB RAM) or `whisper` (~300 MB RAM, other languages) |
| `model` | `base` | Whisper only: `tiny` is fastest, `small` is more accurate but about 3x slower on this laptop |
| `language` | `en` | Whisper only: `null` lets Whisper detect the language each time |
| `save_last_recording` | `false` | Keeps the latest dictation in `last-recording.wav`, to investigate mistakes |
| `trailing_space` | `true` | Adds a space after each dictation |
| `remove_final_period` | `true` | Drops the full stop at the end (keeps `?` and `!`) |
| `key_delay_ms` | `3` | Raise to 8 if an app drops letters |
| `min_hold_seconds` | `0.25` | Shorter recordings are ignored |

After editing, run `dictation restart`.

### If words come out wrong

- **Names:** famous names are put right by themselves ("Shah Ruk Kan" becomes "Shah Rukh Khan"). Add the names of
  your friends, family and company in the control panel > Dictation > Names.
- **Numbers:** say "one point five point three" or "one dot five dot three" for 1.5.3, and "dot fifty" for .50. Counting ("one two three"), percentages
  and numbers from ten up become digits too, and "seven thirty" becomes 7:30. Smaller ones in a sentence
  stay words ("two or three more").
- Check the microphone level in Settings > Sound > Input. This laptop's
  internal mic distorts above about 20%; 15% works well.
- Wait for the sword to appear before you start talking.
- If you need a language other than English, switch to `"engine": "whisper"`.

## Text to speech: `say`

    say "Hello, this is Piper."
    echo "Some text" | say

More voices: https://huggingface.co/rhasspy/piper-voices
(download, in this folder, with `venv/bin/python -m piper_tts.download_voices --data-dir voices en_GB-alan-medium`,
then `PIPER_VOICE=en_GB-alan-medium say "Hello"`).

The list of ordinary English words (`assets/words.txt`) comes from [SCOWL](http://wordlist.aspell.net), copyright 2000-2018 by
Kevin Atkinson and others, used with permission: its full notice is in `assets/words-licence.txt`.

The medieval lettering is the free font Pirata One (`assets/fonts`, SIL Open Font License).

## License

Free to use, change and share under the [MIT License](LICENSE). The Ragnarok OS and KaizenAI names and logos are not included.
Parts made by others keep their own licenses, such as Qt (LGPL), the fonts (SIL OFL), the list of words (SCOWL),
the speech and AI models, and Piper (GPL), which `install.sh` downloads for `say`.

## Uninstall

    dictation stop
    rm -rf ~/"Rays codes/voice-tools" ~/.local/bin/say ~/.local/bin/dictation
    rm ~/.config/autostart/voice-dictation.desktop ~/.local/share/applications/voice-dictation.desktop ~/.local/share/applications/voice-tools-panel.desktop
    sudo rm /etc/udev/rules.d/71-voice-tools-dictation.rules

## If you move this folder

1. `dictation stop`
2. Move the folder.
3. Point the commands and the startup entry at the new place (run in the new folder):

       ln -sfn "$PWD/dictation" ~/.local/bin/dictation
       ln -sfn "$PWD/say" ~/.local/bin/say

   and change the `Exec=` line in `~/.config/autostart/voice-dictation.desktop`
   and in `voice-dictation.desktop` and `voice-tools-panel.desktop` in `~/.local/share/applications`.
4. The scripts in `venv/bin` (such as `pip`) start with the old path. If you need
   them, recreate the environment, or ask Claude to fix them.
5. `dictation start`
