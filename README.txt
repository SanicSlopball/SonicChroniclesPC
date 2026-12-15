SonicChroniclesWide - Sonic Chronicles: The Dark Brotherhood (DS) on PC        build c012
==============================================================================================

A separate project from SonicRushWide (the Rush trilogy). Same approach: one patched melonDS emulator runs the game,
a PC front end shows it. It plays the game with both DS screens, a 16:9 wide view for battles, sharper 3D, cheats and replaceable music.

Start
-----
1. Put your own Sonic Chronicles: The Dark Brotherhood (USA) ROM next to SonicChroniclesWide.exe as chron.nds
   (any name works if it is the only Chronicles ROM there; otherwise the game asks for it once).
2. Run SonicChroniclesWide.exe. Your cartridge save is chron.sav next to the ROM.

Keys
----
Arrows d-pad   Z = A   X = B   C = X   V = Y   A / S = L / R   Enter = Start   Right Shift = Select
Mouse (left button) = stylus on the touch screen. Gamepads work like the DS buttons.
F1 display (screen layout, scaling, filter, 3D resolution, wide battles, VSync, fullscreen, emulator CPU)     F2 cheats and party stats     F3 music menu      F5 save state     F7 load state
Tab (hold) fast forward     F11 fullscreen     F12 screenshot (screenshots folder)     Esc quit

Music (F3)
----------
All 26 songs of the game are listed: 16 sequenced songs (bgm01-bgm13, f_good, f_lose, main_theme) and 10 streamed
battle tracks. The game pauses while the menu is open.
  Enter        play / stop the original DS track (played from your ROM, sounds as in the game)
  Space        play / stop your replacement
  Tab          switch between original and replacement
  L            choose a replacement file (MP3, OGG or WAV) for the selected song
  Delete       remove the replacement
  U            in the game: replacement or original for this song
  [  ]  \      loop start / loop end at the replacement's play position, clear the loop
  Left/Right   this replacement's volume      - / +   all replacements      R   all replacements on / off
In the game a replaced song is silenced at the source and your file plays in its place, looping (or once, for the
victory / you-lose jingles) and following the game's fades. Songs without a replacement play as on the DS.
See wide/mods/music/README.txt for dropping files in by name. No music files are included: use your own.

Display (F1)
------------
  Screens         stacked (as the DS) / side by side / top screen large / touch screen large
  Scaling         whole pixels (integer) or fill the window
  Filter          sharp pixels or smooth
  3D resolution   1x (as the DS), 2x, 3x or 4x: the 3D (characters, rings, battle scenes) is drawn again by your graphics card at
                  that resolution and put back into the picture; the 2D art stays as on the DS. Changes at once.
  Wide battles    on: battles fill a 16:9 view - the battle scene drawn wider, the touch screen in the middle (tap there as
                  usual), HP / PP / enemy HP / turn order from the top screen laid over the top. Off: the DS screens as usual.
                  Uses the 3D renderer of "3D resolution" (any setting); best with a 16:9 window or fullscreen (F11).
  Emulator CPU    Accurate (interpreter, default) or Fast (JIT): about a third less CPU per frame. Applies at the next start.
  VSync           on (no tearing, paced by a 60 Hz display) or off
  Window          windowed or fullscreen (F11)
The picture is drawn and scaled by the graphics card (SDL renderer).

Cheats and party (F2)
---------------------
  Infinite HP / Infinite PP   every party member's HP and PP held at their maximum
  EXP gained                  Off / x2 / x4 / x8: each EXP gain is multiplied (EXP is shared by the party)
  Add 500 / Add 5,000 EXP     added at once; the game awards the new levels itself after the next battle
  Set rings to 99,999
Below the list: party EXP, rings, and each member's HP, PP, Attack, Defence, Speed and Luck, live.
Up/Down choose, Enter / Left / Right change, Esc or F2 back. The game pauses while the menu is open.
Cheats only write values in memory each frame (no game code is changed); switching one off returns to normal play.

Notes
-----
- Widescreen is for battles (F1 > Wide battles). Exploring and menus show the two DS screens in the layout you pick.
- During screen fades the 3D shows at 1x for those frames.
- The tutorial videos (Action Icons, POW Moves) froze in c001-c004 (a known emulator timing problem, melonDS issue #359). Fixed in c005.
- The emulator runs on the interpreter by default (F1 > Emulator CPU: Accurate). Fast (JIT) uses less CPU; early JIT builds hung at
  the first Green Hill tutorial, so switch back to Accurate if the game freezes.
- Ix fight 3 (the chase) could not be finished in testing, and the Super Sonic fight and credits were not reached (see CHANGES.md).
- wide/logs/songs.txt records which song played when, to map songs to areas.
