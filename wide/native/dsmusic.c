/* dsmusic.c - plays Nintendo DS sound-archive songs (SSEQ sequences and STRM streams) from the user's own ROM, for the
   Sonic Chronicles widescreen port's music menu (F3).

   The sequencer, channel allocator, envelopes, LFO, sweep and the pitch / volume maths follow the DS's own ARM7 sound driver
   (as documented by the public pokediamond decompilation, arm7/lib/src/SND_seq.c, SND_exChannel.c, SND_bank.c, SND_util.c).
   The 16 hardware channels follow melonDS's SPU (sample fetch, ADPCM, PSG, noise, timer, volume / pan and mix scaling), so a song
   played here sounds as it does in the emulator. Output: 16-bit stereo at any rate (resampled from the DS's 32728.5 Hz).

   API (ctypes):
     void* dsm_open_seq(seq, seqlen, bank, banklen, wa0, wa0len, wa1, wa1len, wa2, wa2len, wa3, wa3len, vol, chmask)
     void* dsm_open_strm(strm, strmlen, vol)
     int   dsm_render(h, short* out, int frames, int rate)    -> frames written (fewer = the song ended)
     void  dsm_set_var(h, int var, int value)                   (sequence variables 0-15 local, 16-31 global; default -1)
     double dsm_position(h)                                     seconds rendered so far
     void  dsm_close(h)
   The byte buffers are copied; the caller may free them after open. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

typedef uint8_t u8; typedef int8_t s8; typedef uint16_t u16; typedef int16_t s16; typedef uint32_t u32; typedef int32_t s32; typedef int64_t s64; typedef uint64_t u64;

static const s16 kDbSq[128] = {-32768,-722,-721,-651,-601,-562,-530,-503,-480,-460,-442,-425,-410,-396,-383,-371,-360,-349,-339,-330,-321,-313,-305,-297,-289,-282,-276,-269,-263,-257,-251,-245,-239,-234,-229,-224,-219,-214,-210,-205,-201,-196,-192,-188,-184,-180,-176,-173,-169,-165,-162,-158,-155,-152,-149,-145,-142,-139,-136,-133,-130,-127,-125,-122,-119,-116,-114,-111,-109,-106,-103,-101,-99,-96,-94,-91,-89,-87,-85,-82,-80,-78,-76,-74,-72,-70,-68,-66,-64,-62,-60,-58,-56,-54,-52,-50,-49,-47,-45,-43,-42,-40,-38,-36,-35,-33,-31,-30,-28,-27,-25,-23,-22,-20,-19,-17,-16,-14,-13,-11,-10,-8,-7,-6,-4,-3,-1,0};
static const u8 kAttack[19] = {0,1,5,14,26,38,51,63,73,84,92,100,109,116,123,127,132,137,143};
static const u8 kAllocOrder[16] = {4,5,6,7,2,0,3,1,8,9,10,11,14,12,15,13};
static const s8 kLfoSin[33] = {0,6,12,19,25,31,37,43,49,54,60,65,71,76,81,85,90,94,98,102,106,109,112,115,117,120,122,123,125,126,126,127,127};
static const s16 kAdpcmStep[89] = {7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,27086,29794,32767};
static const s8 kAdpcmIdx[8] = {-1,-1,-1,-1,2,4,6,8};
static const s16 kPsg[8][8] = {
    {-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF, 0x7FFF},{-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF, 0x7FFF, 0x7FFF},
    {-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF},{-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF},
    {-0x7FFF,-0x7FFF,-0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF},{-0x7FFF,-0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF},
    {-0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF, 0x7FFF},{-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF,-0x7FFF}};

#define DS_CLOCK 16756991.0          /* sound timer clock (ARM7 / 2) */
#define MIX_CYCLES 512               /* melonDS: one output sample per 512 timer cycles -> 32728.5 Hz */
#define TICK_CYCLES 87296            /* driver interval: 2728 OS ticks x 64 ARM7 cycles = 174592 ARM7 cycles */
#define ENV_MUTED (-92544)

/* ---- hardware channel (melonDS SPUChannel) ------------------------------------------------------------------------- */
typedef struct {
    int on, keyon, fmt, repeat, duty, pan, vol, shift;   /* fmt 0 PCM8, 1 PCM16, 2 ADPCM, 3 PSG / noise */
    u32 loopPos, length, timer, reload;                   /* loopPos / length in bytes */
    const u8* data; u32 dlen; s32 pos, cur, adv, adi, advl, adil; u8 adb; u16 noise; int isnoise;
} Hw;

