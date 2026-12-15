"""dsmusic.py - the original DS songs, played from the user's ROM (native/dsmusic: SSEQ sequencer + STRM streams)."""
import ctypes, os, sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB = None

def lib():
    global _LIB
    if _LIB is None:
        name = 'dsmusic.dll' if sys.platform == 'win32' else 'dsmusic.so'
        L = ctypes.CDLL(os.path.join(_HERE, 'native', name))
        P, I = ctypes.c_char_p, ctypes.c_int
        L.dsm_open_seq.restype = ctypes.c_void_p; L.dsm_open_seq.argtypes = [P, I, P, I, P, I, P, I, P, I, P, I, I, I]
        L.dsm_open_strm.restype = ctypes.c_void_p; L.dsm_open_strm.argtypes = [P, I, I]
        L.dsm_render.restype = I; L.dsm_render.argtypes = [ctypes.c_void_p, ctypes.c_void_p, I, I]
        L.dsm_set_var.argtypes = [ctypes.c_void_p, I, I]
        L.dsm_position.restype = ctypes.c_double; L.dsm_position.argtypes = [ctypes.c_void_p]
        L.dsm_close.argtypes = [ctypes.c_void_p]
        _LIB = L
    return _LIB


class OriginalSong:
    """One song from the sound archive, rendered as it plays on the DS. render(n, rate) -> bytes (s16 stereo), b'' at the end."""
    def __init__(self, sdat, song):
        L = lib(); self.song = song; self.h = None
        if song.type == 'SEQ':
            seq = sdat.file(song.fat)
            bfid, warcs = sdat.bank_info(song.bank)
            bank = sdat.file(bfid)
            wa = [sdat.file(sdat.wavearc_file(w)) for w in warcs][:4]
            wa += [b''] * (4 - len(wa))
            self.h = L.dsm_open_seq(seq, len(seq), bank, len(bank), wa[0], len(wa[0]), wa[1], len(wa[1]), wa[2], len(wa[2]), wa[3], len(wa[3]),
                                    song.vol, sdat.player_mask(song.player))
        else:
            b = sdat.file(song.fat); self.h = L.dsm_open_strm(b, len(b), song.vol)
        if not self.h: raise RuntimeError('cannot open %s' % song.name)

    def render(self, frames, rate=48000):
        buf = ctypes.create_string_buffer(frames * 4)
        n = lib().dsm_render(self.h, buf, frames, rate)
        return buf.raw[:n * 4]

    def position(self): return lib().dsm_position(self.h)

    def close(self):
        if self.h: lib().dsm_close(self.h); self.h = None
    __del__ = close


if __name__ == '__main__':   # render songs to WAV for checking: dsmusic.py ROM OUTDIR [seconds] [name ...]
    import wave, sdat as S
    rom, out = sys.argv[1], sys.argv[2]; secs = float(sys.argv[3]) if len(sys.argv) > 3 else 30; want = set(sys.argv[4:])
    sd = S.Sdat(open(rom, 'rb').read()); os.makedirs(out, exist_ok=True)
    for s in sd.songs():
        if want and s.name not in want: continue
        o = OriginalSong(sd, s); pcm = o.render(int(secs * 48000))
        with wave.open(os.path.join(out, s.name + '.wav'), 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(pcm)
        import numpy as np; a = np.frombuffer(pcm, '<i2').astype(np.float32)
        print('%-14s %6.1fs rms %6.0f peak %6d' % (s.name, len(pcm) / 192000, (a ** 2).mean() ** .5 if len(a) else 0, abs(a).max() if len(a) else 0), flush=True)
