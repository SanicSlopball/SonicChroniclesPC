# SonicChroniclesWide - developer handoff (build c012)

Separate project from SonicRushWide (Rush trilogy, m223). Nothing here is part of the Rush package; it shares only the approach and the
patched melonDS base. Game: Sonic Chronicles: The Dark Brotherhood (USA), code YWSE, 128 MiB, SHA-1 f4ff8291b38bf9a33ab280fb9f7625cf4d549473.
Plan: `Sonic_Chronicles_Widescreen_Port_Plan_and_OST_Map.pdf` (Nov 7). c001 = milestone 1 (boot) + milestone 2 (music), plus the F3 music menu. c002 = F2 cheats and party stats (milestone 5, field-verified).

## Layout
- `wide/chronworker.cpp`: the emulator worker (new, small). One melonDS, one frame per request.
  stdin 24 B: keys, touch, flags (1 save state, 2 load state, 4 no picture), cheats (reserved), mute SEQ bits, mute STRM bits.
  stdout: `s32 hdr[64]`, `u32 n` + n stereo s16, then 2 x 256x192 RGB unless flag 4.
  hdr: 0 'CHRW', 1 frame, 2/3 DISPCNT A/B, 4 POWCNT1, 5 3D polygons, 6 bit0 picture follows;
  8 SEQ id (-1), 9 active, 10 player fader (dB x 10), 11 player volume, 12 SEQ start counter, 13 driver player, 14 paused;
  16 STRM id, 17 active, 18 voice volume, 19 voice VolumeShift (melonDS), 20 STRM start counter, 21 frames since its last ROM read;
  24 sound driver work address, 25 silenced voices, 26 driver voices.
- `wide/chronplay.py`: front end (pygame): window, layouts (stacked / side / top large / touch large), integer or fit scaling, input,
  audio, F1 display menu, F2 cheats / party, F3 music menu, F5/F7 states, Tab fast forward. `BUILD = 'c012'`.
- `wide/music.py`: Catalog (songs from the ROM), MusicMods (music.json + files named after songs), Track (decoded file + loop),
  InGameMusic (follows hdr events, fades, stop), Preview (F3 player). `wide/musicmenu.py`: the F3 menu (keys, mouse, native file dialog).
- `wide/sdat.py`: SDAT reader (SYMB / INFO / FAT; songs, banks, wave archives, PLAYER channel masks). Checked against
  SonicChronicles_song_ids.json: 0 mismatches.
- `wide/native/dsmusic.c` (+ `dsmusic.py`): plays the original songs for the F3 menu. Sequencer / channel allocation / envelopes / LFO /
  sweep follow the DS ARM7 sound driver (pokediamond decomp: SND_seq.c, SND_exChannel.c, SND_bank.c, SND_util.c); the 16 voices
  follow melonDS's SPU (sample fetch, ADPCM, PSG, noise, mix scaling). STRM: PCM8/16/ADPCM, timer = 16756991 / rate (the HEAD
  "timer" field is not the hardware timer).
- `wide/workerio.py`, `wide/inputs.py` (from SonicRushWide), `wide/tools/` (test harness).
- melonDS: the SonicRushWide m223 tree plus three additions (see `melonds_chronicles.patch`):
  `SPUKeyOnHook` + `SPUChannel::HookMute` (a voice keeps running but is not heard), `NDSCart::CartCmdHook` (every card command),
  `SPU::Channels` public.

## Music: how it works (all verified unless marked)
- Sound driver work area (ARM7 `SNDi_Work`) found by its ids (channel k id k at +0, player k id k at +1): 0x038055A0 in YWSE.
  Layout = pokediamond's (channel 0x54, player 0x24 at +0x540, track 0x40 at +0x780).
- SEQ: every active driver player's track 0 data pointer is compared with the ROM bytes of the 16 sequences (cached per pointer).
  NNS gives the music any free driver player (main_theme on player 0, bgm01 on player 3 then 0), not the SDAT player 11.
- Silencing: at each voice key-on (and every frame for live menu changes) the worker finds the voice's owner: a driver voice ->
  its track (`callbackUserData`) -> player; a voice outside the driver -> a stream voice if its buffer is the one keyed on right after
  that stream's header block was read from the ROM (movie audio from .vx files is never matched). Silenced from the first sample.
- Checks: title main_theme rendered by dsmusic vs the emulator: correlation 0.98-0.99, RMS ratio 0.995; F3 preview path bit-exact
  with a direct render; title replaced by a test MP3: original 0, replacement only; switching off / on mid-song restores the original
  at once and restarts the replacement.
