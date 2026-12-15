# SonicChroniclesWide changes

## c012 (Nov 9, 2026) - endgame test
- Played Chapter 10 from the 100% save: Nocturne field, a Nocturnus fight, Ix's door, the cutscenes, Ix fight 1 (Knuckles'
  team), Ix fight 2 (Sonic's team), the results / item / level-up / POW screens, Knuckles leaving, party selection, and the
  start of Ix fight 3 (the chase). No freezes or crashes. Wide view checked in all three Ix fights. To get through the boss
  fights quickly, the test used a local test copy of the ROM with lower boss HP (never shipped) and the cheats.
- Fix: the Infinite HP / PP cheats only covered Sonic's team. In the split-team parts (Chapter 5, and Chapter 10 up to the
  first Ix fight) the other team (Knuckles, Shade, Omega, Cream ...) fought without them. The cheats now cover every recruited
  character. Note: a single hit bigger than a character's max HP still knocks them out (the cheat refills HP between frames).
- Known: in the split-team parts the F2 panel still lists Sonic's team (the game keeps no separate record for the other team
  that was found).
- Wide battles: the flee / chase meter (the vertical track with the party and enemy markers) is shown as a slim panel under
  the party panel. Before, it was hidden off to the side in the wide view.
- EXP multiplier verified on a real award: Ix fight 1 gives 10,000 EXP; with EXP x2 the party got 20,000.
- Not finished: Ix fight 3. Its chase never ended in the test: Ix reaches the top of the meter, but the party marker never moved
  (tried timed jumps over the orbs, the floor pads, higher Speed, JIT off, real cartridge timing). Not known yet whether that
  is the emulator or the test not playing the chase right. The Super Sonic fight and the credits were not reached.
- Debug (test builds only, -DCW_TESTHOOKS): CW_TEST_SPD, CW_TEST_POKE. Release builds do not include them.

## c011 (Nov 9, 2026) - late-game stress test with a 100% save
- Tested with the user's 100% save (DeSmuME state converted to chron.sav: Chapter 10 Nocturne, 4-member party, all Chaos
  Emeralds; plus a Chapter 1 slot). Two 30,000-frame automated runs through the front end (Nocturne field, battles, wide view,
  2x 3D): no errors, memory flat at about 310 MB, battle in / out switches and song detection correct (bgm13 Nocturne,
  battle03 / battle04 in battles).
- Fix: F2 party panel and the HP / PP cheats used the first 4 character objects in memory. With more than 4 characters
  recruited that was the wrong set and order (a reserve member instead of Shadow). The active party is now read from the game's
  party record (0x0221BF6C: count, character ids), in the order the game shows it, and F2 shows names (Sonic, Tails, Shadow ...).
- Wide battles: the top-screen panels shrink to at most half the view height (4-member parties and 4 enemies covered 70%);
  the DS's black bottom rows are filled with 3D like the edge columns.
- F1: "Emulator CPU": Accurate (interpreter, default) or Fast (JIT, about 35-40% less CPU per frame: 11-12 ms -> 7-8 ms per
  frame here). Applies at the next start. Use Fast if the game runs below full speed.
- Faster replacement-music checks: the mods/music folder is read every 1.5 s instead of ~160 file checks per frame (slow on
  Windows); a file picked in F3 is used at once.
- Not checked: EXP multiplier on a battle award (the test fights did not reach an award in the time run); Ix final boss.

## c010 (Nov 9, 2026) - song titles corrected
- Song titles re-matched by melody: each DS song (rendered from the ROM) compared with an area-named remake of the soundtrack
  (pitch-class profiles, best-matching 20 s stretch). Confirms bgm01-05 and the title theme and corrects c009's area-table guess:
  bgm06 Angel Island, bgm07 Metropolis Ground Zero, bgm08 Kron Colony, bgm09 N'rrgal Colony, bgm10 Zoah Colony,
  bgm11 Voxai Colony Beta, bgm12 Voxai Colony Alpha, bgm13 Nocturne, f_good Victory (results theme). Replacement file names are
  unchanged. The music pack itself is a separate download (not part of this build).

