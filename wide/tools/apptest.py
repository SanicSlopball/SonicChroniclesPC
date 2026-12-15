"""apptest.py - drive chronplay.App headless (SDL dummy drivers): replacement music end to end.
  python3 tools/apptest.py ROM OUT [--repl song=file ...] [--frames N] [--load-state] [--menu-at F] ..."""
import os, sys, argparse, wave
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy'); os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, chronplay as C

ap = argparse.ArgumentParser(); ap.add_argument('rom'); ap.add_argument('out'); ap.add_argument('--repl', action='append', default=[])
ap.add_argument('--frames', type=int, default=600); ap.add_argument('--load-state', action='store_true'); ap.add_argument('--shot', type=int, default=-1)
ap.add_argument('--preview', help='song:kind:frames  play a preview in the music menu'); ap.add_argument('--clear', action='store_true')
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
app = C.App(argparse.Namespace(rom=a.rom, exe=None, musiclog=True))
if a.clear: app.mods.cfg['songs'] = {}; app.mods.save()
for r in a.repl:
    k, p = r.split('=', 1); s = app.cat.by_key.get(k) or next(x for x in app.cat.songs if x.name == k); app.mods.set_file(s, p)
rec = []; app.audio.push = lambda pcm: rec.append(pcm)
if a.load_state: app.flags |= 2
events = []
for f in range(a.frames):
    r = app.step(show=(f == a.shot)); n = len(r['pcm']) // 4
    app.audio.push(C.mix(r['pcm'], app.ingame.render(n)))
    h = r['hdr']; events.append((f, h[8], h[9], h[12], h[16], h[17], h[20], round(app.ingame.gain, 3), app.ingame.cur_song.name if app.ingame.cur_song else None))
    if f == a.shot: app.draw(); app.pg.image.save(app.ren.to_surface(), os.path.join(a.out, 'game.png'))
if a.preview:
    k, kind, nf = a.preview.split(':'); s = app.cat.by_key.get(k) or next(x for x in app.cat.songs if x.name == k)
    app.menu = 'music'; app.mmenu.sel = app.cat.songs.index(s); app.mmenu.toggle(kind)
    for f in range(int(nf)):
        app.audio.push(C.mix(b'', app.preview.render(app.audio.rate // 60)))
        if f == 30: app.draw(); app.pg.image.save(app.ren.to_surface(), os.path.join(a.out, 'menu.png'))
    app.preview.stop()
app.w.close()
pcm = b''.join(rec)
with wave.open(os.path.join(a.out, 'mix.wav'), 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(app.audio.rate); w.writeframes(pcm)
last = None
for e in events:
    if e[1:] != last: print('f%d seq=%d act=%d st=%d strm=%d act=%d st=%d gain=%.3f playing=%s' % e); last = e[1:]
x = np.frombuffer(pcm, np.int16).reshape(-1, 2).astype(np.float32)
print('audio seconds', len(x) / app.audio.rate)
