"""musicmenu.py - the F3 Music menu: every song of the game, its original, and its replacement.

  Up / Down or mouse      choose a song            Enter        play / stop the original (rendered from your ROM)
  Space                   play / stop the replacement   Tab      switch between original and replacement
  L                       choose a file (MP3, OGG, WAV)   Delete   remove the replacement
  U                       use the replacement in the game on / off
  [  ]                    loop start / loop end at the replacement's current play position;  \\  clear the loop
  Left / Right            this song's replacement volume;  - / +   all replacements;  R   all replacements on / off
  Esc or F3               back to the game
The game is paused while the menu is open. Choices are saved at once (wide/mods/music/music.json)."""
import os, sys

COL_BG = (12, 16, 40, 235); COL_EDGE = (90, 140, 255); COL_SEL = (48, 70, 150); COL_TXT = (235, 240, 255); COL_DIM = (150, 160, 190)
COL_ON = (120, 230, 140); COL_WARN = (255, 170, 120); COL_HEAD = (255, 214, 60)


def pick_file(title='Choose a replacement track', start=None, hwnd=None, rom=False):
    """Native file dialog. Windows: the system Open dialog (owned by the game window); elsewhere tkinter. Returns a path or None."""
    flt = 'DS ROM (*.nds)\0*.nds\0All files (*.*)\0*.*\0\0' if rom else 'Audio files (*.mp3;*.ogg;*.wav)\0*.mp3;*.ogg;*.wav\0All files (*.*)\0*.*\0\0'
    if sys.platform == 'win32':
        import ctypes, ctypes.wintypes as W
        class OFN(ctypes.Structure):
            _fields_ = [('lStructSize', W.DWORD), ('hwndOwner', W.HWND), ('hInstance', W.HINSTANCE), ('lpstrFilter', W.LPCWSTR),
                        ('lpstrCustomFilter', W.LPWSTR), ('nMaxCustFilter', W.DWORD), ('nFilterIndex', W.DWORD), ('lpstrFile', W.LPWSTR),
                        ('nMaxFile', W.DWORD), ('lpstrFileTitle', W.LPWSTR), ('nMaxFileTitle', W.DWORD), ('lpstrInitialDir', W.LPCWSTR),
                        ('lpstrTitle', W.LPCWSTR), ('Flags', W.DWORD), ('nFileOffset', W.WORD), ('nFileExtension', W.WORD),
                        ('lpstrDefExt', W.LPCWSTR), ('lCustData', W.LPARAM), ('lpfnHook', ctypes.c_void_p), ('lpTemplateName', W.LPCWSTR),
                        ('pvReserved', ctypes.c_void_p), ('dwReserved', W.DWORD), ('FlagsEx', W.DWORD)]
        buf = ctypes.create_unicode_buffer(4096)
        o = OFN(); o.lStructSize = ctypes.sizeof(OFN); o.hwndOwner = hwnd or 0; o.lpstrFilter = flt; o.lpstrFile = ctypes.cast(buf, W.LPWSTR)
        o.nMaxFile = 4096; o.lpstrTitle = title; o.lpstrInitialDir = start; o.Flags = 0x00001000 | 0x00000800 | 0x00000008   # FILEMUSTEXIST | PATHMUSTEXIST | NOCHANGEDIR
        return buf.value if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(o)) else None
    try:
        import tkinter, tkinter.filedialog as fd
        r = tkinter.Tk(); r.withdraw()
        ft = [('DS ROM', '*.nds')] if rom else [('Audio files', '*.mp3 *.ogg *.wav')]
        p = fd.askopenfilename(title=title, initialdir=start, filetypes=ft + [('All files', '*.*')]); r.destroy()
        return p or None
    except Exception:
        return None