- Fades: replacement gain = 10^((level - loudest level since the song started) / 200), level = fader + player volume (SEQ) or the
  stream voices' volume (STRM). Paused player (hdr[14]) pauses the replacement.
- NOT YET SEEN IN PLAY: the STRM path (battle music). The harness did not reach a battle (blind touch navigation). Detection is
  card reads of the STRM header block + the next non-driver key-on. To check: play into a battle with `--musiclog`, look for
  `MUSIC ... STRM start` in wide/logs/worker.log and `battle_*` in wide/logs/songs.txt.

## Display and 3D resolution (c003, F1)
- Window: pygame._sdl2.video Window + Renderer (VSync from settings; falls back to VSync off, then the software renderer). Screens are
  streaming textures (scale quality 0 = sharp, 1 = smooth); menus are drawn on a window-size SRCALPHA surface and drawn over.
  Pacing: clock.tick() when VSync is on and the desktop is 59-61 Hz, else clock.tick(60).
- 3D resolution (res3d 2-4): input flag bit 3 turns on melonDS's Exp3D export (Exp3DOn, from SonicRushWide) and the new
  `Hi3DCapOn` capture in GPU2D_Soft (engine A, per pixel: 3D on top without a 2D brightness / EVA effect on it -> mask 1; the
  colour of the layer under the 3D -> under-picture). The worker sends the block when engine A shows 3D in display mode 1
  (hdr[6] bit 2). hires3d.py: native3d (SonicRushWide's renderer, unchanged) n3d_render at 256x192 x scale, then n3d_hires with
  fin = engine A's screen, und, mask -> BGRA frame for that screen. Skipped (1x) while master brightness A fades.
  Engine A screen: POWCNT1 bit 15 set = top. Checked on Green Hill at 4x: rings and Sonic redrawn with edges, 2D unchanged.
- Not handled yet: 3D x scroll (hdr[27], passed as 0), display-capture effects (3D copied to the other screen stays 1x).

## Party and cheats (c002, F2)
- Memory (YWSE), each poke-tested on the status screen (Profile): party EXP u32 0x021D10F8 (shared; status "Next Lv" follows it,
  the level itself is applied by the game later - after a battle, not yet seen); rings u32 [0x021D10AC] + 0x114 (the AR "money"
  code); active party = 4 entity pointers at 0x021D2FE0 (slot 1 = Sonic's entity 0x02260240 in testing, vtable 0x020F9200);
  entity + 0x18 = character id (Sonic 0x73), entity + 0x1C = stats block: +0x00 HP, +0x94 Spd, +0x98 Atk, +0x9C Def, +0xA0 max HP,
  +0xAC Lck, +0xB0 PP (20.12 fixed), +0xB8 max PP. The status screen's own copy (0x022553B8, from the character data file) is
  rebuilt on opening: do not use it.
- Worker: cheats word bit 0 HP, 1 PP, 2-3 EXP x2/x4/x8 (adds (m-1) x each rise of party EXP; reset on state load), 4 rings,
  8-15 one-shot + n x 100 EXP. Applied before and after each frame. hdr[32..47] HP / max / PP / max per slot (-1 = empty),
  48 party EXP, 49 rings, 50-53 Atk | Def << 8 | Spd << 16 | Lck << 24, 54-57 character ids.
- Checked in battle (c005, user state after the tutorial): the members' stats blocks are what the battle shows (Infinite HP -> HUD at max).
  Not yet checked: the EXP multiplier on a battle award (the tutorial fight awards none), a real enemy hit with Infinite HP on.
- Character names: only Sonic's id (0x73) is known; other members show as "Member N" until their ids are seen.

## Standing rules (carried over from SonicRushWide)
- Only the user's own ROM / saves / states. No new art. Do not break what works: A/B test old vs new before shipping.
- No subagents. Concise updates. Each build: two zips (`SonicChroniclesWide_win_cNNN.zip`, `SonicChroniclesWide_src_cNNN.zip`),
  one CHANGES.md entry, `BUILD` in chronplay.py, this file updated.

## Build
- Linux (harness): `MELONDS=/path/to/melonDS ./build_linux.sh` -> `chronworker`, `wide/native/dsmusic.so`.
  Worker flags must match the core (`-DGDBSTUB_ENABLED -DJIT_ENABLED`), else NDS layouts differ ("ROM header verification failed").
- Windows DLLs: with zig, `-shared` must NOT be combined with `-static` (zig then writes an ar archive named .dll: Windows
  'Bad Image' 0xc000012f, c003). Check every .dll with `file` (PE32+ DLL) before packaging.
- Windows: `pip install ziglang ninja`, wrappers in /opt/zigmingw/bin (see windows/zig-mingw.cmake: clang/clang++ = `python3 -m ziglang
  cc/c++ -target x86_64-windows-gnu`, ar, ranlib, windres = `zig rc`), then `bash windows/build_windows.sh OUTDIR`.
- Package: SonicChroniclesWide.exe, bin/chronworker.exe, python/ (embedded 3.12 + pygame-ce 2.5.8, numpy, pillow; no scipy), wide/
  (the .py files, native/dsmusic.dll, mods/music/README.txt), README.txt, HANDOFF.md.

## Test harness (wide/tools)
- `cwrun.py ROM OUT --frames N --every K [--script s.txt] [--state f --load-state-at 0] [--state-save-at F] [--mute-seq bits] [--hdrlog f]`
  PNG of both screens every K frames, audio.wav, worker.log. Script lines `frame keys` (A B x y S s L R U D r l, `T x,y` touch).
- `apptest.py ROM OUT --repl song=file --frames N --load-state [--preview song:orig|repl:frames]`: chronplay.App headless (SDL dummy).
- `explore.py ROM STATE_IN STATE_OUT OUT`: wanders the field, taps action icons and dialogue; stops at a battle stream (none reached yet).
- `readmap.py ROM worker.log` (with CW_READLOG=1): which ROM files were read when. `sheet.py`: contact sheets.
- Debug env: CW_POKES="frame:addr=hex,..." (u32 writes, frame -1 = every frame), CW_MUSICLOG, CW_SNDDBG=n (driver players / voices every n frames), CW_READLOG, CW_RAMDUMP_AT + CW_RAMDUMP, CW_JIT, CW_JIT_BLOCK.

## Tutorial freeze (c005)
- melonDS issue #359: the game reads the next tutorial script's offset from data still loading from the card; on melonDS the ARM9
  wins the race and the VX video decoder jumps through a bad table entry (ring trace: 0x01FF97B8 ldr r6,[r7,r6,lsl#2]; mov pc,r6 ->
  0xE5D48008, prefetch abort, BIOS abort loop). Not the hooks, not the JIT (interpreter, JIT 4 and JIT 32 all crash).
- Fix: NDSCart::CartFast (xfercycle 1 instead of 5 / 8 per unit). Debug kept: CW_PCDBG=frame (CPU PCs per frame), CW_RINGAT=frame
  (last 256 ARM9 instructions dumped on a prefetch abort; melonDS ARM.cpp CwRing), CW_CARTSLOW=1 (real card timing).
- States: /tmp-style test states are not shipped; the user's quick.cst (post-tutorial battle) was the test case.

## Party record (c011)
- Active party: u8 count + u8 character ids at 0x0221BF6C (same address in the user's early states and a late-game save).
  Character objects (vtable 0x020F9200): +0x160 character id (0 Sonic, 1 Knuckles, 2 Tails, 3 Amy, 4 Shadow, 5 Rouge, 6 Big,
  7 Cream, 8 Omega, 9 Eggman, 10 Shade), +0xC8 creatures.gda row (Shade = 27), +0x30 = 0x20000000 | join order. Late game has
  11 objects; the record picks the 4. hdr[54..57] = creatures.gda row (F2 names).
- Test save: user's 100% DeSmuME state -> chron.sav (DeSmuME state: zlib after a 32-byte header; chunk 61 = backup memory, the
  64 KB save at +0x20). Slot 1 Nocturne ch. 10, slot 2 Green Hill ch. 1.

## Wide battles (c006)
- wide/widebattle.py. Battle frame: DISPCNT A mode 3 + 3D, POWCNT1 bit 15 clear (engine A = touch screen), DISPCNT B high half 0x8021,
  and the top screen is not the results screen (> 500 yellow star pixels in rows 0-45). 3 frames in / 4 out. Panels only while
  the HUD shows (columns 0-65: > 100 cyan PP-box or > 100 red / dark-red HP-box pixels). The front end asks for the 3D
  export (flag 8) when the previous frame was a battle frame.
- View: WW 342 x 192, OX 43. compose(): touch screen fin / und / mask in the middle, sides mask 1 (3D), DS columns 0 / 254 / 255
  set to 3D where black and not 2D; bottom bar (rows 176-191, uniform at columns 224-255, blue) copied out to both edges.
  hires3d.frame(..., wide=(WW, OX, fin, und, mask)) re-inits native3d at 342 wide (n3d_render ox = 43). Fades: brightness applied to
  the 3D pixels in Python.
- Panels: party x 0-65 and enemies x 190-255, rows from the black outlines (+-3), drawn at 0.75 in the top corners; turn order:
  runs of black rows in x 80-119 (12-30 rows each) = entries, each cut 46 wide and laid in a row at 0.55, top centre. A cut-in
  (warm pixels > 12% in the band x 90-169, y 100-189) keeps the last panels.
- Touch: window -> view -> DS x = view x - 43; outside 0-255 no touch.
- Test: wide/tools/widetest.py ROM STATE OUT frames (headless App, scripted taps, window shots + top screen).
  Low HP / KO tests: CW_POKES="5:<stats>=1" (stats = [entity + 0x1C], entity = vtable 0x020F9200 objects; with the user's
  menu state: 0x022374E0 Sonic, 0x02237940 Amy).
- Defeat screen (c008): no HUD and > 3000 near-black pixels on the top screen -> DS screens.
- Boss tests (c008): wide/tools/bossrom.py makes a TEST copy of the ROM with creatures.gda rows replaced (see CHANGES c008);
  replay: tools/explore.py ROM field.cst out.cst dir --frames 2600 --seed 3 from a Green Hill field state (after the user's
  pre-battle fight) reaches the same encounter at frame 2266. ROM data: test.herf entries (u32 djb2(lower name), size, offset)
  from byte 8; names recovered from strings in arm9 + tables (2478 of 8691). G2DA = GFF V4: structs gtop / colm / rows, column
  names hashed, strings as u32 length + bytes. strings.tlk: GFF V4 TLK, (id, offset) list, 8-bit strings.
- Not seen yet: 3-4 member parties (party list in RAM not found: pokes at 0x021B7338 / 0x02237618 / 0x02269C20 / 0x0221D1F2 /
  0x0221D672 changed nothing), Chao in battle, team POW moves.
- Save format (c007): see CHANGES c007. A converter attempt for SaveTest1.sav is not shipped (old format, rejected).

## Findings
- Boot: BioWare / SEGA logos, attract movie (.vx, its own audio on a direct voice), title "Touch to Start", menu at (128, 82),
  new game -> quote -> comic intro -> Chapter 1 Green Hill (bgm01).
- JIT: with blocks of 8+ the game hangs after the first field tutorial (ring icon, top screen stays on the logo). Blocks of 4 and the
  interpreter pass. c001 uses the interpreter (about 7 ms per frame on the build machine, picture and audio included). CW_JIT=1 for blocks of 4.
- Songs per area so far: title main_theme, Green Hill bgm01. Movies (.vx) carry their own audio and are not songs.

## Next
1. Confirm battle stream detection in play (needs a save near a battle, or a scripted route to the first fight).
2. Wide battles (c006) - possible polish: smoother switch in/out (a short cross-fade), panels for 3-4 party members (only 2 seen),
   other battle types (boss fights, Chao / item screens on the top screen) not yet seen.
3. Confirm the F2 cheats in battle (see Party and cheats).
4. Song titles (c010) were matched by melody (see CHANGES); still confirm in play (music.py TITLE / WHERE / SEEN; wide/logs/songs.txt). areas.gda columns 61-67 hold music numbers
   (61 = bgm number; 62/63 and 66/67 look like condition / alternate pairs; 65 a second number) but are not what the program uses.

## Endgame test (c012)
- Route from the 100% save (slot 1, Nocturne): walk left along the walkway, then up-right to the door with the red arrow (Ix's
  door), tap the door icon. Fight 1 = Knuckles' team, fight 2 = Sonic's team, then party selection (tap a face, then a slot),
  fight 3 starts with a chase (Ix + 2 Gizoid Guardians). Test driver used: /tmp-style script (not shipped) with auto battle
  (prompt bar matched against reference crops), dialogue arrow / check / Continue / OK / Auto-Level / Exit buttons.
- Ix fight 3 chase: party marker stays at the bottom, Ix's marker climbs to the top and the chase never ends. Same with the
  interpreter, JIT, CW_CARTSLOW=1, Speed forced to 250. Open question: emulator bug or chase mechanics (floor pads?). Need a
  reference (real DS / another emulator, or a user state after the chase).
- Split teams: active-team record not found (searched byte / pointer / stride arrays for both teams). 0x0221B4F4 held the
  Knuckles-team mask 0x582 in fight 1 but 0xC35 in Sonic-team states, so it is not a party mask. Cheats now use all characters.
- creatures.gda: boss HP in the battle is not always re-read at battle start (fight 3 kept 600 / 800 after a ROM patch).
