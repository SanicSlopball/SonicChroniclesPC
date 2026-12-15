"""sdat.py - read the Nintendo DS sound archive (SDAT) straight from the user's ROM.

Gives the song table (16 sequences + 10 streams for Sonic Chronicles), each song's banks / wave archives, file bytes and the
ROM offsets of the INFO volume bytes. Nothing is extracted to disk: the jukebox renders from these bytes at run time."""
import struct

MAGIC_SEQ, MAGIC_STRM = b'SSEQ', b'STRM'
# Streams carry a loop flag (victory and you_lose play once); sequences loop in their own data and the game stops them.


class NdsRom:
    """Just enough of the NDS file system: name -> (start, end) in the ROM."""
    def __init__(self, data):
        self.d = data
        self.code = data[12:16].decode('latin1')
        fnt, _fs, fat, _fz = struct.unpack_from('<4I', data, 0x40)
        self.fnt, self.fat = fnt, fat
        self.files = {}
        self._walk(0xF000, '')

    def _walk(self, dirid, path):
        d = self.d
        mo, first, _ = struct.unpack_from('<IHH', d, self.fnt + 8 * (dirid & 0xFFF))
        p, fid = self.fnt + mo, first
        while True:
            t = d[p]; p += 1
            if t == 0: break
            n = t & 0x7F; name = d[p:p + n].decode('latin1'); p += n
            if t & 0x80:
                sub = struct.unpack_from('<H', d, p)[0]; p += 2
                self._walk(sub, path + name + '/')
            else:
                self.files['/' + path + name] = fid; fid += 1

    def range(self, name):
        return struct.unpack_from('<II', self.d, self.fat + 8 * self.files[name])


class Song:
    __slots__ = ('type', 'id', 'name', 'fat', 'rom_off', 'size', 'info_rom', 'vol_rom', 'vol', 'bank', 'cpr', 'ppr', 'player',
                 'pri', 'data_rom', 'one_shot')
    def key(self): return '%s_%02d' % (self.type.lower(), self.id)
    def as_dict(self): return {k: getattr(self, k, None) for k in self.__slots__}