## c009 (Nov 9, 2026) - song titles
- F3 music menu and TRACKS.txt show a title for every song (Green Hill Zone, Central City, ... Battle Theme 1-4, Boss Battle,
  Final Battle: Imperator Ix) next to its file name; file names for replacements are unchanged (bgm05.mp3, battle04.ogg ...).
  mods/music/README.txt lists all 26 file names with their titles.
- Sources: the ROM has no song titles. Area songs: the area table (areas.gda) gives each area a music number that matches the
  bgm file numbers (Green Hill = 1 = bgm01, which is what plays there); the game picks songs in its program code (changing that
  column in a test ROM did not change the music), so area titles other than Green Hill are not yet confirmed in play and
  bgm09 / bgm13 / f_good / f_lose stay marked with '?'. Battle and jingle titles follow the streams' ROM names, worded as fan
  track lists name them. Heard in play so far: main_theme, bgm01, battle_1, battle04, victory.

## c008 (Nov 9, 2026) - boss battles checked in the wide view, defeat screen
- Fix: the defeat screen ("You have been defeated... Retry / Reload") now switches back to the DS screens, so the tip on the top
  screen is visible (as with the Victory results). Detected by the dark artwork on the top screen with no HUD.
- Checked in the wide view with 13 boss creatures (Colossal Worm, Shade, Imperator Ix, Gizoid Guardian, Commander Syrax, General
  Raxos, Thelxe, Overmind Ligaia, Prefect Scylla, Prefect Charyb, Ix Power Throne, Shadow, Power Pylon): enemy ambushes, enemy POW
  moves and counters, status effects (sleep), regeneration, round banners, KO, defeat with Retry / Reload, victory.
  No problems besides the defeat screen.
- How (test only, nothing in the game changes): the ROM's data archive (test.herf, 8691 files, names hashed with djb2 of the
  lower-case name) holds squads.gda (332 enemy groups) and creatures.gda (128 creatures) as GFF V4 G2DA tables. The game reads
  creatures.gda when a battle starts, so a local test copy of the ROM with the Green Hill enemies' rows replaced by a boss's row
  turns the next encounter into that boss; the walk to that encounter from the user's state is replayed exactly. Tool:
  wide/tools/bossrom.py. The ROM also holds BioWare's debug menu tables (Jump To Area incl. two combat arenas, Add Party Member,
  QA commands), but the commands are not in the retail program.
