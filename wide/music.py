"""music.py - Sonic Chronicles music: the song list, replacement files, and the two players that feed the audio output.

  Catalog         the 26 songs of /sound_data.sdat (16 sequences, 10 streams) with names, IDs and where they play.
  MusicMods       which file replaces which song: wide/mods/music/music.json (picked in the F3 menu) and files dropped in
                  wide/mods/music/ named after the song (bgm05.mp3, seq_04.ogg, battle_boss_1.wav, strm_02.mp3 ...).
                  Loop points: music.json, or a sidecar NAME.json {"loop_start": s, "loop_end": s} next to the audio file.
  Track           one decoded replacement (s16 stereo at the mixer rate) with its loop.
  InGameMusic     follows the worker's song events: starts, loops, fades and stops the replacement; tells the worker which
                  originals to silence.
  Preview         the F3 menu's player: an original song (rendered from the ROM by native/dsmusic) or its replacement.
All output is s16 stereo numpy blocks at the mixer rate; chronplay mixes them into the emulator's audio."""
import json, os, struct, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MODS = os.path.join(HERE, 'mods', 'music')
AUDIO_EXT = ('.mp3', '.ogg', '.wav')

# dB x 10 of a 0..127 volume (the DS sound driver's SNDi_DecibelSquareTable)
DBSQ = [-32768, -722, -721, -651, -601, -562, -530, -503, -480, -460, -442, -425, -410, -396, -383, -371, -360, -349, -339, -330, -321, -313, -305, -297, -289, -282, -276, -269, -263, -257, -251, -245, -239, -234, -229, -224, -219, -214, -210, -205, -201, -196, -192, -188, -184, -180, -176, -173, -169, -165, -162, -158, -155, -152, -149, -145, -142, -139, -136, -133, -130, -127, -125, -122, -119, -116, -114, -111, -109, -106, -103, -101, -99, -96, -94, -91, -89, -87, -85, -82, -80, -78, -76, -74, -72, -70, -68, -66, -64, -62, -60, -58, -56, -54, -52, -50, -49, -47, -45, -43, -42, -40, -38, -36, -35, -33, -31, -30, -28, -27, -25, -23, -22, -20, -19, -17, -16, -14, -13, -11, -10, -8, -7, -6, -4, -3, -1, 0]

# Titles for the menu and TRACKS.txt. The ROM has no song titles; its file names (bgm01 ...) stay the names for replacement files.
# c010: matched by melody (pitch-class profiles of the DS songs rendered from the ROM against a remade-OST collection whose
# tracks are named by area; Green Hill = bgm01 as heard in play, Zoah = bgm10, Voxai Alpha = bgm12, Victory = f_good ...) and
# the game's area order. SEEN = heard in play. Titles with '?' are guesses.
SEEN = {'main_theme', 'bgm01', 'battle_1', 'battle04', 'victory'}
TITLE = {
    'main_theme': 'Main Theme (title screen)', 'bgm01': 'Green Hill Zone', 'bgm02': 'Central City', 'bgm03': 'Mystic Ruins',
    'bgm04': 'Blue Ridge Zone', 'bgm05': 'Metropolis', 'bgm06': 'Angel Island', 'bgm07': 'Metropolis Ground Zero',
    'bgm08': 'Kron Colony', 'bgm09': "N'rrgal Colony", 'bgm10': 'Zoah Colony', 'bgm11': 'Voxai Colony Beta',
    'bgm12': 'Voxai Colony Alpha', 'bgm13': 'Nocturne', 'f_good': 'Victory (results)', 'f_lose': 'Defeat theme?',
    'victory': 'Victory (jingle)', 'you_lose': 'Defeat (jingle)', 'battle_1': 'Battle Theme 1', 'battle02': 'Battle Theme 2',
    'battle03': 'Battle Theme 3', 'battle04': 'Battle Theme 4', 'battle_boss_1': 'Boss Battle', 'mini_boss': 'Mini-boss Battle',
    'ix_mini_boss': 'Imperator Ix Battle', 'ix_final_boss': 'Final Battle: Imperator Ix',
}
WHERE = {
    'main_theme': 'Title screen', 'bgm01': 'Green Hill Zone (Chapter 1)', 'bgm02': "Central City, Tails' Workshop",
    'bgm03': 'Mystic Ruins', 'bgm04': 'Blue Ridge Zone', 'bgm05': 'Metropolis', 'bgm06': 'Angel Island',
    'bgm07': 'Metropolis Ground Zero', 'bgm08': 'Kron Colony', 'bgm09': "N'rrgal Colony", 'bgm10': 'Zoah Colony',
    'bgm11': 'Voxai Colony Beta', 'bgm12': 'Voxai Colony Alpha', 'bgm13': 'Nocturne', 'f_good': 'After a won battle?',
    'f_lose': '(melody close to the main theme)', 'victory': 'Battle won', 'you_lose': 'Battle lost', 'battle_1': 'Battles (tutorial fight)',
    'battle02': 'Battles', 'battle03': 'Battles', 'battle04': 'Battles (Green Hill)', 'battle_boss_1': 'Boss battles',
    'ix_final_boss': 'Final boss', 'ix_mini_boss': 'Imperator Ix fights before the last', 'mini_boss': 'Mini-boss battles',
}