def _fmt(t): return '%d:%04.1f' % (int(t) // 60, t - 60 * (int(t) // 60))


class MusicMenu:
    def __init__(self, catalog, mods, preview, ingame, log=print):
        self.cat = catalog; self.mods = mods; self.pv = preview; self.ig = ingame; self.log = log
        self.sel = 0; self.top = 0; self.msg = ''; self.rows = []; self.buttons = []; self.now = None; self.hwnd = None
        self.last_dir = None

    # ---- actions --------------------------------------------------------------------------------------------------------
    def song(self): return self.cat.songs[self.sel]

    def toggle(self, kind):
        s = self.song()
        if self.pv.playing(s, kind): self.pv.stop(); self.msg = ''; return
        if kind == 'repl' and not self.mods.file(s): self.msg = 'No replacement for %s yet: press L to choose a file.' % s.name; return
        if not self.pv.play(s, kind): self.msg = 'Cannot play: %s' % self.pv.err
        else: self.msg = ''

    def choose(self):
        s = self.song(); was = self.pv.playing()
        if was: self.pv.stop()
        p = pick_file('Replacement for %s (%s)' % (s.name, s.key()), self.last_dir, self.hwnd)
        if not p: self.msg = 'No file chosen.'; return
        self.last_dir = os.path.dirname(p)
        if os.path.splitext(p)[1].lower() not in ('.mp3', '.ogg', '.wav'): self.msg = 'Use an MP3, OGG or WAV file.'; return
        self.mods.set_file(s, p)
        if self.pv.play(s, 'repl'): self.msg = '%s now plays %s. Playing it.' % (s.name, os.path.basename(p))
        else: self.mods.clear(s); self.msg = 'Cannot read %s: %s' % (os.path.basename(p), self.pv.err)

    def remove(self):
        s = self.song()
        if self.pv.playing(s, 'repl'): self.pv.stop()
        if self.mods.cfg['songs'].get(s.key(), {}).get('file'): self.mods.clear(s); self.msg = 'Replacement removed from %s.' % s.name
        elif self.mods.folder_file(s): self.msg = '%s comes from mods/music (%s): delete or rename that file.' % (s.name, os.path.basename(self.mods.folder_file(s)))
        else: self.msg = '%s has no replacement.' % s.name

    def use_toggle(self):
        s = self.song()
        if not self.mods.file(s): self.msg = 'Choose a file first (L).'; return
        e = self.mods.entry(s); e['use'] = not e.get('use', True); self.mods.save()
        self.msg = '%s: %s in the game.' % (s.name, 'replacement' if e['use'] else 'original')

    def loop_mark(self, which):
        s = self.song()
        if not self.pv.playing(s, 'repl'): self.msg = 'Play the replacement (Space), then mark the loop while it plays.'; return
        e = self.mods.entry(s); t = round(self.pv.seconds(), 3)
        p = self.mods.file(s); ls, le = self.mods.loop(s, p)
        if which == 'start': e['loop_start'] = t; e.setdefault('loop_end', le)
        else: e['loop_end'] = t; e.setdefault('loop_start', ls or 0.0)
        if e.get('loop_end') is not None and e.get('loop_start') is not None and e['loop_end'] <= e['loop_start']: e.pop('loop_end')
        if e.get('loop_end') is None: e.pop('loop_end', None)
        self.mods.save(); self.msg = 'Loop %s at %s.' % (which, _fmt(t))
        self.pv.play(s, 'repl')

    def loop_clear(self):
        s = self.song(); e = self.mods.entry(s); e.pop('loop_start', None); e.pop('loop_end', None); self.mods.save(); self.msg = 'Loop cleared (whole file).'

    def gain(self, d):
        s = self.song(); e = self.mods.entry(s); e['gain'] = round(max(0.0, min(2.0, float(e.get('gain', 1.0)) + d)), 2); self.mods.save()
        self.msg = '%s replacement volume %d%%' % (s.name, round(e['gain'] * 100))

    def master(self, d):
        self.mods.cfg['volume'] = round(max(0.0, min(1.5, float(self.mods.cfg.get('volume', 0.8)) + d)), 2); self.mods.save()
        self.msg = 'All replacements: volume %d%%' % round(self.mods.cfg['volume'] * 100)

    # ---- input ----------------------------------------------------------------------------------------------------------
    def key(self, pg, k, mod=0):
        """Returns 'close' to leave the menu."""
        n = len(self.cat.songs)
        if k in (pg.K_ESCAPE, pg.K_F3): self.pv.stop(); return 'close'
        if k == pg.K_UP: self.sel = (self.sel - 1) % n
        elif k == pg.K_DOWN: self.sel = (self.sel + 1) % n
        elif k == pg.K_PAGEUP: self.sel = max(0, self.sel - 8)
        elif k == pg.K_PAGEDOWN: self.sel = min(n - 1, self.sel + 8)
        elif k in (pg.K_RETURN, pg.K_KP_ENTER): self.toggle('orig')
        elif k == pg.K_SPACE: self.toggle('repl')
        elif k == pg.K_TAB:
            if self.pv.playing(): self.toggle('repl' if self.pv.kind == 'orig' else 'orig')
            else: self.toggle('orig')
        elif k in (pg.K_l, pg.K_o): self.choose()
        elif k in (pg.K_DELETE, pg.K_BACKSPACE): self.remove()
        elif k == pg.K_u: self.use_toggle()
        elif k == pg.K_LEFTBRACKET: self.loop_mark('start')
        elif k == pg.K_RIGHTBRACKET: self.loop_mark('end')
        elif k == pg.K_BACKSLASH: self.loop_clear()
        elif k == pg.K_LEFT: self.gain(-0.05)
        elif k == pg.K_RIGHT: self.gain(0.05)
        elif k in (pg.K_MINUS, pg.K_KP_MINUS): self.master(-0.05)
        elif k in (pg.K_EQUALS, pg.K_PLUS, pg.K_KP_PLUS): self.master(0.05)
        elif k == pg.K_r:
            self.mods.cfg['enabled'] = not self.mods.cfg.get('enabled', True); self.mods.save()
            self.msg = 'Replacements in the game: %s' % ('on' if self.mods.cfg['enabled'] else 'off (all originals)')
        return None

    def pad(self, edge):
        n = len(self.cat.songs)
        if edge == 'up': self.sel = (self.sel - 1) % n
        elif edge == 'down': self.sel = (self.sel + 1) % n
        elif edge == 'ok': self.toggle('orig')
        elif edge in ('left', 'right'): self.toggle('repl')
        elif edge == 'toggle': self.pv.stop(); return 'close'
        return None

    def click(self, pos, button=1):
        for r, i in self.rows:
            if r.collidepoint(pos):
                if button == 1 and i == self.sel: self.toggle('orig')
                self.sel = i; return None
        for r, act in self.buttons:
            if r.collidepoint(pos): return act()
        return None

    def wheel(self, dy):
        self.sel = max(0, min(len(self.cat.songs) - 1, self.sel - dy))

    # ---- drawing --------------------------------------------------------------------------------------------------------
    def draw(self, pg, screen, playing_now=None):
        W, H = screen.get_size(); fs = max(14, min(26, H // 34)); font = pg.font.Font(None, fs + 4); small = pg.font.Font(None, fs)
        big = pg.font.Font(None, int(fs * 1.6)); lh = font.get_linesize() + 2
        pw, ph = min(W - 20, max(760, int(W * 0.9))), H - 20; x0, y0 = (W - pw) // 2, 10
        panel = pg.Surface((pw, ph), pg.SRCALPHA); panel.fill(COL_BG); screen.blit(panel, (x0, y0)); pg.draw.rect(screen, COL_EDGE, (x0, y0, pw, ph), 2)
        y = y0 + 10
        screen.blit(big.render('Music  (F3)', True, COL_HEAD), (x0 + 16, y))
        on = self.mods.cfg.get('enabled', True)
        st = 'Replacements in game: %s (R)    All replacements volume: %d%% (- / +)' % ('ON' if on else 'OFF', round(self.mods.cfg.get('volume', 0.8) * 100))
        screen.blit(font.render(st, True, COL_ON if on else COL_WARN), (x0 + pw - 16 - font.size(st)[0], y + 6)); y += big.get_linesize() + 6
        cols = [16, 0.29, 0.43, 0.66, 0.86]                               # name, type, where, replacement, state (fractions of the width)
        cx = [x0 + 16] + [x0 + int(pw * c) for c in cols[1:]]
        for t, xx in zip(('Song', 'File name', 'Plays in', 'Replacement', 'In game'), cx): screen.blit(small.render(t, True, COL_DIM), (xx, y))
        y += small.get_linesize() + 2
        bottom = y0 + ph - 4 * lh - 14; vis = max(4, (bottom - y) // lh)
        if self.sel < self.top: self.top = self.sel
        if self.sel >= self.top + vis: self.top = self.sel - vis + 1
        self.rows = []
        for i in range(self.top, min(len(self.cat.songs), self.top + vis)):
            s = self.cat.songs[i]; r = pg.Rect(x0 + 8, y - 1, pw - 16, lh); self.rows.append((r, i))
            if i == self.sel: pg.draw.rect(screen, COL_SEL, r, border_radius=4)
            import music; name = music.title(s); mark = '  ♪' if self.pv.playing(s) else ''
            while font.size(name + mark)[0] > cx[1] - cx[0] - 8 and len(name) > 6: name = name[:-4] + '...'
            screen.blit(font.render(name + mark, True, COL_TXT), (cx[0], y))
            screen.blit(font.render(s.name, True, COL_DIM), (cx[1], y))
            where = music.WHERE.get(s.name, '')
            while font.size(where)[0] > cx[3] - cx[2] - 8 and len(where) > 6: where = where[:-4] + '...'
            screen.blit(font.render(where, True, COL_DIM), (cx[2], y))
            p = self.mods.file(s); miss = self.mods.missing(s)
            if p: rt, rc = os.path.basename(p), COL_ON
            elif miss: rt, rc = 'missing: ' + os.path.basename(miss), COL_WARN
            else: rt, rc = '-', COL_DIM
            while font.size(rt)[0] > cx[4] - cx[3] - 10 and len(rt) > 6: rt = rt[:-5] + '...'
            screen.blit(font.render(rt, True, rc), (cx[3], y))
            used = self.mods.used(s)
            stt = ('replacement' if used else 'original') + ('  ▶' if playing_now == s.key() else '')
            screen.blit(font.render(stt, True, COL_ON if used else COL_DIM), (cx[4], y))
            y += lh
        # selected song details + buttons
        s = self.song(); y = bottom + 4
        p = self.mods.file(s); e = self.mods.cfg['songs'].get(s.key(), {})
        import music; det = '%s   file name %s or %s   %s' % (music.title(s), s.name, s.key(), 'plays once' if s.one_shot else 'loops')
        if p:
            ls, le = self.mods.loop(s, p)
            det += '   |   file: %s   volume %d%%   loop: %s' % (p, round(float(e.get('gain', 1.0)) * 100), ('%s - %s' % (_fmt(ls or 0), _fmt(le) if le else 'end')) if (ls or le) else 'whole file')
        while font.size(det)[0] > pw - 32 and len(det) > 20: det = det[:-6] + '...'
        screen.blit(font.render(det, True, COL_TXT), (x0 + 16, y)); y += lh
        self.buttons = []; bx = x0 + 16
        acts = [('Original (Enter)', lambda: self.toggle('orig'), self.pv.playing(s, 'orig')),
                ('Replacement (Space)', lambda: self.toggle('repl'), self.pv.playing(s, 'repl')),
                ('Choose file... (L)', self.choose, False), ('Remove (Del)', self.remove, False),
                ('In game: %s (U)' % ('replacement' if self.mods.used(s) else 'original'), self.use_toggle, self.mods.used(s)),
                ('Loop start [', lambda: self.loop_mark('start'), False), ('Loop end ]', lambda: self.loop_mark('end'), False),
                ('Back (Esc)', lambda: (self.pv.stop(), 'close')[1], False)]
        for t, fn, hot in acts:
            w = font.size(t)[0] + 20
            if bx + w > x0 + pw - 16: bx = x0 + 16; y += lh + 8
            r = pg.Rect(bx, y, w, lh + 4); pg.draw.rect(screen, (60, 110, 60) if hot else (36, 52, 110), r, border_radius=6); pg.draw.rect(screen, COL_EDGE, r, 1, border_radius=6)
            screen.blit(font.render(t, True, COL_TXT), (bx + 10, y + 3)); self.buttons.append((r, fn)); bx += w + 8
        y += lh + 10
        if self.pv.playing():
            line = 'Playing %s of %s   %s' % ('the original' if self.pv.kind == 'orig' else 'the replacement', self.pv.song.name, _fmt(self.pv.seconds()))
        else: line = self.msg or 'Up/Down choose   Enter original   Space replacement   Tab switch   L choose file   Del remove   U use in game   [ ] loop   Left/Right volume'
        if self.pv.playing() and self.msg: line += '    ' + self.msg
        while small.size(line)[0] > pw - 32 and len(line) > 20: line = line[:-6] + '...'
        screen.blit(small.render(line, True, COL_HEAD if self.pv.playing() else COL_DIM), (x0 + 16, min(y, y0 + ph - small.get_linesize() - 6)))
