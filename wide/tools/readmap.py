"""readmap.py ROM worker.log - which ROM files the game read, one line per change of file (debug for CW_READLOG)."""
import sys, os, bisect
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import sdat
r = sdat.NdsRom(open(sys.argv[1], 'rb').read()); rng = sorted((r.range(n)[0], r.range(n)[1], n) for n in r.files); st = [x[0] for x in rng]
last = None; out = []
for l in open(sys.argv[2]):
    if not l.startswith('READ'): continue
    f, a = l.split()[1:3]; a = int(a, 16); i = bisect.bisect_right(st, a) - 1; n = rng[i][2] if i >= 0 and a < rng[i][1] + 0x200 else '?'
    if n != last: out.append((f, n)); last = n
# collapse alternating video reads
seen = []; 
for f, n in out:
    if seen and seen[-1][1] == n: continue
    if len(seen) > 1 and seen[-2][1] == n and n.endswith('.vx'): continue
    seen.append((f, n))
for f, n in seen: print(f, n)