- Not checked: parties of 3-4 (no way found to add members; the panel cut follows the HUD's height).

## c007 (Nov 9, 2026) - wide battles: more battle situations checked, two fixes
- Fix: at low HP the party's HP boxes turn dark red and the wide view switched off for the rest of the battle. The HUD is now
  recognised by its HP boxes in either colour or its cyan PP boxes.
- Fix: the wide view ended a little before the Victory screen (the game hides the HUD while the last enemy falls). It now stays
  until the results screen ("Victory", grade stars) appears; no panels are shown while the HUD is hidden.
- Checked in the wide view (user's battle states): Run Away (flee obstacle run), Caught (failed flee), enemies fleeing
  ("Get 'em!" chase, "Escaped!"), Items menu, POW move list and touch timing, KO'd members and "KO!" badges, Round banners,
  special-move picture on the top screen, Ambush, victory.
- ROM scan (for testing): 3 save slots of 0x5400 bytes at 0x200 / 0x5600 / 0xAA00 ("VB" + version 0x71, CRC-32 of the slot from
  byte 7, chunked H P T S F L Y I W Q O G U Z, H and Z with their own CRC-32). The ROM's SaveTest1.sav is an older developer save
  (version 0x6D); with versions and CRCs fixed the game still reports it corrupted, so it cannot be used.

## c006 (Nov 9, 2026) - widescreen battles
- Battles fill a 16:9 view (F1 "Wide battles", on by default; Off shows the DS screens as before). The battle 3D is drawn 342 pixels
  wide by the native 3D renderer at the F1 3D resolution; the touch screen's own picture stays in the middle and taps there go to
  the DS (nothing happens on the side strips). The DS's black edge columns are filled with 3D.
- The top screen's information is cut from its own picture and laid over the view: party HP/PP top-left, enemy HP top-right, the turn
  order as one row across the top. During a special-move picture on the top screen the last panels are kept.
- The bottom bar ("Choose an action.", "Choose a target.") is continued to both edges.
- The view is used while the touch screen shows the battle 3D and the top screen shows the battle HUD; intro, results ("Victory")
  and the field use the normal screens. Master-brightness fades are applied to the wide 3D too.
- Checked with the user's pre-battle state (Wild Boar / Enraged Armadillo fight, intro to victory, 1x / 2x / 4x) and the tutorial
  fight; field and title unchanged. F12 also saves the wide view (_wide.png).

## c005 (Nov 8, 2026) - tutorial freeze fixed, cheats in battle, battle music after state loads
- Fixed the freeze after the battle tutorial (user state: POW Moves / Follow tutorial video). Cause, traced: the ARM9 jumped to
  0xE5D48008 from the video decoder's jump table (ITCM 0x01FF97BC) and stopped in the BIOS abort handler. It is the known melonDS
  race (issue #359): the game chains tutorial scripts and reads the next one's offset from data still arriving from the cartridge.
  Fix: cartridge transfers complete at once (melonDS NDSCart CartFast; CW_CARTSLOW=1 restores real timing). With it the user's
  state plays the Follow video, the Smash step, the chase minigame and the battle, and the battle is won.
- F2 cheats now find the party in battle too (members are found by their object class; the field list is empty in battle).
  Infinite HP checked in battle: the battle HUD shows full HP (Sonic 163/163, Amy 118/118).
- Battle music: a stream already playing when a state is loaded is recognised (its voice's samples are matched in the stream's
  ROM data), so its replacement starts at once instead of at the next battle. Checked: battle04 found 15 frames after loading,
  original silenced.
- Party panel shows "Member 1..4" (the field read as a character id is the same for Sonic and Amy).

## c004 (Nov 8, 2026) - fix
- native3d.dll in c003 was not a Windows DLL (a static library archive with a .dll name: "Bad Image" 0xc000012f on Windows when
  3D resolution was used). Rebuilt as a real DLL (system DLLs only). If the renderer cannot load, the game now stays at 1x 3D and
  says so in F1, without a Windows error box.

## c003 (Nov 8, 2026) - VSync and 3D resolution
- F1: VSync on / off, and 3D resolution 1x / 2x / 3x / 4x (the SonicRushWide native 3D renderer: the game's 3D drawn again by the
  graphics card at that scale, then placed where the DS shows its 3D layer; 2D art unchanged). Applies at once, kept in settings.json.
- The window now draws through the SDL renderer (graphics card scaling, VSync). With VSync on a 60 Hz display the game is paced by
  the display, otherwise by a 60 fps clock.
- melonDS: the 2D renderer records, for engine A, where the 3D layer is on top and the colour under it (mask / under-picture).

## c002 (Nov 8, 2026) - F2 cheats and party stats
- F2 menu: Infinite HP, Infinite PP (whole party), EXP gained x2 / x4 / x8, Add 500 / 5,000 EXP, set rings to 99,999, and a live
  panel with party EXP, rings and each member's HP, PP, Attack, Defence, Speed and Luck. Choices are kept in settings.json.
- Found in the game's memory and checked by changing each value and reading it back on the in-game status screen: party EXP,
  rings, active party list, per-member HP / max HP / PP / max PP / Speed / Attack / Defence / Luck.
- Not yet seen in a battle: whether battles use these same values (no battle reached in testing).

## c001 (Nov 8, 2026) - first build
- New project, separate from SonicRushWide: own worker (chronworker), front end (chronplay.py), package and source zips.
- Boots and plays Sonic Chronicles (YWSE) with both DS screens: stacked / side by side / one screen large, integer or fit scaling,
  sharp or smooth filter, fullscreen; keyboard, gamepad, mouse as stylus; save states (F5 / F7); fast forward (Tab).
- Music menu (F3): all 26 songs; play each original (rendered from the ROM, matches the emulator's sound) and its replacement;
  choose MP3 / OGG / WAV files; per-song on / off, volume and loop points; all replacements on / off and volume.
- In-game replacement: the original song is silenced voice by voice at the source and the file plays in its place, with the game's
  fades and pauses. Sequences verified in play (title, Green Hill); battle streams implemented, not yet seen in play.
- Emulator on the interpreter: the JIT hung the game at the first Green Hill tutorial.
