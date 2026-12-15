Replacement music for Sonic Chronicles: The Dark Brotherhood
=============================================================

Easiest: press F3 in the game. Pick a song, press L (or click "Choose file...") and choose an MP3, OGG or WAV.
Enter plays the original DS track, Space plays your replacement, Tab switches between them.

Or drop files in this folder, named after the song (see TRACKS.txt, written here the first time the game starts):
    bgm05.mp3          by song name
    seq_04.ogg         or by type and ID (seq_00 .. seq_15, strm_00 .. strm_09)
    battle_boss_1.wav

File names (any of .mp3 / .ogg / .wav; the second name works too):
    bgm01          seq_00    Green Hill Zone
    bgm02          seq_01    Central City
    bgm03          seq_02    Mystic Ruins
    bgm04          seq_03    Blue Ridge Zone
    bgm05          seq_04    Metropolis
    bgm06          seq_05    Angel Island
    bgm07          seq_06    Metropolis Ground Zero
    bgm08          seq_07    Kron Colony
    bgm09          seq_08    N'rrgal Colony
    bgm10          seq_09    Zoah Colony
    bgm11          seq_10    Voxai Colony Beta
    bgm12          seq_11    Voxai Colony Alpha
    bgm13          seq_12    Nocturne
    f_good         seq_13    Victory (results)
    f_lose         seq_14    Defeat theme?
    main_theme     seq_15    Main Theme (title screen)
    victory        strm_00   Victory (jingle, plays once)
    battle_1       strm_01   Battle Theme 1
    battle_boss_1  strm_02   Boss Battle
    you_lose       strm_03   Defeat (jingle, plays once)
    battle02       strm_04   Battle Theme 2
    battle03       strm_05   Battle Theme 3
    battle04       strm_06   Battle Theme 4
    ix_final_boss  strm_07   Final Battle: Imperator Ix
    ix_mini_boss   strm_08   Imperator Ix Battle
    mini_boss      strm_09   Mini-boss Battle
Titles were matched by melody against an area-named remake of the soundtrack; '?' = not certain (see TRACKS.txt).

Loop points (optional): a .json file with the same name next to the audio file, in seconds:
    bgm05.json    {"loop_start": 12.48, "loop_end": 96.0}
Without one, looping songs repeat the whole file. In the F3 menu you can also set them while the replacement plays:
[ = loop start here, ] = loop end here, \ = clear.

Your choices are kept in music.json in this folder. Files you pick elsewhere stay where they are (the path is stored).
The ROM is never changed: the original song still runs inside the game, silenced, so timing and events stay as on the DS.