static void hw_start(Hw* c) { c->timer = c->reload; c->pos = (c->fmt == 3) ? -1 : -3; c->noise = 0x7FFF; c->cur = 0; }
static inline u8 rd8(Hw* c, u32 off) { return off < c->dlen ? c->data[off] : 0; }
static void hw_next(Hw* c) {
    if (c->fmt == 3) {
        if (c->isnoise) { if (c->noise & 1) { c->noise = (c->noise >> 1) ^ 0x6000; c->cur = -0x7FFF; } else { c->noise >>= 1; c->cur = 0x7FFF; } }
        else { c->pos++; c->cur = kPsg[c->duty & 7][c->pos & 7]; }
        return;
    }
    c->pos++;
    if (c->fmt == 0) {
        if (c->pos < 0) return;
        if ((u32)c->pos >= c->loopPos + c->length) { if (c->repeat & 1) c->pos = c->loopPos; else if (c->repeat & 2) { c->cur = 0; c->on = 0; return; } }
        c->cur = (s8)rd8(c, c->pos) << 8;
    } else if (c->fmt == 1) {
        if (c->pos < 0) return;
        if ((u32)(c->pos << 1) >= c->loopPos + c->length) { if (c->repeat & 1) c->pos = c->loopPos >> 1; else if (c->repeat & 2) { c->cur = 0; c->on = 0; return; } }
        c->cur = (s16)(rd8(c, c->pos * 2) | rd8(c, c->pos * 2 + 1) << 8);
    } else {
        if (c->pos < 8) {
            if (c->pos == 0) { c->adv = (s16)(rd8(c, 0) | rd8(c, 1) << 8); c->adi = rd8(c, 2) & 0x7F; if (c->adi > 88) c->adi = 88; c->advl = c->adv; c->adil = c->adi; }
            return;
        }
        if ((u32)(c->pos >> 1) >= c->loopPos + c->length) {
            if (c->repeat & 1) { c->pos = c->loopPos << 1; c->adv = c->advl; c->adi = c->adil; c->adb = rd8(c, c->pos >> 1); }
            else if (c->repeat & 2) { c->cur = 0; c->on = 0; return; }
        } else {
            if (!(c->pos & 1)) c->adb = rd8(c, c->pos >> 1); else c->adb >>= 4;
            u16 v = kAdpcmStep[c->adi]; u16 d = v >> 3;
            if (c->adb & 1) d += v >> 2; if (c->adb & 2) d += v >> 1; if (c->adb & 4) d += v;
            if (c->adb & 8) { c->adv -= d; if (c->adv < -0x7FFF) c->adv = -0x7FFF; } else { c->adv += d; if (c->adv > 0x7FFF) c->adv = 0x7FFF; }
            c->adi += kAdpcmIdx[c->adb & 7]; if (c->adi < 0) c->adi = 0; else if (c->adi > 88) c->adi = 88;
            if (c->pos == (s32)(c->loopPos << 1)) { c->advl = c->adv; c->adil = c->adi; }
        }
        c->cur = c->adv;
    }
}
static inline s32 hw_run(Hw* c) {
    if (!c->on) return 0;
    if (c->fmt < 3 && (c->length + c->loopPos) < 16) return 0;
    if (c->keyon) { hw_start(c); c->keyon = 0; }
    c->timer += MIX_CYCLES;
    while (c->timer >> 16) { c->timer = c->reload + (c->timer - 0x10000); hw_next(c); if (!c->on) break; }
    return (c->cur << c->shift) * c->vol;
}

/* ---- driver structures (SND_exChannel / SND_seq) --------------------------------------------------------------------- */
typedef struct { u8 target, speed, depth, range; u16 delay; } LfoP;
typedef struct { LfoP p; u16 delayCounter, counter; } Lfo;
struct Trk;
typedef struct Ch {
    int id, type, envStatus, active, start, autoSweep, sync; int panRange, rootKey, midiKey, velocity, initPan, userPan;
    s32 userDecay, userDecay2, userPitch, envAtt, sweepCounter, sweepLength; int envAttack, envSustain; u32 envDecay, envRelease;
    int priority, pan, timer; s32 volume; Lfo lfo; s32 sweepPitch, length;
    int wfmt, wloop; u16 wtimer; u16 wloopStart; u32 wloopLen; const u8* wdata; u32 wdlen; int duty;
    struct Trk* owner; struct Ch* next;
} Ch;
typedef struct Trk {
    int used, noteWait, muted, tie, noteFinishWait, portamento, cmp, useMask;
    int panRange, program, volume, expression, pitchBend, bendRange, pan, extPan; s32 extFader, extPitch;
    int envA, envD, envS, envR, priority, transpose, portaKey, portaTime; s32 sweepPitch; LfoP mod; u16 chMask; s32 wait;
    s32 cur; s32 stack[3]; u8 loops[3]; int depth; Ch* head; int started;
} Trk;
typedef struct {
    /* data */
    u8* seq; u32 seqlen; u32 seqbase; u8* bank; u32 banklen; u8* wa[4]; u32 walen[4];
    int isStrm;
    /* sequencer */
    int active; int vol; s32 extFader; int prio; int tempo, tempoRatio, tempoCounter; int trk[16]; Trk tracks[16];
    Ch ch[16]; Hw hw[16]; s16 lvar[16], gvar[16]; u32 rnd; u16 chmaskAll;
    /* mixing */
    s32 tickAcc; double outPhase; s32 prevL, prevR, curL, curR; u64 dsSamples; int ended; int silentRun;
} Song;

static u16 rnd16(Song* s) { s->rnd = s->rnd * 1664525u + 1013904223u; return (u16)(s->rnd >> 16); }
static int sinIdx(int x) { if (x < 0x20) return kLfoSin[x]; if (x < 0x40) return kLfoSin[0x40 - x]; if (x < 0x60) return -kLfoSin[x - 0x40]; return -kLfoSin[0x20 - (x - 0x60)]; }
static u16 decayCoeff(int v) { if (v == 127) return 0xFFFF; if (v == 126) return 0x3C00; if (v < 50) return (u16)(v * 2 + 1); return (u16)(0x1E00 / (126 - v)); }
static void setAttack(Ch* c, int a) { c->envAttack = a < 109 ? 255 - a : kAttack[127 - a]; }
static void lfoInit(LfoP* p) { p->target = 0; p->depth = 0; p->range = 1; p->speed = 16; p->delay = 0; }
static u16 calcTimer(int timer, int pitch) {
    int oct = 0, pn = -pitch;
    while (pn < 0) { oct--; pn += 768; }
    while (pn >= 768) { oct++; pn -= 768; }
    u64 r = (u64)floor((pow(2.0, pn / 768.0) - 1.0) * 65536.0);   /* BIOS GetPitchTable */
    r += 0x10000; r *= (u64)timer;
    int sh = oct - 16;
    if (sh <= 0) r >>= -sh;
    else if (sh < 32) { if (r & (~0ull << (32 - sh))) return 0xFFFF; r <<= sh; }
    else return 0xFFFF;
    if (r < 0x10) r = 0x10; else if (r > 0xFFFF) r = 0xFFFF;
    return (u16)r;
}
/* SND_CalcChannelVolume: dB*10 -> 7-bit volume + divider (BIOS GetVolumeTable, here computed) */
static void calcVol(int v, int* vol, int* div) {
    if (v < -723) v = -723; else if (v > 0) v = 0;
    int d = v < -240 ? 3 : v < -120 ? 2 : v < -60 ? 1 : 0; static const int sh[4] = {0, 1, 2, 4};
    double a = pow(10.0, v / 200.0) * 127.0 * (1 << sh[d]);
    int r = (int)(a + 0.5); if (r > 127) r = 127; if (r < 0) r = 0;
    *vol = r; *div = d;
}

