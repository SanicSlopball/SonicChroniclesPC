#!/usr/bin/env python3
"""chronplay.py - Sonic Chronicles: The Dark Brotherhood (DS) on PC, with replaceable music. SonicChroniclesWide, build BUILD below.

  python chronplay.py [ROM.nds] [--exe chronworker]      (the Windows package starts this from SonicChroniclesWide.exe)

Keys: arrows d-pad, Z = A, X = B, C = X, V = Y, A / S = L / R, Enter = Start, Right Shift = Select, mouse = stylus on the touch screen.
F1 display (layout, scaling, filter, 3D resolution, wide battles, VSync, emulator CPU)   F2 cheats and party stats   F3 music   F5 save state   F7 load state   Tab (hold) fast forward   F11 fullscreen   F12 screenshot   Esc quit.
Gamepads: as the DS (east A, south B, north X, west Y); Guide (or Back + Start) opens the music menu."""
import argparse, json, os, struct, sys, time
import numpy as np

BUILD = 'c012'
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import inputs as inp, workerio as W, music, musicmenu, hires3d, widebattle as WB

SETTINGS = os.path.join(HERE, 'settings.json')
LAYOUTS = ('stacked', 'side', 'top', 'bottom')
LAYOUT_LABEL = {'stacked': 'Stacked (as the DS)', 'side': 'Side by side', 'top': 'Top screen large', 'bottom': 'Touch screen large'}
SCALES = ('integer', 'fit'); SCALE_LABEL = {'integer': 'Whole pixels (integer)', 'fit': 'Fill the window'}
FILTERS = ('pixel', 'smooth'); FILTER_LABEL = {'pixel': 'Sharp pixels', 'smooth': 'Smooth'}
RES3D = (1, 2, 3, 4); RES3D_LABEL = {1: 'Native (1x, as the DS)', 2: '2x (512x384)', 3: '3x (768x576)', 4: '4x (1024x768)'}


def log(m):
    print(m, flush=True)
    try:
        with open(os.path.join(HERE, 'logs', 'chronplay.log'), 'a', encoding='utf-8') as f: f.write(time.strftime('%H:%M:%S ') + m + '\n')
    except Exception: pass


def load_settings():
    st = {'layout': 'stacked', 'scale': 'integer', 'filter': 'pixel', 'fullscreen': False, 'rom': None, 'window': [1280, 960], 'vsync': True, 'res3d': 1, 'wide': True, 'jit': False,
          'cheats': {'hp': False, 'pp': False, 'exp': 0}}
    try:
        with open(SETTINGS, encoding='utf-8') as f: st.update(json.load(f))
    except Exception: pass
    if st['layout'] not in LAYOUTS: st['layout'] = 'stacked'
    if st['scale'] not in SCALES: st['scale'] = 'integer'
    if st['filter'] not in FILTERS: st['filter'] = 'pixel'
    if st.get('res3d') not in RES3D: st['res3d'] = 1
    if not isinstance(st.get('cheats'), dict): st['cheats'] = {}
    for k, v in (('hp', False), ('pp', False), ('exp', 0)): st['cheats'].setdefault(k, v)
    return st


def save_settings(st):
    try:
        with open(SETTINGS, 'w', encoding='utf-8') as f: json.dump(st, f, indent=1)
    except Exception: pass


def is_chronicles(path):
    try:
        with open(path, 'rb') as f: return f.read(16)[12:15] == b'YWS'
    except Exception: return False


def find_rom(arg, st):
    if arg and os.path.isfile(arg): return arg
    for p in [st.get('rom'), os.path.join(ROOT, 'chron.nds')] + sorted(os.path.join(ROOT, n) for n in os.listdir(ROOT) if n.lower().endswith('.nds')):
        if p and os.path.isfile(p) and is_chronicles(p): return p
    return None


def find_worker(arg):
    for p in [arg, os.path.join(ROOT, 'bin', 'chronworker.exe'), os.path.join(ROOT, 'chronworker'), os.path.join(ROOT, 'bin', 'chronworker')]:
        if p and os.path.isfile(p): return p
    return None


