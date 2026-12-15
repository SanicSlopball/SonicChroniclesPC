"""workerio.py - start and talk to chronworker (one emulated DS)."""
import os, struct, subprocess, tempfile, atexit, shutil
import numpy as np

BITS = {'A': 0, 'B': 1, 's': 2, 'S': 3, 'r': 4, 'l': 5, 'U': 6, 'D': 7, 'R': 8, 'L': 9, 'x': 10, 'y': 11}
def mask_from_keys(keys):
    m = 0xFFF
    for c in keys:
        if c in BITS: m &= ~(1 << BITS[c])
    return m

def write_songtab(songs, path):
    with open(path, 'w') as f:
        for s in songs: f.write('%s %d %x %x %x %s\n' % ('S' if s.type == 'SEQ' else 'T', s.id, s.rom_off, s.size, s.data_rom, s.name))

class Worker:
    def __init__(self, exe, rom, songs, env=None, log=None):
        self.tmp = tempfile.mkdtemp(prefix='cw_'); atexit.register(shutil.rmtree, self.tmp, True)
        tab = os.path.join(self.tmp, 'songs.txt'); write_songtab(songs, tab)
        e = dict(os.environ, CW_SONGTAB=tab)
        if env: e.update(env)
        self.p = subprocess.Popen([exe, rom], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(log, 'w') if log else None, env=e, bufsize=0)
    def _rd(self, n):
        b = bytearray()
        while len(b) < n:
            c = self.p.stdout.read(n - len(b))
            if not c: raise EOFError('worker stopped')
            b += c
        return bytes(b)
    def send(self, keys=0xFFF, touch=0, flags=0, cheats=0, mute_seq=0, mute_strm=0):
        self.p.stdin.write(struct.pack('<6I', keys, touch, flags, cheats, mute_seq, mute_strm)); self.p.stdin.flush()
    def recv(self, hires=None):
        """One frame. hires: a hires3d.Hires3D that reads the 3D block (hdr[6] bit 2); without one the block is read and dropped."""
        h = struct.unpack('<64i', self._rd(256)); out = {'hdr': h}
        n = struct.unpack('<I', self._rd(4))[0]; out['pcm'] = self._rd(n * 4) if n else b''
        if h[6] & 1: out['rgb'] = np.frombuffer(self._rd(2 * 256 * 192 * 3), np.uint8).reshape(2, 192, 256, 3)
        if h[6] & 4:
            if hires is None:
                import hires3d; hires = self._drop = getattr(self, '_drop', None) or hires3d.Hires3D(lambda m: None)
            out['blk'] = hires.read(self._rd)
        return out
    def close(self):
        try: self.p.stdin.write(struct.pack('<6I', 0xFFFFFFFF, 0, 0, 0, 0, 0)); self.p.stdin.flush(); self.p.wait(timeout=3)
        except Exception: self.p.kill()