/* ---- bank / wave access ----------------------------------------------------------------------------------------------- */
static u32 le32(const u8* p) { return p[0] | p[1] << 8 | p[2] << 16 | (u32)p[3] << 24; }
static u16 le16(const u8* p) { return p[0] | p[1] << 8; }
typedef struct { int type; u16 wave0, wave1; int rootKey, a, d, s, r, pan; } Inst;
static int readInst(Song* s, int prog, int key, Inst* o) {
    if (prog < 0 || !s->bank || s->banklen < 0x3C) return 0;
    u32 n = le32(s->bank + 0x38); if ((u32)prog >= n || 0x3C + 4 * (u32)prog + 4 > s->banklen) return 0;
    u32 off = le32(s->bank + 0x3C + 4 * prog); int t = off & 0xFF; u32 p = off >> 8; const u8* b = s->bank;
    const u8* q = NULL;
    if (t >= 1 && t <= 5) { if (p + 10 > s->banklen) return 0; q = b + p; o->type = t; }
    else if (t == 16) {
        if (p + 2 > s->banklen) return 0; int mn = b[p], mx = b[p + 1]; if (key < mn || key > mx) return 0;
        u32 e = p + 2 + 12 * (key - mn); if (e + 12 > s->banklen) return 0; o->type = b[e]; q = b + e + 2;
    } else if (t == 17) {
        int i = 0; if (p + 8 > s->banklen) return 0;
        while (key > b[p + i]) { i++; if (i >= 8) return 0; }
        u32 e = p + 8 + 12 * i; if (e + 12 > s->banklen) return 0; o->type = b[e]; q = b + e + 2;
    } else return 0;
    o->wave0 = le16(q); o->wave1 = le16(q + 2); o->rootKey = q[4]; o->a = q[5]; o->d = q[6]; o->s = q[7]; o->r = q[8]; o->pan = q[9];
    return 1;
}
static int waveData(Song* s, int arc, int wave, const u8** param, const u8** data, u32* dlen) {
    if (arc < 0 || arc > 3 || !s->wa[arc]) return 0; const u8* w = s->wa[arc]; u32 wl = s->walen[arc];
    if (wl < 0x3C) return 0; u32 n = le32(w + 0x38); if ((u32)wave >= n || 0x3C + 4 * (u32)wave + 4 > wl) return 0;
    u32 o = le32(w + 0x3C + 4 * wave); if (!o || o + 12 > wl) return 0;
    *param = w + o; *data = w + o + 12; *dlen = wl - o - 12; return 1;
}

/* ---- channels ---------------------------------------------------------------------------------------------------------- */
static void chCallback(Song* s, Ch* c, int status) {       /* SND_seq.c ChannelCallback: unlink from its track */
    Trk* t = c->owner; if (!t) { if (status == 1) c->priority = 0; return; }
    if (status == 1) { c->priority = 0; c->owner = NULL; }
    if (t->head == c) t->head = c->next;
    else for (Ch* q = t->head; q && q->next; q = q->next) if (q->next == c) { q->next = c->next; break; }
    (void)s;
}
static void chFree(Ch* c) { if (c) c->owner = NULL; }
static int chVolCmp(Ch* a, Ch* b) {
    static const int sh[4] = {0, 1, 2, 4};
    int va = ((a->volume & 0xFF) << 4) >> sh[(a->volume >> 8) & 3], vb = ((b->volume & 0xFF) << 4) >> sh[(b->volume >> 8) & 3];
    if (va != vb) return va < vb ? 1 : -1; return 0;
}
static Ch* chAlloc(Song* s, u32 mask, int prio, Trk* owner) {
    Ch* best = NULL;
    for (int i = 0; i < 16; i++) {
        int k = kAllocOrder[i]; if (!(mask & (1u << k))) continue; Ch* c = &s->ch[k];
        if (!best) { best = c; continue; }
        if (c->priority > best->priority) continue;
        if (c->priority != best->priority || chVolCmp(best, c) < 0) best = c;
    }
    if (!best || prio < best->priority) return NULL;
    if (best->owner) chCallback(s, best, 0);
    best->sync = 2; best->active = 0;
    best->next = NULL; best->owner = owner; best->length = 0; best->priority = prio; best->volume = 127; best->start = 0; best->autoSweep = 1;
    best->midiKey = 60; best->rootKey = 60; best->velocity = 127; best->initPan = 0; best->userDecay = best->userDecay2 = best->userPitch = 0;
    best->userPan = 0; best->panRange = 127; best->sweepPitch = 0; best->sweepLength = 0; best->sweepCounter = 0;
    setAttack(best, 127); best->envDecay = decayCoeff(127); best->envSustain = 127; best->envRelease = decayCoeff(127); lfoInit(&best->lfo.p);
    return best;
}
static void chStartCommon(Ch* c, int length) { c->envAtt = ENV_MUTED; c->envStatus = 0; c->length = length; c->lfo.counter = 0; c->lfo.delayCounter = 0; c->start = 1; c->active = 1; }

