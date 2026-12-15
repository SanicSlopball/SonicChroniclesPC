"""widebattle.py - the widescreen battle view (F1 'Wide battles').

In a battle the DS draws the 3D on the touch screen (engine A, BG mode 3, 3D on, POWCNT1 bit 15 clear) and the top screen shows only
information. Here the battle 3D is drawn again WW pixels wide (native3d, from the same polygon export), the touch screen's own picture is
put in the middle (OX..OX+256, taps there go to the DS), and the top screen's information is cut out of its picture and laid over the view:
party HP/PP top-left, enemy HP top-right, the turn order across the top. The 'Choose an action' bar is carried to both edges.
Everything shown is the game's own picture; nothing is drawn new."""
import numpy as np

WW, OX = 342, 43                       # 16:9 at 192 lines: 341.3 -> 342; the DS picture centred
ENTER, LEAVE = 3, 4                    # frames in a row before switching in / out (no flicker on one-frame mode changes)


def is_battle_frame(h):
    """hdr -> True when this frame looks like the battle screen."""
    dca = h[2] & 0xFFFFFFFF; dcb = h[3] & 0xFFFFFFFF
    return (dca & 7) == 3 and (dca >> 3) & 1 and not (h[4] & 0x8000) and (dcb >> 16) == 0x8021


