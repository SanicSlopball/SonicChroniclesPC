"""cwrun.py - headless test run: ROM, frames, key script; PNG of both screens every N frames, audio to WAV, music events to stdout.
  python3 tools/cwrun.py ROM OUT --frames 3000 --every 60 [--script s.txt] [--save x.sav] [--mute-seq bits] [--mute-strm bits]
Script lines: 'frame keys' (A B X=x Y=y S s L R U D r l, 'T x,y' touch); keys are held until the next line."""
import argparse, os, sys, wave
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, sdat, workerio as W

ap = argparse.ArgumentParser(); ap.add_argument('rom'); ap.add_argument('out'); ap.add_argument('--exe', default=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'chronworker'))
ap.add_argument('--frames', type=int, default=600); ap.add_argument('--every', type=int, default=60); ap.add_argument('--script'); ap.add_argument('--save')
ap.add_argument('--mute-seq', type=lambda x: int(x, 0), default=0); ap.add_argument('--mute-strm', type=lambda x: int(x, 0), default=0); ap.add_argument('--state-save-at', type=int, default=-1)
ap.add_argument('--state'); ap.add_argument('--load-state-at', type=int, default=-1); ap.add_argument('--hdrlog')
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
songs = sdat.Sdat(open(a.rom, 'rb').read()).songs()
env = {'CW_MUSICLOG': '1'}
if a.save: env['CW_SAVE'] = a.save
if a.state: env['CW_STATE'] = a.state
w = W.Worker(a.exe, a.rom, songs, env=env, log=os.path.join(a.out, 'worker.log'))
sc = {}
if a.script:
    for l in open(a.script):
        p = l.split(None, 1)
        if p and p[0].isdigit(): sc[int(p[0])] = p[1].strip() if len(p) > 1 else ''
cur = ''; pcm = bytearray(); hl = open(a.hdrlog, 'w') if a.hdrlog else None
from PIL import Image
for f in range(a.frames):
    if f in sc: cur = sc[f]
    keys, touch = cur.split('T')[0], 0
    if 'T' in cur: x, y = cur.split('T')[1].split(','); touch = 0x10000 | int(y) << 8 | int(x)
    fl = (1 if f == a.state_save_at else 0) | (2 if f == a.load_state_at else 0) | (0 if (f % a.every == 0) else 4)
    w.send(W.mask_from_keys(keys), touch, fl, 0, a.mute_seq, a.mute_strm); r = w.recv(); pcm += r['pcm']; h = r['hdr']
    if hl: hl.write('%d dcA=%08x dcB=%08x pow=%04x poly=%d seq=%d act=%d fad=%d vol=%d st=%d pl=%d strm=%d act=%d sv=%d sh=%d st=%d age=%d work=%08x muted=%04x drv=%04x\n' % ((f,) + tuple(h[2:6]) + tuple(h[8:14]) + tuple(h[16:22]) + (h[24] & 0xFFFFFFFF, h[25], h[26])))
    if 'rgb' in r: Image.fromarray(np.concatenate([r['rgb'][0], r['rgb'][1]], 0)).save(os.path.join(a.out, 'f%05d.png' % f))
w.close()
with wave.open(os.path.join(a.out, 'audio.wav'), 'wb') as o: o.setnchannels(2); o.setsampwidth(2); o.setframerate(48000); o.writeframes(bytes(pcm))
print(open(os.path.join(a.out, 'worker.log')).read())