static int noteOn(Song* s, Ch* c, int key, int vel, int length, Inst* in) {
    int rel = in->r;
    if (rel == 0xFF) { length = -1; rel = 0; }
    if (in->type == 1) {
        const u8 *pp, *dd; u32 dl; if (!waveData(s, in->wave1, in->wave0, &pp, &dd, &dl)) return 0;
        c->type = 0; c->wfmt = pp[0]; c->wloop = pp[1]; c->wtimer = le16(pp + 4); c->wloopStart = le16(pp + 6); c->wloopLen = le32(pp + 8); c->wdata = dd; c->wdlen = dl;
    } else if (in->type == 2) { if (c->id < 8 || c->id > 13) return 0; c->type = 1; c->duty = in->wave0; c->wtimer = 8006; }
    else if (in->type == 3) { if (c->id < 14) return 0; c->type = 2; c->wtimer = 8006; }
    else return 0;                                         /* type 4 (direct PCM: a RAM address) cannot occur in a ROM bank */
    chStartCommon(c, length);
    c->midiKey = key; c->rootKey = in->rootKey; c->velocity = vel;
    setAttack(c, in->a); c->envDecay = decayCoeff(in->d); c->envSustain = in->s; c->envRelease = decayCoeff(rel); c->initPan = in->pan - 0x40;
    return 1;
}