class WideBattle:
    def __init__(self):
        self.on = False; self.run = 0; self.panels = []; self.cutin = False; self.hud = False

    @staticmethod
    def hud_on_top(top):
        """The top screen shows the battle HUD: the party's HP / PP boxes at its left edge (not the results or another screen).
        HP boxes are red (dark red at low HP), PP boxes cyan."""
        t = top[:, :66].astype(np.int32); r, g, b = t[..., 0], t[..., 1], t[..., 2]
        cyan = int(((r < 90) & (g > 150) & (b > 200)).sum()); red = int(((r > 70) & (r > 2 * g + 20) & (r > 2 * b + 20)).sum())
        return cyan > 100 or red > 100

    @staticmethod
    def results_on_top(top):
        """The results screen ('Victory', grade stars) on the top screen: the battle is over, back to the DS screens."""
        t = top[:46].astype(np.int32)
        return int(((t[..., 0] > 200) & (t[..., 1] > 170) & (t[..., 2] < 90)).sum()) > 500

    @classmethod
    def defeat_on_top(cls, top):
        """The defeat screen (a tip and dark artwork on the top screen, Retry / Reload below): back to the DS screens."""
        if cls.hud_on_top(top): return False
        return int((top.astype(np.int32).sum(2) < 30).sum()) > 3000

    def update(self, h, top=None):
        """Per frame. top: the top screen if this frame has a picture. Returns whether the wide view is in use."""
        b = bool(is_battle_frame(h))
        if top is not None: self.hud = b and not self.results_on_top(top) and not self.defeat_on_top(top)
        b = b and self.hud
        if b != self.on:
            self.run += 1
            if self.run >= (ENTER if b else LEAVE): self.on = b; self.run = 0; self.panels = []
        else: self.run = 0
        return self.on

    # ---- the wide picture ----------------------------------------------------------------------------------------------
    @staticmethod
    def compose(fin, und, mask):
        """The touch screen (fin/und/mask, 256 wide) -> WW-wide arrays for n3d_hires. Sides: 3D only."""
        finw = np.zeros((192, WW, 3), np.uint8); undw = np.zeros((192, WW, 3), np.uint8); mw = np.ones((192, WW), np.uint8)
        finw[:, OX:OX + 256] = fin; undw[:, OX:OX + 256] = und; m = mask.copy()
        for c in (0, 254, 255):                            # the DS leaves these columns black where the 3D is: draw the 3D there
            blackc = (fin[:, c].astype(np.int32).sum(1) == 0) & (m[:, c] == 0)
            m[blackc, c] = 1
        for r in (190, 191):                               # and the bottom rows, the same way
            blackr = (fin[r].astype(np.int32).sum(1) == 0) & (m[r] == 0)
            m[r, blackr] = 1
        mw[:, OX:OX + 256] = m
        bar = WideBattle.bar_rows(fin)
        if bar is not None:                                # the action bar, continued to both edges
            y0, col = bar
            finw[y0:, :OX] = col[:, None]; finw[y0:, OX + 256:] = col[:, None]; mw[y0:, :OX] = 0; mw[y0:, OX + 256:] = 0
        return finw, undw, mw

    @staticmethod
    def bar_rows(fin):
        """The bottom bar ('Choose an action.' etc.): rows 176-191 the same in every column at its right end, and blue."""
        y0 = 176; blk = fin[y0:, 224:256].astype(np.int32)
        col = blk[:, -6]
        if np.abs(blk - col[:, None]).max() > 24: return None
        if not (col[3, 2] > 150 and col[3, 2] > col[3, 0] + 60 and col[1].sum() < 150): return None
        return y0, fin[y0:, 249].copy()

    # ---- the top screen's information ----------------------------------------------------------------------------------
    @staticmethod
    def _runs(rows, gap):
        out = []
        for y in rows:
            if out and y - out[-1][1] <= gap: out[-1][1] = y
            else: out.append([y, y])
        return out

    def cut_panels(self, top):
        """top: the top screen (192, 256, 3). Sets self.panels = [(rgb array, (x, y, w, h) in view pixels, kind)].
        During a special-move picture (the top screen covered by artwork) the last panels are kept."""
        if not self.hud_on_top(top): self.panels = []; return     # HUD hidden (end of the battle): no panels
        t = top.astype(np.int32)
        band = t[100:190, 90:170]                          # normally only the blue band; artwork there = a cut-in picture
        warm = (band[..., 0] > band[..., 2] + 10).mean()
        self.cutin = warm > 0.12
        if self.cutin and self.panels: return
        dark = t.sum(2) < 40                               # the portraits' rings and the turn markers are black-outlined
        out = []
        for kind, a, b, place in (('party', 0, 66, 'left'), ('enemies', 190, 256, 'right')):
            ys = np.where(dark[:, a:b].any(1))[0]
            if not len(ys): continue
            y0, y1 = max(0, ys.min() - 3), min(192, ys.max() + 4)
            img = top[y0:y1, a:b]; k = min(0.75, 96.0 / max(1, y1 - y0)); w, hh = (b - a) * k, (y1 - y0) * k     # at most half the view tall (4-member parties)
            x = 2 if place == 'left' else WW - 2 - w
            out.append((np.ascontiguousarray(img), (x, 2, w, hh), kind))
        # c012: chase meter (flee / chase minigame): a vertical track with two bright blue edges -> a slim panel under the party
        blue = (t[..., 2] > 150) & (t[..., 0] < 90)
        cov = blue[15:175, 90:170].mean(0)
        edges = np.where(cov > 0.9)[0] + 90
        if len(edges) >= 2 and 8 <= edges.max() - edges.min() <= 18:
            x0 = max(0, edges.min() - 18); x1 = min(256, edges.max() + 19)
            img = top[4:188, x0:x1]; k = 0.45; w, hh = (x1 - x0) * k, 184 * k
            out.append((np.ascontiguousarray(img), (2, 100, w, hh), 'meter'))
            self.panels = out; return
        # turn order: one marker (black circle) + face per entry down the curved band -> laid out left to right
        ys = np.where(dark[:, 80:120].any(1))[0]
        ents = [r for r in self._runs(ys, 3) if 12 <= r[1] - r[0] + 1 <= 30]
        if 1 <= len(ents) <= 8:
            parts = []
            for i, (y0, y1) in enumerate(ents):
                xs = np.where(dark[y0:y1 + 1, 80:120].any(0))[0] + 80
                nxt = ents[i + 1][0] - 1 if i + 1 < len(ents) else 192
                x0 = max(0, xs.min() - 1); x1 = min(256, x0 + 46); yy0 = max(0, y0 - 1); yy1 = min(nxt, y1 + 3, 192)
                parts.append(top[yy0:yy1, x0:x1])
            hmax = max(p.shape[0] for p in parts)
            row = np.concatenate([np.pad(p, ((0, hmax - p.shape[0]), (0, 0), (0, 0)), mode='edge') for p in parts], 1)
            k = 0.55; w, hh = row.shape[1] * k, row.shape[0] * k
            out.append((np.ascontiguousarray(row), ((WW - w) / 2, 2, w, hh), 'turns'))
        self.panels = out
