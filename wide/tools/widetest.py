"""widetest.py - drive chronplay.App headless through a battle from a state, scripted taps (DS coords), save window shots.
  python3 tools/widetest.py ROM STATE OUT frames=a,b,c [--res3d N] [--wide 0|1] [--size WxH] [--taps "[(f0,f1,x,y),...]"]"""
import os, sys, argparse, shutil
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy'); os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
import chronplay as C
ap = argparse.ArgumentParser(); ap.add_argument('rom'); ap.add_argument('state'); ap.add_argument('out'); ap.add_argument('frames')
ap.add_argument('--res3d', type=int, default=2); ap.add_argument('--wide', type=int, default=1); ap.add_argument('--size', default='1366x768')
ap.add_argument('--taps', default=None); ap.add_argument('--auto', type=int, default=1)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
C.ROOT = a.out; C.SETTINGS = os.path.join(a.out, 'settings.json')   # private states / settings per run (parallel runs)
st = C.load_settings(); st.update(res3d=a.res3d, wide=bool(a.wide), window=[int(v) for v in a.size.split('x')], fullscreen=False, scale='fit'); C.save_settings(st)
sd = os.path.join(C.ROOT, 'states'); os.makedirs(sd, exist_ok=True); shutil.copy(a.state, os.path.join(sd, 'quick.cst'))
app = C.App(argparse.Namespace(rom=a.rom, exe=os.path.join(os.path.dirname(HERE), 'chronworker'), musiclog=False)); app.flags |= 2
taps = eval(a.taps) if a.taps else []
if a.auto:
    f = 560
    while f < 6000: taps += [(f, f + 10, 160, 60), (f + 60, f + 70, 128, 76), (f + 120, f + 128, 128, 172)]; f += 200
cur = [0]; app.touch_now = lambda: cur[0]
shots = [int(x) for x in a.frames.split(',')]; app.audio.push = lambda pcm: None
for f in range(max(shots) + 1):
    cur[0] = 0
    for t0, t1, x, y in taps:
        if t0 <= f < t1: cur[0] = 0x10000 | y << 8 | x
    r = app.step(); app.ingame.render(len(r['pcm']) // 4)
    if f in shots:
        app.draw(); app.pg.image.save(app.ren.to_surface(), os.path.join(a.out, 'f%05d.png' % f)); __import__('PIL.Image').Image.fromarray(app.last[0]).save(os.path.join(a.out, 'top%05d.png' % f)); print('shot', f, 'wide', app.wide_img is not None, 'panels', [p[2] for p in app.wb.panels], 'cutin', app.wb.cutin, flush=True)
app.w.close()