/* ---- tracks ------------------------------------------------------------------------------------------------------------ */
static void trkInit(Trk* t) {
    memset(t, 0, sizeof *t); t->used = 1; t->cur = -1; t->noteWait = 1; t->cmp = 1; t->priority = 64; t->volume = 127; t->expression = 127;
    t->envA = t->envD = t->envS = t->envR = 255; t->panRange = 127; t->bendRange = 2; t->portaKey = 60; t->chMask = 0xFFFF; lfoInit(&t->mod);
}
static inline u8 rdb(Song* s, Trk* t) { u8 v = (u32)t->cur < s->seqlen ? s->seq[t->cur] : 0xFF; t->cur++; return v; }
static u16 rd16t(Song* s, Trk* t) { int v = rdb(s, t); v |= rdb(s, t) << 8; return (u16)v; }
static u32 rd24t(Song* s, Trk* t) { u32 v = rdb(s, t); v |= rdb(s, t) << 8; v |= (u32)rdb(s, t) << 16; return v; }
static int rdvlv(Song* s, Trk* t) { int v = 0, b, n = 0; do { b = rdb(s, t); v = (v << 7) | (b & 0x7F); } while ((b & 0x80) && ++n < 5); return v; }
static s16* varp(Song* s, int v) { if (v < 16) return &s->lvar[v]; if (v < 32) return &s->gvar[v - 16]; return NULL; }
static int parseVal(Song* s, Trk* t, int type) {
    int r = 0;
    switch (type) {
    case 0: r = rdb(s, t); break; case 1: r = rd16t(s, t); break; case 2: r = rdvlv(s, t); break;
    case 4: { s16* p = varp(s, rdb(s, t)); if (p) r = *p; } break;
    case 3: { int lo = rd16t(s, t) << 16, hi = (s16)rd16t(s, t); int ran = rnd16(s); r = hi - (lo >> 16); r += 1; r = (ran * r) >> 16; r += lo >> 16; } break;
    }
    return r;
}
static Trk* getTrk(Song* s, int i) { if (i > 15 || s->trk[i] < 0) return NULL; return &s->tracks[s->trk[i]]; }
static void trkUpdateCh(Song* s, Trk* t, int release) {
    int vol = kDbSq[t->volume & 127] + kDbSq[t->expression & 127] + kDbSq[s->vol & 127];
    int fader = t->extFader + s->extFader;
    int pitch = t->pitchBend; pitch *= t->bendRange << 6; pitch >>= 7; pitch += t->extPitch;
    int pan = t->pan; if (t->panRange != 127) pan = (pan * t->panRange + 0x40) >> 7; pan += t->extPan;
    if (vol < -0x8000) vol = -0x8000; if (fader < -0x8000) fader = -0x8000; if (pan < -128) pan = -128; else if (pan > 127) pan = 127;
    for (Ch* c = t->head; c; c = c->next) {
        c->userDecay2 = fader;
        if (c->envStatus == 3) continue;
        c->userDecay = vol; c->userPitch = pitch; c->userPan = pan; c->panRange = t->panRange; c->lfo.p = t->mod;
        if (c->length == 0 && release != 0) { c->priority = 1; c->envStatus = 3; }
    }
}
static void trkRelease(Song* s, Trk* t, int release) {
    trkUpdateCh(s, t, 0);
    for (Ch* c = t->head; c; c = c->next) if (c->active) { if (release >= 0) c->envRelease = decayCoeff(release & 0xFF); c->priority = 1; c->envStatus = 3; }
}
static void trkFreeCh(Trk* t) { for (Ch* c = t->head; c; ) { Ch* n = c->next; chFree(c); c = n; } t->head = NULL; }
static void trkStop(Song* s, Trk* t) { trkRelease(s, t, -1); trkFreeCh(t); }
static void plStopTrk(Song* s, int i) { Trk* t = getTrk(s, i); if (!t) return; trkStop(s, t); t->used = 0; s->trk[i] = -1; }
static void plStop(Song* s) { for (int i = 0; i < 16; i++) plStopTrk(s, i); s->active = 0; }
static void trkMute(Song* s, Trk* t, int m) {
    switch (m) { case 0: t->muted = 0; break; case 1: t->muted = 1; break; case 2: t->muted = 1; trkRelease(s, t, -1); break; case 3: t->muted = 1; trkRelease(s, t, 127); trkFreeCh(t); break; }
}
static void playNote(Song* s, Trk* t, int key, int vel, int length) {
    Ch* c = NULL;
    if (t->tie) { c = t->head; if (c) { c->midiKey = key; c->velocity = vel; } }
    if (!c) {
        Inst in; if (!readInst(s, t->program, key, &in)) return;
        u32 allowed; switch (in.type) { case 1: case 4: allowed = 0xFFFF; break; case 2: allowed = 0x3F00; break; case 3: allowed = 0xC000; break; default: return; }
        allowed &= t->chMask;
        c = chAlloc(s, allowed, s->prio + t->priority, t); if (!c) return;
        if (!noteOn(s, c, key, vel, t->tie ? -1 : length, &in)) { c->priority = 0; c->owner = NULL; return; }
        c->next = t->head; t->head = c;
    }
    if (t->envA != 0xFF) setAttack(c, t->envA);
    if (t->envD != 0xFF) c->envDecay = decayCoeff(t->envD);
    if (t->envS != 0xFF) c->envSustain = t->envS;
    if (t->envR != 0xFF) c->envRelease = decayCoeff(t->envR);
    c->sweepPitch = t->sweepPitch;
    if (t->portamento) c->sweepPitch += (s16)((t->portaKey - key) << 6);
    if (t->portaTime == 0) { c->sweepLength = length; c->autoSweep = 0; }
    else { int sw = t->portaTime * t->portaTime; sw *= c->sweepPitch < 0 ? -c->sweepPitch : c->sweepPitch; sw >>= 11; c->sweepLength = sw; }
    c->sweepCounter = 0;
}
static int trkStep(Song* s, Trk* t, int play) {
    for (Ch* c = t->head; c; c = c->next) { if (c->length > 0) c->length--; if (!c->autoSweep && c->sweepCounter < c->sweepLength) c->sweepCounter++; }
    if (t->noteFinishWait) { if (t->head) return 0; t->noteFinishWait = 0; }
    if (t->wait > 0) { t->wait--; if (t->wait > 0) return 0; }
    int guard = 0;
    while (t->wait == 0 && !t->noteFinishWait) {
        if (++guard > 100000) return -1;                      /* malformed data: stop the track instead of hanging */
        int special = 0, vtype = 0, run = 1; u8 cmd = rdb(s, t);
        if (cmd == 0xA2) { cmd = rdb(s, t); run = t->cmp; }
        if (cmd == 0xA0) { cmd = rdb(s, t); vtype = 3; special = 1; }
        if (cmd == 0xA1) { cmd = rdb(s, t); vtype = 4; special = 1; }
        if (!(cmd & 0x80)) {
            int vel = rdb(s, t); int len = parseVal(s, t, special ? vtype : 2); int key = cmd + t->transpose;
            if (!run) continue;
            if (key < 0) key = 0; else if (key > 127) key = 127;
            if (!t->muted && play) playNote(s, t, key, vel, len > 0 ? len : -1);
            t->portaKey = key;
            if (t->noteWait) { t->wait = len; if (len == 0) t->noteFinishWait = 1; }
            continue;
        }
        switch (cmd & 0xF0) {
        case 0x80: { int p = parseVal(s, t, special ? vtype : 2); if (!run) break; if (cmd == 0x80) t->wait = p; else if (cmd == 0x81 && p < 0x10000) t->program = p; } break;
        case 0x90:
            if (cmd == 0x93) { int n = rdb(s, t); u32 off = rd24t(s, t); if (!run) break; Trk* nt = getTrk(s, n); if (nt && nt != t) { trkStop(s, nt); nt->cur = s->seqbase + off; } }
            else if (cmd == 0x94) { u32 off = rd24t(s, t); if (!run) break; t->cur = s->seqbase + off; }
            else if (cmd == 0x95) { u32 off = rd24t(s, t); if (!run) break; if (t->depth < 3) { t->stack[t->depth++] = t->cur; t->cur = s->seqbase + off; } }
            break;
        case 0xC0: case 0xD0: {
            u8 p = (u8)parseVal(s, t, special ? vtype : 0); if (!run) break;
            switch (cmd) {
            case 0xC1: t->volume = p; break; case 0xD5: t->expression = p; break; case 0xC2: s->vol = p; break; case 0xC5: t->bendRange = p; break;
            case 0xC6: t->priority = p; break; case 0xC7: t->noteWait = p; break; case 0xCF: t->portaTime = p; break; case 0xCA: t->mod.depth = p; break;
            case 0xCB: t->mod.speed = p; break; case 0xCC: t->mod.target = p; break; case 0xCD: t->mod.range = p; break; case 0xD0: t->envA = p; break;
            case 0xD1: t->envD = p; break; case 0xD2: t->envS = p; break; case 0xD3: t->envR = p; break;
            case 0xD4: if (t->depth < 3) { t->stack[t->depth] = t->cur; t->loops[t->depth] = p; t->depth++; } break;
            case 0xC8: t->tie = p; trkRelease(s, t, -1); trkFreeCh(t); break;
            case 0xD7: trkMute(s, t, p); break;
            case 0xC9: t->portaKey = (u8)(p + t->transpose); t->portamento = 1; break;
            case 0xCE: t->portamento = p; break; case 0xC3: t->transpose = (s8)p; break; case 0xC4: t->pitchBend = (s8)p; break;
            case 0xC0: t->pan = (s8)(p - 0x40); break;
            }
        } break;
        case 0xE0: { s16 p = (s16)parseVal(s, t, special ? vtype : 1); if (!run) break; if (cmd == 0xE3) t->sweepPitch = p; else if (cmd == 0xE1) s->tempo = (u16)p; else if (cmd == 0xE0) t->mod.delay = (u16)p; } break;
        case 0xB0: {
            int vn = rdb(s, t); s16 p = (s16)parseVal(s, t, special ? vtype : 1); s16* v = varp(s, vn); if (!run || !v) break;
            switch (cmd) {
            case 0xB0: *v = p; break; case 0xB1: *v += p; break; case 0xB2: *v -= p; break; case 0xB3: *v *= p; break; case 0xB4: if (p) *v /= p; break;
            case 0xB5: if (p >= 0) *v <<= p; else *v >>= -p; break;
            case 0xB6: { int neg = p < 0; if (neg) p = -p; s32 r = rnd16(s); r = (r * (p + 1)) >> 16; if (neg) r = -r; *v = (s16)r; } break;
            case 0xB8: t->cmp = *v == p; break; case 0xB9: t->cmp = *v >= p; break; case 0xBA: t->cmp = *v > p; break;
            case 0xBB: t->cmp = *v <= p; break; case 0xBC: t->cmp = *v < p; break; case 0xBD: t->cmp = *v != p; break;
            }
        } break;
        case 0xF0:
            if (!run) break;
            if (cmd == 0xFD) { if (t->depth) { t->depth--; t->cur = t->stack[t->depth]; } }
            else if (cmd == 0xFC) {
                if (!t->depth) break; u8 lc = t->loops[t->depth - 1];
                if (lc) { lc--; if (!lc) { t->depth--; break; } }
                t->loops[t->depth - 1] = lc; t->cur = t->stack[t->depth - 1];
            } else if (cmd == 0xFF) return -1;
            break;
        }
    }
    return 0;
}
static int plStepTicks(Song* s, int play) {
    int playing = 0;
    for (int i = 0; i < 16; i++) { Trk* t = getTrk(s, i); if (t && t->cur >= 0) { if (trkStep(s, t, play)) plStopTrk(s, i); else playing = 1; } }
    return !playing;
}

