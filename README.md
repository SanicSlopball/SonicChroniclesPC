# SonicChroniclesWide

**Sonic Chronicles: The Dark Brotherhood** (Nintendo DS, 2008) on PC, with a **16:9 wide view for battles**, **sharper 3D**, a **custom music replacement system**, cheats and quality-of-life features.

A patched [melonDS](https://melonds.kuribo64.net) runs the original game. A PC front end (Python + pygame-ce, with small native libraries) draws the picture, plays the audio and adds the extra features. The game's own code isn't changed. **No ROM, no BIOS files and no music are included.** You need your own copy of the game.

---

## Features

### Wide battles (16:9)
- **Battles fill a 16:9 view.** The 3D battle scene is drawn wider than the DS screen, with the touch screen in the middle (tap it as usual).
- **Top-screen info laid over the scene.** HP, PP, enemy HP and the turn order are cut from the top screen and placed in the corners and top centre. The flee/chase meter appears as a slim panel under the party.
- **Switches by itself.** It turns on when a battle starts and goes back to the DS screens for the Victory results and the defeat screen. It keeps working through low HP, KOs, ambushes, POW moves, fleeing and chases.
- **Checked in boss fights:** 13 bosses, including all three Imperator Ix fights.
- Turn it on or off with F1 > Wide battles. It looks best in a 16:9 window or fullscreen.

### Sharper 3D (1×–4×)
- The 3D (characters, rings, battle scenes) is drawn again by your graphics card at **2×, 3× or 4×** and placed back into the picture. The 2D art stays exactly as on the DS. Changes apply at once.

### Custom music replacement
Replace any of the game's 26 songs with your own MP3, OGG or WAV files. The original song keeps running inside the game, silenced, so timing and events are unchanged. See **[Custom music](#custom-music)** below.

### Cheats and party panel (F2)
- **Infinite HP** and **Infinite PP** for every recruited character, including the split-team chapters.
- **EXP multiplier:** off, ×2, ×4 or ×8 (checked on a real award: Ix fight 1 gave 20,000 EXP at ×2 instead of 10,000).
- **Add 500 / 5,000 EXP** and **set rings to 99,999**.
- **Live party stats:** EXP, rings, and each member's HP, PP, Attack, Defence, Speed and Luck.
- Cheats only write values into memory each frame. No game code is changed, and turning one off returns to normal play.

### Display and play
- **Screen layouts:** stacked (as on the DS), side by side, top screen large, or touch screen large.
- **Integer or fill scaling**, sharp or smooth filtering, vsync, and fullscreen (F11). Drawn by your graphics card.
- **Save states** (F5 / F7), **fast forward** (hold Tab) and **screenshots** (F12), including the wide view and the high-resolution 3D.
- **Mouse as the stylus**, keyboard, and **gamepads**.
- **Emulator CPU:** Accurate (interpreter, the default) or Fast (JIT, about a third less CPU per frame).
- **Fix for the tutorial-video freeze** that happens in plain melonDS (melonDS issue #359).
- **Your cartridge save** (`chron.sav`) is kept next to the ROM.

---

## Getting started (Windows)

1. Download the latest release and extract it.
2. Put your **Sonic Chronicles: The Dark Brotherhood (USA)** ROM next to `SonicChroniclesWide.exe` as `chron.nds`. Any name works if it's the only `.nds` file there. Otherwise the game asks for it once.
3. Run `SonicChroniclesWide.exe`.

Supported ROM: the USA release (game code YWSE, SHA-1 `f4ff8291b38bf9a33ab280fb9f7625cf4d549473`).

## Controls

| DS | Keyboard |
|---|---|
| D-pad | Arrow keys |
| A / B / X / Y | Z / X / C / V |
| L / R | A / S |
| Start / Select | Enter / Right Shift |
| Stylus | Mouse (left button) |

| Key | Action |
|---|---|
| F1 | Display menu: layout, scaling, filter, 3D resolution, wide battles, vsync, fullscreen, emulator CPU |
| F2 | Cheats and party stats |
| F3 | Music menu |
| F5 / F7 | Save / load state |
| Tab (hold) | Fast forward |
| F11 | Fullscreen |
| F12 | Screenshot (saved in `screenshots`) |
| Esc | Quit |

Gamepads work like the DS buttons. The game pauses while any menu is open.

---

## Custom music

### How it works

1. **Finding the songs.** The front end reads the game's sound archive (`sound_data.sdat`) from your ROM and lists all 26 songs: 16 sequenced songs (area themes, the title theme and the results themes) and 10 streamed tracks (battle themes and jingles).
2. **Knowing what's playing.** Every frame, the emulator worker looks inside the DS sound driver to see which song the game is playing. For sequenced songs it compares each player's data pointer with the song data in the ROM. For battle streams it watches the game load the stream's header from the cartridge.
3. **Silencing the original at the source.** When a replaced song plays, its voices are muted inside the emulated sound chip from the very first sample. The song still runs in the game, so nothing that depends on it changes. Sound effects, voices and the cutscene movies' own audio are untouched.
4. **Playing your file in its place.** Your file starts when the song starts and stops (with a short fade) when the game stops or changes it. Area and battle themes loop. The victory and defeat jingles play once.
5. **Following the game's volume.** The replacement follows the game's own fade-outs and volume dips, and pauses when the game pauses the song. For example, a field theme waits while a battle plays over it.
6. **Songs you don't replace** play exactly as on the DS.

### Setting it up

**In the game (easiest):** press **F3**, pick a song, press **L** and choose a file. It's used straight away.

| Key (F3 menu) | Action |
|---|---|
| Enter | Play / stop the original DS track (rendered from your ROM) |
| Space | Play / stop your replacement |
| Tab | Switch between the original and the replacement |
| L | Choose a replacement file (MP3, OGG or WAV) |
| Delete | Remove the replacement |
| U | Use the replacement or the original for this song in the game |
| `[` / `]` / `\` | Set the loop start / loop end at the current play position / clear the loop |
| Left / Right | This replacement's volume |
| `-` / `+` | Volume of all replacements |
| R | All replacements on / off |

**By file name:** drop files into `wide/mods/music/`, named after the song (`bgm05.mp3`) or its type and number (`seq_04.ogg`). A `TRACKS.txt` with the full list is written to that folder the first time the game starts. The folder is checked every 1.5 seconds, so new files are picked up while the game runs.

| File name | Also | Song |
|---|---|---|
| `bgm01` | `seq_00` | Green Hill Zone |
| `bgm02` | `seq_01` | Central City |
| `bgm03` | `seq_02` | Mystic Ruins |
| `bgm04` | `seq_03` | Blue Ridge Zone |
| `bgm05` | `seq_04` | Metropolis |
| `bgm06` | `seq_05` | Angel Island |
| `bgm07` | `seq_06` | Metropolis Ground Zero |
| `bgm08` | `seq_07` | Kron Colony |
| `bgm09` | `seq_08` | N'rrgal Colony |
| `bgm10` | `seq_09` | Zoah Colony |
| `bgm11` | `seq_10` | Voxai Colony Beta |
| `bgm12` | `seq_11` | Voxai Colony Alpha |
| `bgm13` | `seq_12` | Nocturne |
| `f_good` | `seq_13` | Victory (results) |
| `f_lose` | `seq_14` | Defeat theme (not certain) |
| `main_theme` | `seq_15` | Main Theme (title screen) |
| `victory` | `strm_00` | Victory jingle (plays once) |
| `battle_1` | `strm_01` | Battle Theme 1 |
| `battle_boss_1` | `strm_02` | Boss Battle |
| `you_lose` | `strm_03` | Defeat jingle (plays once) |
| `battle02` | `strm_04` | Battle Theme 2 |
| `battle03` | `strm_05` | Battle Theme 3 |
| `battle04` | `strm_06` | Battle Theme 4 |
| `ix_final_boss` | `strm_07` | Final Battle: Imperator Ix |
| `ix_mini_boss` | `strm_08` | Imperator Ix Battle |
| `mini_boss` | `strm_09` | Mini-boss Battle |

The ROM contains no song titles. These were matched by comparing each DS song's melody with an area-named remake of the soundtrack.

**Loop points (optional):** put a `.json` file with the same name next to the audio file, with times in seconds:
```json
{"loop_start": 12.48, "loop_end": 96.0}
```
Without one, a looping song repeats the whole file. Loop points set in the F3 menu are saved in `wide/mods/music/music.json`, together with the files you picked, which stay where they are, and their volumes.

### Recommended score: Sonic Chronicles Remade OST

The replacement system was built and tested with **[Sonic Chronicles Remade OST](https://www.youtube.com/playlist?list=PLusPlFxFkMHYSBZBIs_v0u9m1W14WNRT1)** by **TheBlurCafe** in mind. It's a 25-track remake of the soundtrack covering the field themes (in game order) and the battle themes.

To use it, get the tracks in a way the artist allows, then name each file after the matching song in the table above (for example, the Green Hill Zone remake as `bgm01.mp3` and the boss battle remake as `battle_boss_1.mp3`). The playlist has one fewer track than the game has songs, so at least one song keeps its DS original, which works fine.

> **No music is distributed with this project.** The remade tracks belong to their creator and the original music to SEGA. They aren't in the release, the repository or any download linked from here. Loop-point `.json` files contain only numbers, so those can be shared freely.

---

## Building from source

The source is a patched melonDS tree (`melonDS/`, changes in `melonds_chronicles.patch`), the emulator worker and front end (`wide/`) and the build scripts.

**Linux** (development and test harness; needs CMake and a C/C++ toolchain):
```sh
./build_linux.sh          # -> chronworker, wide/native/dsmusic.so, wide/native/native3d.so
python3 wide/chronplay.py # needs pygame-ce, numpy, pillow
```

**Windows** (cross-compiled with zig as the MinGW toolchain):
```sh
pip install ziglang ninja                 # plus the wrapper scripts described in windows/zig-mingw.cmake
bash windows/build_windows.sh OUTDIR      # -> chronworker.exe, SonicChroniclesWide.exe, dsmusic.dll, native3d.dll
```
The release package adds an embedded Python 3.12 with pygame-ce, numpy and pillow (`python/`). See `HANDOFF.md` for the full developer notes: memory addresses, the worker protocol and the test harness in `wide/tools/`.

| Path | What it is |
|---|---|
| `wide/chronplay.py` | Front end: window, layouts, input, audio, F1/F2/F3 menus, states |
| `wide/chronworker.cpp` | Emulator worker: one melonDS, one frame per request; song detection, silencing, cheats |
| `wide/music.py`, `wide/musicmenu.py` | Song list, replacement files, in-game player and the F3 menu |
| `wide/sdat.py`, `wide/native/dsmusic.c` | Sound-archive reader, and a DS sound-driver renderer that plays the originals in the F3 menu |
| `wide/widebattle.py`, `wide/hires3d.py`, `wide/native/native3d.cpp` | Wide battle view and high-resolution 3D |
| `windows/launcher.c` | `SonicChroniclesWide.exe`, which starts the bundled Python |

---

## Known limits

- **Widescreen is for battles only.** Exploring and menus show the two DS screens in the layout you choose.
- **Not finished in testing:** Ix fight 3 (the chase). The Super Sonic fight and the credits haven't been reached yet.
- **Split-team chapters:** the cheats cover everyone, but the F2 panel lists only Sonic's team.
- **3D details:** during screen fades the 3D shows at 1× for those frames. 3D copied to the other screen by display capture stays at 1×.
- **Fast (JIT) mode:** if the game freezes, switch back to Accurate in F1.
- **Infinite HP:** a single hit bigger than a character's maximum HP still knocks them out.

## Licence

SonicChroniclesWide is released under the **GNU General Public License v3** (see [`LICENSE`](LICENSE)), as required by melonDS, which it's built on. The release also bundles Python, pygame-ce (LGPL 2.1), numpy, Pillow and moderngl under their own licences. See `licenses/THIRD_PARTY.txt` in the release.

## Legal

Sonic Chronicles: The Dark Brotherhood and Sonic the Hedgehog are trademarks of SEGA. The game was developed by BioWare. This project is not affiliated with or endorsed by SEGA, BioWare or Nintendo, and it contains no game data or music.