def title(s):
    """Display title of a song (falls back to its ROM name)."""
    return TITLE.get(s.name, s.name)


class Catalog:
    def __init__(self, rom_bytes):
        import sdat
        self.sdat = sdat.Sdat(rom_bytes)
        self.songs = self.sdat.songs()
        self.by_key = {s.key(): s for s in self.songs}

    def seq(self, i):
        return next((s for s in self.songs if s.type == 'SEQ' and s.id == i), None)

    def strm(self, i):
        return next((s for s in self.songs if s.type == 'STRM' and s.id == i), None)

    def write_tracklist(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write('Sonic Chronicles: The Dark Brotherhood - song list for music replacement\n')
            f.write('Name a file after the song (first column) or its type and ID (second column), e.g. bgm05.mp3 or seq_04.mp3.\n')
            f.write('MP3, OGG and WAV work. Or pick files in the game with F3 (Music menu).\n')
            f.write('Loop points: NAME.json next to the file, {"loop_start": 12.48, "loop_end": 96.0} in seconds.\n\n')
            f.write('%-15s %-8s %-6s %-30s %s\n' % ('FILE NAME', 'OR', 'PLAYS', 'TITLE', 'WHERE'))
            for s in self.songs:
                w = WHERE.get(s.name, '')
                f.write('%-15s %-8s %-6s %-30s %s\n' % (s.name, s.key(), 'once' if s.one_shot else 'loops', title(s),
                                                        (w + ('' if s.name in SEEN else '  (not yet heard in play)')) if w else ''))


class MusicMods:
    """music.json: {"songs": {"seq_15": {"file": path, "use": true, "gain": 1.0, "loop_start": s, "loop_end": s}}, "volume": 0.8}"""
    def __init__(self, catalog, path=None):
        self.cat = catalog; self.path = path or os.path.join(MODS, 'music.json')
        self.cfg = {'songs': {}, 'volume': 0.8, 'enabled': True}
        try:
            with open(self.path, encoding='utf-8') as f: c = json.load(f)
            if isinstance(c, dict): self.cfg.update(c)
        except Exception: pass
        self.cfg.setdefault('songs', {})

    def save(self):
        self._fs_t = -1e9                                            # files picked / removed: look again now
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump(self.cfg, f, indent=1)
        os.replace(tmp, self.path)

    def entry(self, s):
        return self.cfg['songs'].setdefault(s.key(), {})

    _fs_t = -1e9; _fs_names = None; _fs_isfile = None
    def _fs(self):
        """mods/music listing and file checks, cached for 1.5 s (the game asks every frame; file system calls are slow on Windows)."""
        now = time.monotonic()
        if now - self._fs_t > 1.5 or self._fs_names is None:
            try: names = os.listdir(MODS)
            except OSError: names = []
            self._fs_names = {n.lower() if sys.platform == 'win32' else n: n for n in names}
            self._fs_isfile = {}; self._fs_t = now
        return self._fs_names

    def _isfile(self, p):
        self._fs(); c = self._fs_isfile.get(p)
        if c is None: c = self._fs_isfile[p] = os.path.isfile(p)
        return c

    def folder_file(self, s):
        """A file in mods/music named after the song (name first, then type_id)."""
        names = self._fs()
        for base in (s.name, s.key()):
            for ext in AUDIO_EXT:
                n = base + ext; k = n.lower() if sys.platform == 'win32' else n
                if k in names: return os.path.join(MODS, names[k])
        return None

    def file(self, s):
        e = self.cfg['songs'].get(s.key(), {})
        p = e.get('file')
        if p:
            if not os.path.isabs(p): p = os.path.join(MODS, p)
            if self._isfile(p): return p
        return self.folder_file(s)

    def missing(self, s):
        """The picked file no longer exists (moved or deleted)."""
        p = self.cfg['songs'].get(s.key(), {}).get('file')
        if not p: return None
        q = p if os.path.isabs(p) else os.path.join(MODS, p)
        return None if self._isfile(q) else p

    def used(self, s):
        """This song's replacement plays in the game (a file exists, the song is switched on and replacements are on)."""
        return bool(self.cfg.get('enabled', True) and self.cfg['songs'].get(s.key(), {}).get('use', True) and self.file(s))

    def set_file(self, s, path):
        e = self.entry(s); e['file'] = os.path.abspath(path); e['use'] = True
        for k in ('loop_start', 'loop_end'): e.pop(k, None)
        self.save()

    def clear(self, s):
        self.cfg['songs'].pop(s.key(), None); self.save()

    def gain(self, s):
        return float(self.cfg['songs'].get(s.key(), {}).get('gain', 1.0)) * float(self.cfg.get('volume', 0.8))

    def loop(self, s, path):
        """(loop_start, loop_end) in seconds, or None for the whole file: music.json first, then the sidecar NAME.json."""
        e = self.cfg['songs'].get(s.key(), {})
        if 'loop_start' in e or 'loop_end' in e: return e.get('loop_start'), e.get('loop_end')
        side = os.path.splitext(path)[0] + '.json'
        try:
            with open(side, encoding='utf-8') as f: j = json.load(f)
            return j.get('loop_start'), j.get('loop_end')
        except Exception: return None, None

    def mute_bits(self):
        seq = strm = 0
        for s in self.cat.songs:
            if self.used(s):
                if s.type == 'SEQ': seq |= 1 << s.id
                else: strm |= 1 << s.id
        return seq, strm


_DECODED = {}   # (path, mtime, rate) -> s16 stereo array (a few recent files)
def decode(path, rate):
    """Decode MP3 / OGG / WAV to s16 stereo at the mixer rate (pygame's SDL_mixer does the decoding and resampling)."""
    key = (os.path.abspath(path), os.path.getmtime(path), rate)
    if key in _DECODED: return _DECODED[key]
    import pygame
    snd = pygame.mixer.Sound(path)
    a = pygame.sndarray.array(snd)
    if a.ndim == 1: a = np.stack([a, a], 1)
    if a.dtype != np.int16:
        if a.dtype == np.uint8: a = ((a.astype(np.int16) - 128) << 8)
        elif a.dtype == np.float32: a = np.clip(a * 32767, -32768, 32767).astype(np.int16)
        else: a = a.astype(np.int16)
    a = np.ascontiguousarray(a[:, :2])
    if len(_DECODED) >= 4: _DECODED.pop(next(iter(_DECODED)))
    _DECODED[key] = a
    return a


class Track:
    """A decoded replacement. read(n) -> (n, 2) float32 block, looping between loop_start and loop_end (whole file if unset)."""
    def __init__(self, data, rate, loop=(None, None), one_shot=False):
        self.d = data; self.rate = rate; n = len(data); self.pos = 0; self.one_shot = one_shot
        ls, le = loop
        self.ls = int(round(ls * rate)) if ls is not None else 0
        self.le = int(round(le * rate)) if le is not None else n
        self.ls = max(0, min(self.ls, n - 1)) if n else 0; self.le = max(self.ls + 1, min(self.le, n)) if n else 0
        self.done = n == 0

    def read(self, n):
        out = np.zeros((n, 2), np.float32); k = 0
        while k < n and not self.done:
            end = len(self.d) if self.one_shot else self.le
            m = min(n - k, end - self.pos)
            if m > 0: out[k:k + m] = self.d[self.pos:self.pos + m]; k += m; self.pos += m
            if self.pos >= end:
                if self.one_shot: self.done = True
                else: self.pos = self.ls
        return out

    def seconds(self): return self.pos / float(self.rate)


def ds_level(h, song):
    """The original's current level in dB x 10 as the DS sets it (sequence: player fader + player volume; stream: voice volume)."""
    if song.type == 'SEQ': return h[10] + DBSQ[h[11] & 127]
    amp = (h[18] & 127) * (1 << h[19])                                # melonDS VolumeShift 4 / 3 / 2 / 0 = dividers 1 / 2 / 4 / 16
    return int(round(200 * np.log10(amp / (127.0 * 16)))) if amp > 0 else -1000


class InGameMusic:
    """Plays the replacement of whichever song the game is playing (worker header: hdr[8..13] sequence, hdr[16..21] stream)."""
    FADE_OUT = 0.12                                                  # s, when the game stops or changes the song

    def __init__(self, catalog, mods, rate, log=None):
        self.cat = catalog; self.mods = mods; self.rate = rate; self.log = log or (lambda m: None)
        self.cur = None; self.cur_song = None; self.ev = (None, None); self.gain = 1.0; self.fading = []
        self.paused = False; self.ref = None; self.done = False

    def _start(self, song):
        p = self.mods.file(song)
        try:
            self.cur = Track(decode(p, self.rate), self.rate, self.mods.loop(song, p), song.one_shot); self.cur_song = song
            self.log('music: %s -> %s' % (song.name, os.path.basename(p)))
        except Exception as e:
            self.cur = None; self.cur_song = None; self.log('music: cannot play %s (%s)' % (p, e))

    def _stop(self):
        self.ref = None
        if self.cur is not None: self.fading.append([self.cur, self.gain * self.mods.gain(self.cur_song), self.FADE_OUT])
        self.cur = None; self.cur_song = None

    def update(self, h):
        """Call once per emulated frame with the worker header."""
        seq = self.cat.seq(h[8]) if h[9] else None
        strm = self.cat.strm(h[16]) if h[17] else None
        song = strm or seq                                             # battle streams play over a (paused) field sequence
        ev = (song.key() if song else None, h[20] if strm else h[12])
        want = song if (song is not None and self.mods.used(song)) else None
        have = self.cur_song.key() if self.cur_song is not None else None
        if ev != self.ev:                                              # the game started, changed or stopped a song
            self._stop(); self.done = False
            if want is not None: self._start(want)
            self.ev = ev
        elif (want.key() if want else None) != have and not self.done:   # switched on / off in the F3 menu during the song
            self._stop()
            if want is not None: self._start(want)
        if self.cur_song is not None:
            # follow the game's fades: the level relative to the loudest seen since the song started (fade-outs, ducking)
            lv = ds_level(h, self.cur_song)
            if self.ref is None or lv > self.ref: self.ref = lv
            self.gain = float(10.0 ** ((lv - self.ref) / 200.0)) if lv > -720 else 0.0
            self.paused = bool(h[14]) and self.cur_song.type == 'SEQ'
        else: self.ref = None

    def stop_all(self):
        self._stop()

    def render(self, n):
        """(n, 2) float32 of replacement music for this frame's audio."""
        out = np.zeros((n, 2), np.float32)
        if self.cur is not None and not self.paused:
            g = self.gain * self.mods.gain(self.cur_song); out += self.cur.read(n) * g
            if self.cur.done: self.cur = None; self.cur_song = None; self.done = True   # a one-shot replacement played to its end
        keep = []
        for f in self.fading:
            tr, g, left = f; steps = np.linspace(left, max(0.0, left - n / self.rate), n, dtype=np.float32) / self.FADE_OUT
            out += tr.read(n) * (g * steps)[:, None]; f[2] = left - n / self.rate
            if f[2] > 0 and not tr.done: keep.append(f)
        self.fading = keep
        return out


class Preview:
    """F3 menu player: 'orig' renders the DS song from the ROM, 'repl' plays the replacement file (with its loop)."""
    def __init__(self, catalog, mods, rate):
        self.cat = catalog; self.mods = mods; self.rate = rate; self.song = None; self.kind = None; self.src = None; self.err = ''

    def play(self, song, kind):
        self.stop(); self.err = ''
        try:
            if kind == 'orig':
                import dsmusic; self.src = dsmusic.OriginalSong(self.cat.sdat, song)
            else:
                p = self.mods.file(song)
                if not p: self.err = 'no replacement file'; return False
                self.src = Track(decode(p, self.rate), self.rate, self.mods.loop(song, p), False)
            self.song, self.kind = song, kind; return True
        except Exception as e:
            self.err = str(e); self.src = None; return False

    def stop(self):
        if self.src is not None and hasattr(self.src, 'close'): self.src.close()
        self.src = None; self.song = None; self.kind = None

    def playing(self, song=None, kind=None):
        return self.src is not None and (song is None or (self.song is not None and self.song.key() == song.key())) and (kind is None or self.kind == kind)

    def seconds(self):
        if self.src is None: return 0.0
        return self.src.position() if self.kind == 'orig' else self.src.seconds()

    def render(self, n):
        if self.src is None: return np.zeros((n, 2), np.float32)
        if self.kind == 'orig':
            b = self.src.render(n, self.rate)
            a = np.frombuffer(b, np.int16).reshape(-1, 2).astype(np.float32)
            if len(a) < n:                                             # a one-shot song ended
                a = np.concatenate([a, np.zeros((n - len(a), 2), np.float32)]); self.stop()
            return a
        a = self.src.read(n) * self.mods.gain(self.song)
        return a