/* ---- one driver interval: SND_UpdateExChannel, SND_SeqMain, SND_ExChannelMain -------------------------------------------- */
static void hwSetupFromCh(Song* s, int i) {
    Ch* c = &s->ch[i]; Hw* h = &s->hw[i]; int vol, div; vol = c->volume & 0xFF; div = (c->volume >> 8) & 3;
    static const int shl[4] = {4, 3, 2, 0};
    if (c->type == 0) { h->fmt = c->wfmt & 3; h->repeat = c->wloop ? 1 : 2; h->loopPos = c->wloopStart * 4u; h->length = c->wloopLen * 4u; h->data = c->wdata; h->dlen = c->wdlen; h->isnoise = 0; }
    else { h->fmt = 3; h->repeat = 0; h->isnoise = c->type == 2; h->duty = c->duty; h->loopPos = 0; h->length = 0x7FFFFFFF; }
    h->vol = vol; h->shift = shl[div]; h->reload = 0x10000 - c->timer; h->pan = c->pan;
}
static void updateExChannel(Song* s) {
    static const int shl[4] = {4, 3, 2, 0};
    for (int i = 0; i < 16; i++) {
        Ch* c = &s->ch[i]; Hw* h = &s->hw[i]; if (!c->sync) continue;
        if (c->sync & 2) h->on = 0;
        if (c->sync & 1) { hwSetupFromCh(s, i); }
        else {
            if (c->sync & 4) h->reload = 0x10000 - c->timer;
            if (c->sync & 8) { h->vol = c->volume & 0xFF; h->shift = shl[(c->volume >> 8) & 3]; }
            if (c->sync & 16) h->pan = c->pan;
        }
    }
    for (int i = 0; i < 16; i++) { Ch* c = &s->ch[i]; if (!c->sync) continue; if (c->sync & 1) { s->hw[i].on = 1; s->hw[i].keyon = 1; } c->sync = 0; }
}
static s32 envUpdate(Ch* c, int step) {
    if (step) switch (c->envStatus) {
        case 0: c->envAtt = -((-c->envAtt * c->envAttack) >> 8); if (c->envAtt == 0) c->envStatus = 1; break;
        case 1: { s32 sus = kDbSq[c->envSustain & 127] << 7; c->envAtt -= c->envDecay; if (c->envAtt <= sus) { c->envAtt = sus; c->envStatus = 2; } } break;
        case 3: c->envAtt -= c->envRelease; break;
    }
    return c->envAtt >> 7;
}
static void exChannelMain(Song* s, int step) {
    for (int i = 0; i < 16; i++) {
        Ch* c = &s->ch[i]; if (!c->active) continue;
        int vol = 0, pitch = 0, pan = 0;
        if (c->start) { c->sync |= 1; c->start = 0; }
        else if (!s->hw[i].on) { if (c->owner) chCallback(s, c, 1); else c->priority = 0; c->volume = 0; c->active = 0; continue; }
        vol += kDbSq[c->velocity & 127]; pitch += (c->midiKey - c->rootKey) * 0x40;
        vol += envUpdate(c, step);
        { s64 r = 0; if (c->sweepPitch && c->sweepCounter < c->sweepLength) { r = (s64)c->sweepPitch * (c->sweepLength - c->sweepCounter) / c->sweepLength; if (step && c->autoSweep) c->sweepCounter++; } pitch += (int)r; }
        vol += c->userDecay; vol += c->userDecay2; pitch += c->userPitch;
        s64 lfo = 0;
        if (c->lfo.p.depth && c->lfo.delayCounter >= c->lfo.p.delay) lfo = (s64)sinIdx(c->lfo.counter >> 8) * c->lfo.p.depth * c->lfo.p.range;
        if (lfo) { switch (c->lfo.p.target) { case 1: lfo *= 60; break; default: lfo <<= 6; break; } lfo >>= 14; }
        if (step) {
            Lfo* l = &c->lfo;
            if (l->delayCounter < l->p.delay) l->delayCounter++;
            else { u32 tmp = l->counter; tmp += l->p.speed << 6; tmp >>= 8; while (tmp >= 0x80) tmp -= 0x80; l->counter += l->p.speed << 6; l->counter &= 0xFF; l->counter |= tmp << 8; }
        }
        switch (c->lfo.p.target) { case 1: if (vol > -0x8000) vol += (int)lfo; break; case 2: pan += (int)lfo; break; case 0: pitch += (int)lfo; break; }
        pan += c->initPan; if (c->panRange != 127) pan = (pan * c->panRange + 0x40) >> 7; pan += c->userPan;
        if (c->envStatus == 3 && vol <= -723) { c->sync = 2; if (c->owner) chCallback(s, c, 1); else c->priority = 0; c->volume = 0; c->active = 0; }
        else {
            int v7, dv; calcVol(vol, &v7, &dv); int nv = v7 | dv << 8;
            int nt = calcTimer(c->wtimer, pitch); if (c->type == 1) nt &= 0xFFFC;
            pan += 0x40; if (pan < 0) pan = 0; else if (pan > 127) pan = 127;
            if (nv != c->volume) { c->volume = nv; c->sync |= 8; }
            if (nt != c->timer) { c->timer = nt; c->sync |= 4; }
            if (pan != c->pan) { c->pan = pan; c->sync |= 16; }
        }
    }
}
static void driverTick(Song* s) {
    updateExChannel(s);
    if (s->active && !s->isStrm) {
        int ticks = 0; while (s->tempoCounter >= 240) { s->tempoCounter -= 240; ticks++; }
        for (int i = 0; i < ticks; i++) if (plStepTicks(s, 1)) { plStop(s); break; }
        s->tempoCounter += (s->tempo * s->tempoRatio) >> 8;
        for (int i = 0; i < 16; i++) { Trk* t = getTrk(s, i); if (t) trkUpdateCh(s, t, 1); }
    }
    if (!s->isStrm) exChannelMain(s, 1);
    rnd16(s);
}