class AudioOut:
    """Plays s16 stereo at the mixer rate. About two frames are queued ahead; if more than 0.2 s piles up the oldest is dropped."""
    def __init__(self, pg):
        pg.mixer.init(48000, -16, 2, 512); self.pg = pg; self.ch = pg.mixer.Channel(0); self.buf = bytearray()
        fr, sz, chn = pg.mixer.get_init(); self.rate = fr
        if sz != -16 or chn != 2: raise RuntimeError('mixer opened as %r' % (pg.mixer.get_init(),))
        self.CH = int(fr / 30) * 4
    def push(self, pcm):
        if not pcm: return
        self.buf += pcm
        if len(self.buf) > self.rate * 4 // 5: del self.buf[:len(self.buf) - self.rate * 4 // 10]
        while len(self.buf) >= self.CH and self.ch.get_queue() is None:
            snd = self.pg.mixer.Sound(buffer=bytes(self.buf[:self.CH])); del self.buf[:self.CH]
            if self.ch.get_busy(): self.ch.queue(snd)
            else: self.ch.play(snd)
    def backlog(self): return len(self.buf) // 4


def mix(game_pcm, extra):
    """Game audio (bytes, s16 stereo) + replacement music (float (n, 2)) -> bytes."""
    a = np.frombuffer(game_pcm, np.int16).reshape(-1, 2).astype(np.float32) if game_pcm else np.zeros((0, 2), np.float32)
    n = max(len(a), len(extra))
    if len(a) < n: a = np.concatenate([a, np.zeros((n - len(a), 2), np.float32)])
    a[:len(extra)] += extra[:n]
    return np.clip(a, -32768, 32767).astype(np.int16).tobytes()


def screens_rect(st, W, H):
    """Where the two 256x192 screens go: list of (screen index, pygame rect args), and the touch screen's rect."""
    lay = st['layout']
    if lay == 'stacked': bw, bh, parts = 256, 384, [(0, 0, 0, 256, 192), (1, 0, 192, 256, 192)]
    elif lay == 'side': bw, bh, parts = 512, 192, [(0, 0, 0, 256, 192), (1, 256, 0, 256, 192)]
    else:                                                           # one screen large, the other small at the side (top-right)
        big, sm = (0, 1) if lay == 'top' else (1, 0)
        bw, bh, parts = 256 + 85, 192, [(big, 0, 0, 256, 192), (sm, 256, 0, 85, 64)]
    k = min(W / bw, H / bh)
    if st['scale'] == 'integer' and k >= 1: k = int(k)
    ox, oy = (W - bw * k) / 2, (H - bh * k) / 2
    out = [(i, (int(ox + x * k), int(oy + y * k), int(w * k), int(h * k))) for i, x, y, w, h in parts]
    return out


def wide_rect(st, W, H):
    """Where the widescreen battle view (WB.WW x 192) goes in the window, and its scale."""
    k = min(W / WB.WW, H / 192)
    if st['scale'] == 'integer' and k >= 1: k = int(k)
    return (int((W - WB.WW * k) / 2), int((H - 192 * k) / 2), int(WB.WW * k), int(192 * k)), k


