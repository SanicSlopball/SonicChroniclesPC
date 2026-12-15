"""hires3d.py - the 3D resolution setting (2x / 3x / 4x): the worker's 3D export drawn again at that scale by native/native3d
(the SonicRushWide renderer, OpenGL), then put back into the DS picture where the 3D layer shows.

Worker block (hdr[6] bit 2): Exp3DState (148 B), u32 n + n x (u32 block, 4096 B) changed texture (0-127) / palette (128-159) blocks,
u32 npolys + npolys x 124 B, mask 256x192 (1 = 3D on top), under-colour 256x192 RGB."""
import ctypes, os, sys
import numpy as np

STATE_SZ, POLY_SZ, W, H = 148, 124, 256, 192
HERE = os.path.dirname(os.path.abspath(__file__))


class Hires3D:
    def __init__(self, log=print):
        self.log = log; self.L = None; self.scale = 0; self.err = None
        self.vram = np.zeros(640 * 1024, np.uint8); self.vdirty = True

    def read(self, rd):
        """Read one block from the worker pipe (rd(n) -> bytes)."""
        st = rd(STATE_SZ); nd = int.from_bytes(rd(4), 'little')
        for _ in range(nd):
            b = int.from_bytes(rd(4), 'little'); d = rd(4096)
            if b < 160: self.vram[b * 4096:(b + 1) * 4096] = np.frombuffer(d, np.uint8)
        if nd: self.vdirty = True
        n = int.from_bytes(rd(4), 'little'); polys = rd(n * POLY_SZ) if n else b''
        mask = np.frombuffer(rd(W * H), np.uint8).reshape(H, W); und = np.frombuffer(rd(W * H * 3), np.uint8).reshape(H, W, 3)
        return {'state': st, 'polys': polys, 'n': n, 'mask': mask, 'und': und}

    def lib(self):
        if self.L is None:
            if sys.platform == 'win32':                                # a broken / missing DLL raises an error here instead of a Windows dialog
                try: ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
                except Exception: pass
            L = ctypes.CDLL(os.path.join(HERE, 'native', 'native3d.dll' if sys.platform == 'win32' else 'native3d.so'))
            L.n3d_info.restype = ctypes.c_char_p; L.n3d_init.argtypes = [ctypes.c_int] * 3
            L.n3d_render.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_void_p]
            L.n3d_hires.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
            self.L = L
        return self.L

    def frame(self, blk, fin, scale, xscroll=0, wide=None):
        """fin: the engine-A screen as shown (192, 256, 3). Returns (192*scale, 256*scale, 4) BGRA, or None (then show fin).
        wide: (width, ox, fin_w, und_w, mask_w) - the widescreen battle view: the 3D drawn width px wide with the DS picture at ox."""
        if self.err: return None
        try:
            L = self.lib(); w = wide[0] if wide else W
            if (self.scale, getattr(self, 'w', W)) != (scale, w):
                r = L.n3d_init(w, H, scale)
                if r != 0: raise RuntimeError('init %d: %s' % (r, L.n3d_info().decode('utf-8', 'replace')))
                if self.scale != scale: self.log('3D resolution %dx: %s' % (scale, L.n3d_info().decode('utf-8', 'replace')))
                self.scale = scale; self.w = w; self.vdirty = True
            st = ctypes.create_string_buffer(blk['state'], STATE_SZ); pp = ctypes.create_string_buffer(blk['polys'], max(1, len(blk['polys'])))
            r = L.n3d_render(st, self.vram.ctypes.data, pp, blk['n'], float(wide[1]) if wide else 0.0, 0.0, 2 | (1 if self.vdirty else 0), None)
            if r < 0: raise RuntimeError('render %d' % r)
            self.vdirty = False
            out = np.empty((H * scale, w * scale, 4), np.uint8)
            if wide: f, u, m = (np.ascontiguousarray(a, np.uint8) for a in wide[2:5]); xscroll = 0
            else: f = np.ascontiguousarray(fin, np.uint8); u = np.ascontiguousarray(blk['und'], np.uint8); m = np.ascontiguousarray(blk['mask'], np.uint8)
            r = L.n3d_hires(f.ctypes.data, u.ctypes.data, m.ctypes.data, int(xscroll), 0, 0, out.ctypes.data)
            if r < 0: raise RuntimeError('hires %d' % r)
            return out
        except Exception as e:
            self.err = str(e); self.log('3D resolution off: %s' % e); return None