/* ---- mixing (melonDS SPU::Mix scaling, master volume 127) ------------------------------------------------------------- */
static void mixOne(Song* s, s32* L, s32* R) {
    s32 l = 0, r = 0;
    for (int i = 0; i < 16; i++) { Hw* h = &s->hw[i]; s32 v = hw_run(h); if (!v) continue; l += ((s64)v * (128 - h->pan)) >> 10; r += ((s64)v * h->pan) >> 10; }
    l = (s32)(((s64)l * 127) >> 7) >> 8; r = (s32)(((s64)r * 127) >> 7) >> 8;
    *L = l < -0x8000 ? -0x8000 : l > 0x7FFF ? 0x7FFF : l; *R = r < -0x8000 ? -0x8000 : r > 0x7FFF ? 0x7FFF : r;
}
static int anyHw(Song* s) { for (int i = 0; i < 16; i++) if (s->hw[i].on || s->ch[i].active) return 1; return 0; }

static Song* newSong(void) {
    Song* s = (Song*)calloc(1, sizeof(Song)); if (!s) return NULL;
    for (int i = 0; i < 16; i++) { s->ch[i].id = i; s->trk[i] = -1; s->lvar[i] = -1; s->gvar[i] = -1; }
    s->outPhase = 1.0; s->rnd = 0x12345678u; s->tempo = 120; s->tempoRatio = 256; s->tempoCounter = 240; s->vol = 127; s->prio = 64; s->chmaskAll = 0xFFFF;
    return s;
}
static u8* dup(const u8* p, u32 n) { if (!p || !n) return NULL; u8* q = (u8*)malloc(n); if (q) memcpy(q, p, n); return q; }

API void* dsm_open_seq(const u8* seq, int seqlen, const u8* bank, int banklen, const u8* w0, int l0, const u8* w1, int l1,
                       const u8* w2, int l2, const u8* w3, int l3, int vol, int chmask) {
    if (!seq || seqlen < 0x20 || memcmp(seq, "SSEQ", 4)) return NULL;
    Song* s = newSong(); if (!s) return NULL;
    s->seq = dup(seq, seqlen); s->seqlen = seqlen; s->seqbase = le32(s->seq + 0x18);
    s->bank = dup(bank, banklen); s->banklen = banklen;
    const u8* w[4] = {w0, w1, w2, w3}; int wl[4] = {l0, l1, l2, l3};
    for (int i = 0; i < 4; i++) { s->wa[i] = dup(w[i], wl[i]); s->walen[i] = wl[i]; }
    /* NNS_SndArcPlayerStartSeq: the INFO volume becomes the player's fader; the PLAYER entry's channel mask limits the tracks */
    s->extFader = kDbSq[vol & 127];
    if (chmask) s->chmaskAll = (u16)chmask;
    /* SND_PrepareSeq + SND_StartPreparedSeq */
    int a = 0; trkInit(&s->tracks[a]); s->tracks[a].cur = s->seqbase; s->trk[0] = a;
    Trk* t0 = &s->tracks[0];
    if ((u32)t0->cur < s->seqlen && s->seq[t0->cur] == 0xFE) {
        t0->cur++; u16 m = rd16t(s, t0) >> 1;
        for (int tr = 1; m; tr++, m >>= 1) if (m & 1) { a++; if (a >= 16) break; trkInit(&s->tracks[a]); s->trk[tr] = a; }
    }
    for (int i = 0; i < 16; i++) if (s->trk[i] >= 0 && chmask) { s->tracks[s->trk[i]].chMask = (u16)chmask; s->tracks[s->trk[i]].useMask = 1; }
    s->active = 1;
    return s;
}