class App:
    def __init__(self, a):
        import pygame as pg
        self.pg = pg; self.st = load_settings(); os.makedirs(os.path.join(HERE, 'logs'), exist_ok=True)
        pg.mixer.pre_init(48000, -16, 2, 512); pg.init(); self.win = None; self.ren = None; self.tex = {}; self.hi = hires3d.Hires3D(log); self.hi_img = None; self.wb = WB.WideBattle(); self.wide_img = None
        self.rom = find_rom(a.rom, self.st)
        if not self.rom: self.rom = self.ask_rom()
        if not self.rom: log('No Sonic Chronicles ROM: put it next to SonicChroniclesWide.exe as chron.nds'); sys.exit(1)
        self.st['rom'] = os.path.abspath(self.rom); save_settings(self.st)
        exe = find_worker(a.exe)
        if not exe: log('chronworker not found'); sys.exit(1)
        self.open_window()
        self.audio = AudioOut(pg); rate = self.audio.rate
        romb = open(self.rom, 'rb').read()
        self.cat = music.Catalog(romb); del romb
        self.mods = music.MusicMods(self.cat); self.cat.write_tracklist(os.path.join(music.MODS, 'TRACKS.txt'))
        self.ingame = music.InGameMusic(self.cat, self.mods, rate, log)
        self.preview = music.Preview(self.cat, self.mods, rate)
        self.mmenu = musicmenu.MusicMenu(self.cat, self.mods, self.preview, self.ingame, log)
        self.mmenu.hwnd = self.hwnd()
        sdir = os.path.join(ROOT, 'states'); os.makedirs(sdir, exist_ok=True)
        save = os.path.splitext(self.rom)[0] + '.sav'
        env = {'CW_SAVE': save, 'CW_SAVE_WRITE': '1', 'CW_STATE': os.path.join(sdir, 'quick.cst'), 'CW_AUDIO_RATE': str(rate)}
        if os.environ.get('CW_MUSICLOG') or a.musiclog: env['CW_MUSICLOG'] = '1'
        if self.st.get('jit'): env['CW_JIT'] = '1'                             # F1 'Emulator CPU: Fast (JIT)', applies at start
        self.jit_started = bool(self.st.get('jit'))
        self.w = W.Worker(exe, self.rom, self.cat.songs, env=env, log=os.path.join(HERE, 'logs', 'worker.log'))
        self.pads = inp.Pads(pg, log=log); self.menu = None; self.gsel = 0; self.osd = ''; self.osd_t = 0; self.last = None
        self.playing_now = None; self.flags = 0; self.ff = False; self.oneshot = 0; self.hdr = None; self.csel = 0
        log('SonicChroniclesWide %s: %s, worker %s, audio %d Hz' % (BUILD, self.rom, exe, rate))

    # ---- window ---------------------------------------------------------------------------------------------------------
    def open_window(self):
        """The game window: an SDL renderer (GPU scaling) with VSync as set. Re-created when VSync or fullscreen changes."""
        from pygame._sdl2 import video as V
        pg = self.pg; self.tex = {}
        if self.ren is not None: self.ren = None
        if self.win is not None:
            try: self.win.destroy()
            except Exception: pass
            self.win = None
        title = 'Sonic Chronicles (SonicChroniclesWide %s)' % BUILD
        if self.st['fullscreen']:
            self.win = V.Window(title, pg.display.get_desktop_sizes()[0], fullscreen_desktop=True)
        else:
            self.win = V.Window(title, tuple(self.st.get('window', [1280, 960])), resizable=True)
        for vs in ((True, False) if self.st.get('vsync', True) else (False,)):
            try: self.ren = V.Renderer(self.win, vsync=vs); self.vsync_on = vs; break
            except Exception as e: log('renderer (vsync %s) not available: %s' % (vs, e))
        if self.ren is None: self.ren = V.Renderer(self.win, accelerated=0); self.vsync_on = False
        if self.st.get('vsync', True) and not self.vsync_on: self.say('VSync is not available here: off')
        try: hz = pg.display.get_desktop_refresh_rates()[0]
        except Exception: hz = 60
        self.hz60 = 59 <= (hz or 60) <= 61                      # VSync paces the game only on a 60 Hz display; otherwise a 60 fps clock
        if hasattr(self, 'mmenu'): self.mmenu.hwnd = self.hwnd()
        log('window %dx%d %s, VSync %s, display %s Hz' % (self.win.size + ('fullscreen' if self.st['fullscreen'] else 'windowed', 'on' if self.vsync_on else 'off', hz)))

    def hwnd(self):
        try: return int(self.win.handle) if sys.platform == 'win32' else None
        except Exception: return None

    def size(self): return self.win.size

    def ask_rom(self):
        """No ROM next to the program: ask for it once (remembered in settings.json)."""
        p = musicmenu.pick_file('Choose your Sonic Chronicles: The Dark Brotherhood ROM (.nds)', ROOT, None, rom=True)
        if p and not is_chronicles(p):
            log('%s is not Sonic Chronicles (game code YWSE)' % p); p = None
        if not p and sys.platform == 'win32':
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, 'Put your Sonic Chronicles: The Dark Brotherhood (USA) ROM next to SonicChroniclesWide.exe as chron.nds, then start it again.', 'SonicChroniclesWide', 0x40)
        return p

    def say(self, m, t=2.5): self.osd = m; self.osd_t = time.time() + t; log(m)

    # ---- one emulated frame ---------------------------------------------------------------------------------------------
    def keys_now(self):
        pg = self.pg; held = pg.key.get_pressed(); k = set()
        for name, d in inp.KEYMAP.items():
            try:
                if held[pg.key.key_code(name)]: k.add(d)
            except Exception: pass
        k |= set(self.pads.poll())
        return W.mask_from_keys(''.join(k))

    def touch_now(self):
        pg = self.pg
        if not pg.mouse.get_pressed()[0]: return 0
        mx, my = pg.mouse.get_pos(); W_, H_ = self.size()
        if self.wide_img is not None:                                  # wide battle view: the DS touch screen is its middle 256 columns
            (x, y, w, h), k = wide_rect(self.st, W_, H_); dx = (mx - x) / k - WB.OX; dy = (my - y) / k
            if 0 <= dx < 256 and 0 <= dy < 192: return 0x10000 | (int(dy) << 8) | int(dx)
            return 0
        for i, (x, y, w, h) in screens_rect(self.st, W_, H_):
            if i == 1 and x <= mx < x + w and y <= my < y + h:
                return 0x10000 | (min(191, int((my - y) * 192 / h)) << 8) | min(255, int((mx - x) * 256 / w))
        return 0

    def cheat_word(self):
        c = self.st['cheats']; w = (1 if c['hp'] else 0) | (2 if c['pp'] else 0) | ((c['exp'] & 3) << 2) | self.oneshot
        self.oneshot = 0; return w

    def step(self, show=True):
        ms, mt = self.mods.mute_bits()
        hi = self.st.get('res3d', 1) > 1 and not self.hi.err
        wide = self.st.get('wide', True) and not self.hi.err
        want = hi or (wide and (self.wb.on or (self.hdr is not None and WB.is_battle_frame(self.hdr))))
        self.w.send(self.keys_now(), self.touch_now(), self.flags | (0 if show else 4) | (8 if want else 0), self.cheat_word(), ms, mt); self.flags = 0
        r = self.w.recv(self.hi); h = r['hdr']; self.hdr = h
        won = self.wb.update(h, r['rgb'][0] if 'rgb' in r else None) if wide else False
        if not won: self.wide_img = None
        self.ingame.update(h)
        seq = self.cat.seq(h[8]) if h[9] else None; strm = self.cat.strm(h[16]) if h[17] else None
        now = (strm or seq).key() if (strm or seq) else None
        if now != self.playing_now:                                    # wide/logs/songs.txt: which song plays when (to map songs to areas)
            try:
                with open(os.path.join(HERE, 'logs', 'songs.txt'), 'a', encoding='utf-8') as f:
                    f.write('%s frame %d: %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), h[1], (self.cat.by_key[now].name + ' (' + now + ')') if now else 'no music'))
            except Exception: pass
        self.playing_now = now
        if 'rgb' in r:
            self.last = r['rgb']; self.hi_img = None
            mb = h[7] & 0xFFFF; bright = ((mb >> 14) & 3) in (1, 2) and (mb & 0x1F) > 0     # a master-brightness fade: 1x 3D for those frames
            if won and 'blk' in r:
                self.draw_wide(r['blk'], h, mb if bright else 0)
            elif won: self.wide_img = None
            if 'blk' in r and hi and not bright and self.wide_img is None:
                ea = 0 if (h[4] & 0x8000) else 1                          # engine A (the 3D) is on the top screen when POWCNT1 bit 15 is set
                img = self.hi.frame(r['blk'], self.last[ea], self.st['res3d'])
                if img is not None: self.hi_img = (ea, img)
        return r

    def draw_wide(self, blk, h, mb):
        """The battle view WB.WW wide at the 3D resolution, and the top screen's panels."""
        S = self.st.get('res3d', 1); fin = self.last[1]
        fw, uw, mw = WB.WideBattle.compose(fin, blk['und'], blk['mask'])
        img = self.hi.frame(blk, fin, S, wide=(WB.WW, WB.OX, fw, uw, mw))
        if img is None: self.wide_img = None; return
        if mb:                                                          # a master-brightness fade: the 2D has it already, the 3D not
            m = np.repeat(np.repeat(mw.astype(bool), S, 0), S, 1); f = min(16, mb & 0x1F) / 16.0; px = img[m][:, :3].astype(np.float32)
            px = px + (255 - px) * f if (mb >> 14) & 3 == 1 else px * (1 - f)
            img[m, :3] = px.astype(np.uint8)
        self.wide_img = img; self.wb.cut_panels(self.last[0])

    # ---- drawing --------------------------------------------------------------------------------------------------------
    def texture(self, key, w, h):
        from pygame._sdl2 import video as V
        k = (key, w, h, self.st['filter'])
        t = self.tex.get(k)
        if t is None:
            for kk in [x for x in self.tex if x[0] == key]: del self.tex[kk]
            t = self.tex[k] = V.Texture(self.ren, (w, h), streaming=True, scale_quality=1 if self.st['filter'] == 'smooth' else 0)
        return t

    def draw(self):
        pg = self.pg; ren = self.ren; W_, H_ = self.size()
        ren.draw_color = (0, 0, 0, 255); ren.clear()
        if self.wide_img is not None:
            (vx, vy, vw, vh), k = wide_rect(self.st, W_, H_); a = self.wide_img; sh = a.shape
            t = self.texture('wide', sh[1], sh[0]); t.update(pg.image.frombuffer(a.data, (sh[1], sh[0]), 'BGRA')); t.draw(dstrect=(vx, vy, vw, vh))
            for j, (p, (px, py, pw, ph), kind) in enumerate(self.wb.panels):
                surf = pg.image.frombuffer(p.data, (p.shape[1], p.shape[0]), 'RGB'); t = self.texture('panel_' + kind, p.shape[1], p.shape[0])
                t.update(surf); t.alpha = 235; t.blend_mode = 1; r = (int(vx + px * k), int(vy + py * k), int(pw * k), int(ph * k)); t.draw(dstrect=r)
                ren.draw_color = (20, 40, 90, 255); ren.draw_rect(r)
        elif self.last is not None:
            for i, (x, y, w, h) in screens_rect(self.st, W_, H_):
                if self.hi_img is not None and self.hi_img[0] == i:
                    a = self.hi_img[1]; sh = a.shape; surf = pg.image.frombuffer(a.data, (sh[1], sh[0]), 'BGRA')
                else:
                    a = np.ascontiguousarray(self.last[i]); surf = pg.image.frombuffer(a.data, (256, 192), 'RGB')
                t = self.texture('s%d' % i, surf.get_width(), surf.get_height()); t.update(surf); t.draw(dstrect=(x, y, w, h))
        menu = self.menu is not None or (self.osd and time.time() < self.osd_t)
        if menu:
            from pygame._sdl2 import video as V
            self.screen = scr = pg.Surface((W_, H_), pg.SRCALPHA)
            if self.menu == 'music': self.mmenu.draw(pg, scr, self.playing_now)
            elif self.menu == 'gfx': self.draw_gfx()
            elif self.menu == 'cheats': self.draw_cheats()
            if self.osd and time.time() < self.osd_t:
                f = pg.font.Font(None, max(22, H_ // 30)); t = f.render(self.osd, True, (255, 255, 255)); b = pg.Surface((t.get_width() + 20, t.get_height() + 10), pg.SRCALPHA); b.fill((0, 0, 0, 170))
                scr.blit(b, (10, H_ - b.get_height() - 10)); scr.blit(t, (20, H_ - b.get_height() - 5))
            ot = V.Texture.from_surface(ren, scr); ot.blend_mode = 1; ot.draw()
        ren.present()

    def gfx_items(self):
        st = self.st
        r3 = RES3D_LABEL[st['res3d']] if not self.hi.err else 'not available (%s)' % self.hi.err[:40]
        return [('Screens', LAYOUT_LABEL[st['layout']]), ('Scaling', SCALE_LABEL[st['scale']]), ('Filter', FILTER_LABEL[st['filter']]),
                ('3D resolution', r3), ('Wide battles', ('On (16:9)' if st.get('wide', True) else 'Off (DS screens)') if not self.hi.err else 'not available'), ('VSync', ('On' if self.vsync_on else 'On (not available)') if st.get('vsync', True) else 'Off'),
                ('Window', 'Fullscreen' if st['fullscreen'] else 'Windowed'),
                ('Emulator CPU', ('Fast (JIT)' if st.get('jit') else 'Accurate (interpreter)') + ('' if bool(st.get('jit')) == self.jit_started else '  - restart to apply')),
                ('Back', '')]

    def draw_gfx(self):
        pg = self.pg; scr = self.screen; W_, H_ = scr.get_size(); f = pg.font.Font(None, max(24, H_ // 26)); lh = f.get_linesize() + 8
        items = self.gfx_items(); bw, bh = min(W_ - 40, 720), lh * (len(items) + 2) + 20; x0, y0 = (W_ - bw) // 2, (H_ - bh) // 2
        p = pg.Surface((bw, bh), pg.SRCALPHA); p.fill((12, 16, 40, 235)); scr.blit(p, (x0, y0)); pg.draw.rect(scr, (90, 140, 255), (x0, y0, bw, bh), 2)
        scr.blit(f.render('Display  (F1)', True, (255, 214, 60)), (x0 + 20, y0 + 12)); self.gfx_rows = []
        for i, (k, v) in enumerate(items):
            y = y0 + 20 + lh * (i + 1); r = pg.Rect(x0 + 10, y - 4, bw - 20, lh); self.gfx_rows.append(r)
            if i == self.gsel: pg.draw.rect(scr, (48, 70, 150), r, border_radius=4)
            scr.blit(f.render(k, True, (235, 240, 255)), (x0 + 24, y)); scr.blit(f.render(v, True, (180, 200, 255)), (x0 + bw // 2, y))

    # ---- F2: cheats and party stats --------------------------------------------------------------------------------------
    EXP_LABEL = ('Off', 'x2', 'x4', 'x8')
    def cheat_items(self):
        c = self.st['cheats']
        return [('Infinite HP (whole party)', 'On' if c['hp'] else 'Off'), ('Infinite PP (whole party)', 'On' if c['pp'] else 'Off'),
                ('EXP gained', self.EXP_LABEL[c['exp'] & 3]), ('Add 500 EXP', 'press'), ('Add 5,000 EXP', 'press'),
                ('Set rings to 99,999', 'press'), ('Back', '')]

    def cheat_change(self, i, d=1):
        c = self.st['cheats']
        if i == 0: c['hp'] = not c['hp']
        elif i == 1: c['pp'] = not c['pp']
        elif i == 2: c['exp'] = (c['exp'] + d) % 4
        elif i == 3: self.oneshot |= 5 << 8; self.say('+500 EXP (levels are awarded by the game after the next battle)')
        elif i == 4: self.oneshot |= 50 << 8; self.say('+5,000 EXP (levels are awarded by the game after the next battle)')
        elif i == 5: self.oneshot |= 16; self.say('Rings set to 99,999')
        elif i == 6: self.menu = None
        save_settings(self.st)

    NAMES = {0: 'Sonic', 1: 'Knuckles', 2: 'Tails', 3: 'Amy', 4: 'Shadow', 5: 'Rouge', 6: 'Big', 7: 'Cream', 8: 'Omega', 9: 'Eggman', 27: 'Shade'}   # creatures.gda rows (worker hdr[54..57])
    def draw_cheats(self):
        pg = self.pg; scr = self.screen; W_, H_ = scr.get_size(); f = pg.font.Font(None, max(22, H_ // 30)); sm = pg.font.Font(None, max(18, H_ // 38))
        lh = f.get_linesize() + 6; items = self.cheat_items()
        bw = min(W_ - 40, 900); bh = min(H_ - 40, lh * (len(items) + 2) + sm.get_linesize() * 8 + 40); x0, y0 = (W_ - bw) // 2, (H_ - bh) // 2
        p = pg.Surface((bw, bh), pg.SRCALPHA); p.fill((12, 16, 40, 235)); scr.blit(p, (x0, y0)); pg.draw.rect(scr, (90, 140, 255), (x0, y0, bw, bh), 2)
        scr.blit(f.render('Cheats and party  (F2)', True, (255, 214, 60)), (x0 + 20, y0 + 12)); self.cheat_rows = []
        y = y0 + 20 + lh
        for i, (k, v) in enumerate(items):
            r = pg.Rect(x0 + 10, y - 4, bw - 20, lh); self.cheat_rows.append(r)
            if i == self.csel: pg.draw.rect(scr, (48, 70, 150), r, border_radius=4)
            scr.blit(f.render(k, True, (235, 240, 255)), (x0 + 24, y))
            scr.blit(f.render(v, True, (120, 230, 140) if v in ('On', 'x2', 'x4', 'x8') else (180, 200, 255)), (x0 + bw * 3 // 5, y)); y += lh
        y += 8; h = self.hdr
        if h is None: return
        scr.blit(sm.render('Party EXP %s     Rings %s' % (format(h[48], ','), format(h[49], ',') if h[49] >= 0 else '-'), True, (255, 214, 60)), (x0 + 24, y)); y += sm.get_linesize() + 4
        for k in range(4):
            if h[32 + 4 * k] < 0: continue
            st = h[50 + k] & 0xFFFFFFFF; nm = self.NAMES.get(h[54 + k], 'Member %d' % (k + 1))
            t = '%-8s  HP %d/%d   PP %d/%d   Atk %d  Def %d  Spd %d  Lck %d' % (nm, h[32 + 4 * k], h[33 + 4 * k], h[34 + 4 * k], h[35 + 4 * k], st & 255, (st >> 8) & 255, (st >> 16) & 255, st >> 24)
            scr.blit(sm.render(t, True, (235, 240, 255)), (x0 + 24, y)); y += sm.get_linesize() + 2

    def gfx_change(self, i, d=1):
        st = self.st; cyc = lambda seq, v: seq[(seq.index(v) + d) % len(seq)]
        if i == 0: st['layout'] = cyc(LAYOUTS, st['layout'])
        elif i == 1: st['scale'] = cyc(SCALES, st['scale'])
        elif i == 2: st['filter'] = cyc(FILTERS, st['filter'])
        elif i == 3: st['res3d'] = cyc(RES3D, st['res3d']); self.hi.err = None
        elif i == 4: st['wide'] = not st.get('wide', True); self.hi.err = None
        elif i == 5: st['vsync'] = not st.get('vsync', True); self.open_window()
        elif i == 6: st['fullscreen'] = not st['fullscreen']; self.open_window()
        elif i == 7: st['jit'] = not st.get('jit'); self.say('Emulator CPU: %s from the next start' % ('Fast (JIT)' if st['jit'] else 'Accurate'))
        elif i == 8: self.menu = None
        save_settings(st)

    # ---- events ---------------------------------------------------------------------------------------------------------
    def handle(self, ev):
        pg = self.pg
        self.pads.handle(ev)
        if ev.type == pg.QUIT: return 'quit'
        if ev.type in (getattr(pg, 'WINDOWSIZECHANGED', -1), getattr(pg, 'WINDOWRESIZED', -2)) and not self.st['fullscreen']:
            self.st['window'] = list(self.win.size); save_settings(self.st)
        if ev.type == pg.KEYDOWN:
            k = ev.key
            if self.menu == 'music':
                if self.mmenu.key(pg, k, ev.mod) == 'close': self.menu = None
                return None
            if self.menu == 'gfx':
                n = len(self.gfx_items())
                if k in (pg.K_ESCAPE, pg.K_F1): self.menu = None
                elif k == pg.K_UP: self.gsel = (self.gsel - 1) % n
                elif k == pg.K_DOWN: self.gsel = (self.gsel + 1) % n
                elif k in (pg.K_RETURN, pg.K_RIGHT, pg.K_SPACE): self.gfx_change(self.gsel, 1)
                elif k == pg.K_LEFT: self.gfx_change(self.gsel, -1)
                return None
            if self.menu == 'cheats':
                n = len(self.cheat_items())
                if k in (pg.K_ESCAPE, pg.K_F2): self.menu = None
                elif k == pg.K_UP: self.csel = (self.csel - 1) % n
                elif k == pg.K_DOWN: self.csel = (self.csel + 1) % n
                elif k in (pg.K_RETURN, pg.K_RIGHT, pg.K_SPACE): self.cheat_change(self.csel, 1)
                elif k == pg.K_LEFT: self.cheat_change(self.csel, -1)
                return None
            if k == pg.K_ESCAPE: return 'quit'
            if k == pg.K_F2: self.menu = 'cheats'; self.csel = 0
            if k == pg.K_F1: self.menu = 'gfx'; self.gsel = 0
            elif k == pg.K_F3: self.menu = 'music'; self.mmenu.msg = ''
            elif k == pg.K_F5: self.flags |= 1; self.say('State saved')
            elif k == pg.K_F7: self.flags |= 2; self.ingame.stop_all(); self.say('State loaded')
            elif k == pg.K_F11: self.st['fullscreen'] = not self.st['fullscreen']; self.open_window(); save_settings(self.st)
            elif k == pg.K_F12: self.screenshot()
        if ev.type == pg.MOUSEBUTTONDOWN and self.menu == 'music' and ev.button in (1, 3):
            if self.mmenu.click(ev.pos, ev.button) == 'close': self.menu = None
        if ev.type == pg.MOUSEBUTTONDOWN and self.menu == 'gfx' and ev.button == 1:
            for i, r in enumerate(getattr(self, 'gfx_rows', [])):
                if r.collidepoint(ev.pos): self.gsel = i; self.gfx_change(i, 1)
        if ev.type == pg.MOUSEBUTTONDOWN and self.menu == 'cheats' and ev.button == 1:
            for i, r in enumerate(getattr(self, 'cheat_rows', [])):
                if r.collidepoint(ev.pos): self.csel = i; self.cheat_change(i, 1)
        if ev.type == pg.MOUSEWHEEL and self.menu == 'music': self.mmenu.wheel(ev.y)
        return None

    def screenshot(self):
        if self.last is None: return
        from PIL import Image
        d = os.path.join(ROOT, 'screenshots'); os.makedirs(d, exist_ok=True); p = os.path.join(d, time.strftime('chron_%Y%m%d_%H%M%S.png'))
        Image.fromarray(np.concatenate([self.last[0], self.last[1]], 0)).save(p)
        if self.wide_img is not None: Image.fromarray(self.wide_img[..., [2, 1, 0]]).save(p[:-4] + '_wide.png')
        if self.hi_img is not None: Image.fromarray(self.hi_img[1][..., [2, 1, 0]]).save(p[:-4] + '_3d_%dx.png' % self.st['res3d'])
        self.say('Screenshot: ' + p)

    def run(self):
        pg = self.pg; clock = pg.time.Clock()
        try:
            while True:
                for ev in pg.event.get():
                    if self.handle(ev) == 'quit': return
                for e in self.pads.take_edges():
                    if self.menu == 'music':
                        if self.mmenu.pad(e) == 'close': self.menu = None
                    elif self.menu == 'cheats':
                        n = len(self.cheat_items())
                        if e == 'up': self.csel = (self.csel - 1) % n
                        elif e == 'down': self.csel = (self.csel + 1) % n
                        elif e in ('ok', 'right'): self.cheat_change(self.csel, 1)
                        elif e == 'left': self.cheat_change(self.csel, -1)
                        elif e == 'toggle': self.menu = None
                    elif e == 'toggle': self.menu = 'music'
                    elif e == 'gfx': self.menu = 'gfx' if self.menu != 'gfx' else None
                if self.menu is None:
                    ff = pg.key.get_pressed()[pg.K_TAB]
                    for j in range(4 if ff else 1):
                        r = self.step(show=(j == (3 if ff else 0)))
                        n = len(r['pcm']) // 4
                        if not ff: self.audio.push(mix(r['pcm'], self.ingame.render(n)))
                        else: self.ingame.render(n)
                else:                                                   # paused: the menu's preview is the only sound
                    n = self.audio.rate // 60
                    if self.audio.backlog() < self.audio.rate // 10:
                        self.audio.push(mix(b'', self.preview.render(n)))
                self.draw()
                if self.vsync_on and self.hz60: clock.tick()           # paced by the display (VSync, 60 Hz)
                else: clock.tick(60)
        finally:
            self.preview.stop(); self.w.close()


def main():
    ap = argparse.ArgumentParser(description='Sonic Chronicles on PC (SonicChroniclesWide)')
    ap.add_argument('rom', nargs='?'); ap.add_argument('--exe'); ap.add_argument('--musiclog', action='store_true')
    a = ap.parse_args()
    App(a).run()


if __name__ == '__main__':
    main()
