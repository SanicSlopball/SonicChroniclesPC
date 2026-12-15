"""explore.py - automatic field explorer for testing (finds battles): walks to interaction icons and presses A, taps dialogue
arrows, otherwise wanders. Stops at a battle (STRM start or 3D on) and saves a state there.
  python3 tools/explore.py ROM STATE_IN STATE_OUT OUTDIR [--frames N]"""
import os, sys, argparse, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, sdat, workerio as W
from PIL import Image
ap = argparse.ArgumentParser(); ap.add_argument('rom'); ap.add_argument('sin'); ap.add_argument('sout'); ap.add_argument('out'); ap.add_argument('--frames', type=int, default=20000)
ap.add_argument('--seed', type=int, default=1); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); random.seed(a.seed)
import shutil; st = os.path.join(a.out, 'st.cst'); shutil.copy(a.sin, st)
w = W.Worker(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'chronworker'), a.rom, sdat.Sdat(open(a.rom, 'rb').read()).songs(), env={'CW_STATE': st, 'CW_MUSICLOG': '1'}, log=os.path.join(a.out, 'worker.log'))

def icon(bot):
    r, g, b = bot[..., 0].astype(int), bot[..., 1].astype(int), bot[..., 2].astype(int)
    blue = (b > 170) & (r < 70) & (g > 50) & (g < 170); yel = ((r > 200) & (g > 150) & (b < 80)) | ((r > 225) & (g > 225) & (b > 225))
    best = None
    for y in range(36, 184, 4):
        for x in range(8, 248, 4):
            bl = blue[y - 8:y + 8, x - 8:x + 8].sum(); ye = yel[y - 6:y + 6, x - 6:x + 6].sum()
            if bl > 40 and ye > 15 and (best is None or bl + ye > best[0]): best = (bl + ye, x, y)
    return best

f = 0; keys = 0xFFF; touch = 0; plan = []; flags = 2; wander = (128, 96); last_rgb = None; shots = 0
while f < a.frames:
    if not plan:
        rgb = last_rgb
        if rgb is not None:
            bot = rgb[1]; ic = icon(bot)
            if ic and random.random() < 0.8:
                _, x, y = ic; plan = [('T%d,%d' % (x, y), 40), ('A', 4), ('', 30), ('A', 4), ('', 40)]
            else:
                c = random.random()
                if c < 0.25: plan = [('T128,88', 4), ('', 10), ('T100,32', 4), ('', 10), ('A', 4), ('', 10)]   # dialogue
                else:
                    ang = random.random() * 6.283; x = int(128 + 115 * np.cos(ang)); y = int(110 + 75 * np.sin(ang))
                    plan = [('T%d,%d' % (max(20, min(250, x)), max(30, min(186, y))), random.randint(60, 200)), ('A', 4), ('', 6)]
    if not plan: plan = [('', 1)]
    k, n = plan.pop(0)
    for j in range(n):
        tc = 0; ks = k
        if k.startswith('T'): x, y = k[1:].split(','); tc = 0x10000 | int(y) << 8 | int(x); ks = ''
        if tc and (tc & 0xFF) < 40 and ((tc >> 8) & 0xFF) > 150: tc = 0           # never touch the menu corner
        show = (f % 10 == 0)
        w.send(W.mask_from_keys(ks), tc, flags | (0 if show else 4), 0, 0, 0); flags = 0; r = w.recv(); h = r['hdr']; f += 1
        if 'rgb' in r: last_rgb = r['rgb']
        if f % 600 == 0 and last_rgb is not None: Image.fromarray(np.concatenate(list(last_rgb), 0)).save(os.path.join(a.out, 'f%06d.png' % f))
        if h[17]:
            print('battle? frame', f, 'strm', h[16], 'dcA %08x poly %d' % (h[2] & 0xFFFFFFFF, h[5]), flush=True)
            w.send(0xFFF, 0, 1, 0, 0, 0); w.recv(); shutil.copy(st, a.sout)
            for q in range(120): w.send(0xFFF, 0, 0 if q % 30 else 0, 0, 0, 0); r = w.recv()
            if 'rgb' in r: Image.fromarray(np.concatenate(list(r['rgb']), 0)).save(os.path.join(a.out, 'battle.png'))
            w.close(); sys.exit(0)
        if j == n - 1 or f >= a.frames: break
    if f % 3000 < 300 and f > 300 and shots != f // 3000:                         # checkpoint
        shots = f // 3000; w.send(0xFFF, 0, 1, 0, 0, 0); w.recv(); f += 1; shutil.copy(st, a.sout + '.ckpt')
print('no battle in', f, 'frames'); w.close()