/* STRM: the NNS stream player plays each channel on a looping hardware channel at the file's timer; data are blocked per channel */
API void* dsm_open_strm(const u8* b, int n, int vol) {
    if (!b || n < 0x68 || memcmp(b, "STRM", 4)) return NULL;
    const u8* h = b + 0x18; int enc = h[0], loop = h[1], chn = h[2]; u16 rate_ = le16(h + 4); u16 timer = rate_ ? (u16)(16756991u / rate_) : 1024; u32 ls = le32(h + 8), ns = le32(h + 12);
    u32 nb = le32(h + 20), bl = le32(h + 24), bsm = le32(h + 28), lbl = le32(h + 32); (void)bsm;
    if (chn < 1 || chn > 2 || enc > 2) return NULL;
    Song* s = newSong(); if (!s) return NULL; s->isStrm = 1;
    const u8* d = b + 0x68; u32 avail = (u32)n - 0x68;
    for (int c = 0; c < chn; c++) {
        /* rebuild one contiguous PCM buffer for this channel (ADPCM blocks decoded to PCM16: each block has its own header) */
        int outfmt = enc == 0 ? 0 : 1; u32 bps = outfmt ? 2 : 1; u8* buf = (u8*)calloc((size_t)ns + 64, bps); if (!buf) continue;
        u32 w = 0;
        for (u32 k = 0; k < nb; k++) {
            u32 len = (k == nb - 1) ? lbl : bl; u32 off = (k * chn + c) * bl; if (k == nb - 1) off = (nb - 1) * chn * bl + c * ((lbl + 31) & ~31u);
            if (off + len > avail) break; const u8* p = d + off;
            if (enc == 0 || enc == 1) { u32 m = len; if (w + m > (ns + 64) * bps) m = (ns + 64) * bps - w; memcpy(buf + w, p, m); w += m; }
            else {
                s32 v = (s16)le16(p), ix = p[2] & 0x7F; if (ix > 88) ix = 88;
                for (u32 q = 4; q < len; q++) for (int nib = 0; nib < 2; nib++) {
                    u8 x = nib ? p[q] >> 4 : p[q] & 15; u16 st = kAdpcmStep[ix]; u16 df = st >> 3;
                    if (x & 1) df += st >> 2; if (x & 2) df += st >> 1; if (x & 4) df += st;
                    if (x & 8) { v -= df; if (v < -0x7FFF) v = -0x7FFF; } else { v += df; if (v > 0x7FFF) v = 0x7FFF; }
                    ix += kAdpcmIdx[x & 7]; if (ix < 0) ix = 0; else if (ix > 88) ix = 88;
                    if (w + 2 <= (ns + 64) * 2) { buf[w] = v & 0xFF; buf[w + 1] = (v >> 8) & 0xFF; w += 2; }
                }
            }
        }
        if (c == 0) { s->seq = buf; s->seqlen = w; } else { s->bank = buf; s->banklen = w; }
        Hw* hw = &s->hw[c]; hw->fmt = outfmt; hw->data = buf; hw->dlen = w; hw->repeat = loop ? 1 : 2;
        u32 lsb = ls * bps, tot = ns * bps; if (tot > w) tot = w; if (lsb > tot) lsb = 0;
        hw->loopPos = lsb; hw->length = tot - lsb;
        int v7, dv; calcVol(kDbSq[vol & 127], &v7, &dv); static const int shl[4] = {4, 3, 2, 0};
        hw->vol = v7; hw->shift = shl[dv]; hw->pan = chn == 1 ? 64 : (c == 0 ? 0 : 127); hw->reload = 0x10000 - timer; hw->on = 1; hw->keyon = 1;
    }
    s->active = 0;                                         /* no sequencer: the song ends when its channels stop */
    return s;
}

static void advanceDS(Song* s) {
    if (s->tickAcc <= 0) { driverTick(s); s->tickAcc += TICK_CYCLES; }
    s->tickAcc -= MIX_CYCLES;
    s->prevL = s->curL; s->prevR = s->curR; mixOne(s, &s->curL, &s->curR); s->dsSamples++;
    if (!s->active && !anyHw(s)) { if (++s->silentRun > 64) s->ended = 1; } else s->silentRun = 0;
}
API int dsm_render(void* hp, s16* out, int frames, int rate) {
    Song* s = (Song*)hp; if (!s || rate <= 0) return 0;
    const double step = (DS_CLOCK / MIX_CYCLES) / (double)rate;   /* DS samples per output sample */
    int k = 0;
    for (; k < frames; k++) {
        while (s->outPhase >= 1.0 && !s->ended) { advanceDS(s); s->outPhase -= 1.0; }
        if (s->ended) break;
        double f = s->outPhase;
        out[2 * k] = (s16)(s->prevL + (s->curL - s->prevL) * f); out[2 * k + 1] = (s16)(s->prevR + (s->curR - s->prevR) * f);
        s->outPhase += step;
    }
    return k;
}
API void dsm_set_var(void* hp, int v, int val) { Song* s = (Song*)hp; if (!s) return; s16* p = varp(s, v); if (p) *p = (s16)val; }
API double dsm_position(void* hp) { Song* s = (Song*)hp; return s ? s->dsSamples / (DS_CLOCK / MIX_CYCLES) : 0; }
API void dsm_close(void* hp) {
    Song* s = (Song*)hp; if (!s) return;
    free(s->seq); free(s->bank); for (int i = 0; i < 4; i++) free(s->wa[i]); free(s);
}