class Sdat:
    def __init__(self, rom_bytes, path='/sound_data.sdat'):
        self.rom = NdsRom(rom_bytes)
        self.base, end = self.rom.range(path)
        self.d = memoryview(rom_bytes)[self.base:end]
        d = self.d
        if bytes(d[:4]) != b'SDAT': raise ValueError('not an SDAT')
        nblk = struct.unpack_from('<H', d, 0x0E)[0]
        symb, _ss, info, _is, fat, _fs = struct.unpack_from('<6I', d, 0x10)
        self.symb_off = symb if nblk == 4 else 0
        self.info_off, self.fat_off = info, fat
        nf = struct.unpack_from('<I', d, fat + 8)[0]
        self.fat = [struct.unpack_from('<II', d, fat + 12 + 16 * i) for i in range(nf)]   # (offset in SDAT, size)
        self.names = {k: self._symb(i) for i, k in enumerate(('seq', 'seqarc', 'bank', 'wavearc', 'player', 'group', 'player2', 'strm'))
                      if self.symb_off}
        self.seq = self._info(0); self.bank = self._info(2); self.wavearc = self._info(3); self.strm = self._info(7); self.player_off = self._info(4)

    # --- tables -------------------------------------------------------------------------------------------------------------
    def _symb(self, rec):
        d = self.d; s = self.symb_off
        if rec in (1,): return []   # SEQARC names are nested; not needed
        o = struct.unpack_from('<I', d, s + 8 + 4 * rec)[0]
        n = struct.unpack_from('<I', d, s + o)[0]
        out = []
        for i in range(n):
            p = struct.unpack_from('<I', d, s + o + 4 + 4 * i)[0]
            if p == 0: out.append(None); continue
            e = bytes(d[s + p:s + p + 64]); out.append(e.split(b'\0')[0].decode('latin1'))
        return out

    def _info(self, rec):
        d = self.d; s = self.info_off
        o = struct.unpack_from('<I', d, s + 8 + 4 * rec)[0]
        n = struct.unpack_from('<I', d, s + o)[0]
        return [(struct.unpack_from('<I', d, s + o + 4 + 4 * i)[0] or None) for i in range(n)]   # offsets (in INFO) of each record

    def file(self, fid):
        o, n = self.fat[fid]; return bytes(self.d[o:o + n])

    def file_rom(self, fid):
        o, n = self.fat[fid]; return self.base + o, n

    def bank_info(self, i):
        p = self.info_off + self.bank[i]
        fid = struct.unpack_from('<H', self.d, p)[0]; wa = struct.unpack_from('<4H', self.d, p + 4)
        return fid, [w for w in wa if w != 0xFFFF]

    def wavearc_file(self, i):
        p = self.info_off + self.wavearc[i]
        return struct.unpack_from('<H', self.d, p)[0]

    def player_mask(self, i):
        """PLAYER entry i: the channel mask NNS gives the tracks of a sequence on that player (0 = all channels)."""
        if i is None or i >= len(self.player_off) or self.player_off[i] is None: return 0
        return struct.unpack_from('<H', self.d, self.info_off + self.player_off[i] + 2)[0]

    def songs(self):
        out = []
        for i, off in enumerate(self.seq):
            if off is None: continue
            p = self.info_off + off
            fid, _u, bank, vol, cpr, ppr, ply = struct.unpack_from('<HHHBBBB', self.d, p)
            s = Song(); s.type = 'SEQ'; s.id = i; s.name = (self.names.get('seq') or [None] * (i + 1))[i] or 'seq_%02d' % i
            s.fat = fid; s.rom_off, s.size = self.file_rom(fid); s.info_rom = self.base + p; s.vol_rom = s.info_rom + 6
            s.bank, s.vol, s.cpr, s.ppr, s.player = bank, vol, cpr, ppr, ply; s.pri = None
            s.data_rom = s.rom_off + struct.unpack_from('<I', self.d, self.fat[fid][0] + 0x18)[0]
            s.one_shot = False
            out.append(s)
        for i, off in enumerate(self.strm):
            if off is None: continue
            p = self.info_off + off
            fid, _u, vol, pri, ply = struct.unpack_from('<HHBBB', self.d, p)
            s = Song(); s.type = 'STRM'; s.id = i; s.name = (self.names.get('strm') or [None] * (i + 1))[i] or 'strm_%02d' % i
            s.fat = fid; s.rom_off, s.size = self.file_rom(fid); s.info_rom = self.base + p; s.vol_rom = s.info_rom + 4
            s.vol, s.pri, s.player = vol, pri, ply; s.bank = s.cpr = s.ppr = None
            s.data_rom = s.rom_off + 0x68                                       # STRM: DATA block payload
            s.one_shot = not self.file(fid)[0x19]                              # HEAD loop flag
            out.append(s)
        return out


def strm_header(b):
    """STRM: (encoding 0 PCM8 / 1 PCM16 / 2 ADPCM, loop flag, channels, rate, loop start sample, total samples, block len,
    blocks, last block len, data offset)."""
    if b[:4] != MAGIC_STRM: raise ValueError('not a STRM')
    h = 0x10
    enc, loop, ch, _p, rate, _t, ls, ns, _do, nb, bl, bs, lbl, lbs = struct.unpack_from('<BBBBHHIIIIIIII', b, h + 8)
    return dict(enc=enc, loop=loop, ch=ch, rate=rate, loop_start=ls, samples=ns, blocks=nb, block_len=bl, block_smp=bs,
                last_len=lbl, last_smp=lbs, data=0x68)


if __name__ == '__main__':
    import sys, json
    s = Sdat(open(sys.argv[1], 'rb').read())
    for x in s.songs():
        print(x.type, x.id, x.name, hex(x.rom_off), x.size, hex(x.vol_rom), x.vol, x.player, x.bank)
    if len(sys.argv) > 2:
        ref = json.load(open(sys.argv[2])); mine = s.songs(); bad = 0
        for r, m in zip(ref, mine):
            for k in ('type', 'id', 'name', 'fat', 'rom_off', 'size', 'info_rom', 'vol_rom', 'vol', 'player', 'data_rom'):
                if r.get(k) != getattr(m, k): print('MISMATCH', r['name'], k, r.get(k), getattr(m, k)); bad += 1
        print('checked against', sys.argv[2], 'mismatches:', bad)
