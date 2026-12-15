"""bossrom.py - TEST ONLY: copy of a ROM where some creatures.gda rows are replaced by other rows (e.g. field enemies -> a boss).
  python3 bossrom.py IN.nds OUT.nds src:dst[,src:dst...]   (row dst gets row src data, its ID column kept)
USA ROM (YWSE) only: creatures.gda is at ROM 0x4933BF8. Creature ids: 12 Enraged Armadillo, 13 Wild Boar (the Green Hill encounter
next to the user state), 19 Colossal Worm, 27 Shade, 32 Imperator Ix, 40 Gizoid Guardian, 43 Commander Syrax, 44 General Raxos,
47 Thelxe, 49 Overmind Ligaia, 52 Prefect Scylla, 53 Prefect Charyb, 54 Ix Power Throne, 70 Power Pylon, 75 Shadow.
Never ship or share a patched ROM; it is for local tests of the wide battle view only."""
import sys, struct

rom = bytearray(open(sys.argv[1], 'rb').read())
CRE = 0x4933bf8; SZ = 35499
b = rom[CRE:CRE + SZ]
sc, do = struct.unpack_from('<2I', b, 20)
t, fc, fo, rs = struct.unpack_from('<4sIII', b, 28 + 2 * 16)
colo, rowo = struct.unpack_from('<2I', b, do)
nr = struct.unpack_from('<I', b, do + rowo)[0]; base = do + rowo + 4
for pair in sys.argv[3].split(','):
    s, dd = map(int, pair.split(':'))
    srow = bytes(b[base + s * rs: base + (s + 1) * rs]); idb = bytes(b[base + dd * rs: base + dd * rs + 4])
    b[base + dd * rs: base + (dd + 1) * rs] = idb + srow[4:]
rom[CRE:CRE + SZ] = b
open(sys.argv[2], 'wb').write(rom); print('patched', sys.argv[3])
