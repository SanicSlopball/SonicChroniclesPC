// chronworker.cpp - Sonic Chronicles: The Dark Brotherhood (YWSE) emulator worker for SonicChroniclesWide.
// One melonDS instance (patched tree shared in design with SonicRushWide, built separately). It runs the game one frame per request
// and sends the frame header, audio and both DS screens. Music: it tells the player which song is playing and silences the original
// voices of a song that has a replacement (SPU key-on hook), so the game itself is never changed.
//
// stdin per frame (24 bytes): u32 keys (DS bits, 1 = released; 0xFFFFFFFF = quit), u32 touch (0x10000 | y << 8 | x, 0 = none),
//   u32 flags (bit 0 save state, bit 1 load state, bit 2 no picture this frame, bit 3 high-resolution 3D export), u32 cheats (bit 0 infinite HP, 1 infinite PP,
//   2-3 EXP x2/x4/x8, 4 max rings, 8-15 one-shot + n x 100 EXP), u32 mute SEQ bits, u32 mute STRM bits.
// stdout per frame: s32 hdr[64]; u32 n + n stereo s16 samples; then 2 x 256x192 RGB if hdr[6] bit 0; then if hdr[6] bit 2 the 3D block:
//   Exp3DState (148 B), u32 n + n x (u32 block, 4096 B) changed texture / palette blocks, u32 npolys + polys (124 B each),
//   mask 256x192 (1 = 3D on top, engine A), under-colour 256x192 RGB. hdr[7] = engine A master brightness, hdr[27] = 3D x scroll.
// Environment: CW_SONGTAB (song table file from chronplay.py), CW_SAVE (+ CW_SAVE_WRITE), CW_STATE (state file path),
//   CW_AUDIO_RATE, CW_MUSICLOG (log song starts / stops to stderr), CW_JIT (+ CW_JIT_BLOCK), CW_RAMDUMP_AT=frame + CW_RAMDUMP=file.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <fstream>
#include <vector>
#include <string>
#include <memory>
#include <map>
#include <algorithm>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
#include "NDS.h"
#include "NDSCart.h"
#include "SPU.h"
#include "GPU3D.h"
#include "GPU2D_Soft.h"
#include "Savestate.h"
#include "Args.h"
using namespace melonDS;
namespace melonDS { extern bool CwRingOn; }

static NDS* gN = nullptr;
static int gFrame = 0;

// ---------------------------------------------------------------------------------------------------------- song table
struct SongRec { char type; int id; u32 rom, size, data; std::string name; };
static std::vector<SongRec> gSeq, gStrm;
static std::vector<u8> gRom;
static bool gLog = false;

static void loadSongTab() {
    const char* p = getenv("CW_SONGTAB"); if (!p) return;
    FILE* f = fopen(p, "r"); if (!f) { fprintf(stderr, "song table %s not found\n", p); return; }
    char t, nm[64]; int id; unsigned ro, sz, da;
    while (fscanf(f, " %c %d %x %x %x %63s", &t, &id, &ro, &sz, &da, nm) == 6) { SongRec r{t, id, ro, sz, da, nm}; (t == 'S' ? gSeq : gStrm).push_back(r); }
    fclose(f); fprintf(stderr, "song table: %zu sequences, %zu streams\n", gSeq.size(), gStrm.size());
}

// ---------------------------------------------------------------------------------------------------------- memory access
static inline u8 rd8(u32 a) {
    if ((a >> 24) == 2) return gN->MainRAM[a & gN->MainRAMMask];
    if (a >= 0x03800000 && a < 0x04000000) return gN->ARM7WRAM[a & 0xFFFF];
    return gN->ARM7Read8(a);
}
static inline u16 rd16(u32 a) { return rd8(a) | rd8(a + 1) << 8; }
static inline u32 rd32(u32 a) { return rd16(a) | (u32)rd16(a + 2) << 16; }

// ---------------------------------------------------------------------------------------------------------- the DS sound driver's work area
// SNDWork (ARM7): 16 SNDExChannel (0x54) at +0, 16 SNDPlayer (0x24) at +0x540, 32 SNDTrack (0x40) at +0x780.
// Found by its fixed ids: channel k has id k at +0, player k has playerId k at +1.
static u32 gWork = 0;
static bool findWork() {
    struct R { const u8* b; u32 n, base; } rs[] = { {gN->ARM7WRAM, 0x10000, 0x03800000}, {gN->MainRAM, 0x400000, 0x02000000} };
    for (auto& r : rs) for (u32 a = 0; a + 0x1180 <= r.n; a += 4) {
        bool ok = true;
        for (int k = 0; k < 16 && ok; k++) ok = r.b[a + k * 0x54] == k && r.b[a + 0x540 + k * 0x24 + 1] == k;
        if (ok) { gWork = r.base + a; fprintf(stderr, "sound driver work area at %08x (frame %d)\n", gWork, gFrame); return true; }
    }
    return false;
}
static inline u32 chAddr(int c) { return gWork + c * 0x54; }
static inline u32 plAddr(int p) { return gWork + 0x540 + p * 0x24; }
static inline u32 trAddr(int t) { return gWork + 0x780 + t * 0x40; }

// which music sequence a player is playing: its first track's data pointer, matched against the ROM bytes (cached per pointer)
static std::map<u32, int> gSeqOfPtr;
static int seqOfPtr(u32 p) {
    auto it = gSeqOfPtr.find(p); if (it != gSeqOfPtr.end()) return it->second;
    int best = -1;
    if ((p >> 24) == 2) for (size_t k = 0; k < gSeq.size(); k++) {
        const SongRec& s = gSeq[k]; u32 n = s.size - (s.data - s.rom); if (n > 256) n = 256; bool ok = n > 0;
        for (u32 j = 0; j < n && ok; j++) ok = rd8(p + j) == gRom[s.data + j];
        if (ok) { best = (int)k; break; }
    }
    if (gSeqOfPtr.size() > 4096) gSeqOfPtr.clear();
    gSeqOfPtr[p] = best; return best;
}

struct MusicState { int seqK = -1, seqPlayer = -1, seqActive = 0, seqFader = 0, seqVol = 127, seqStarts = 0;
                    int strmK = -1, strmActive = 0, strmVol = 0, strmShift = 0, strmStarts = 0, strmLastRead = -100000, strmHdrFrame = -100000;
                    int seqPaused = 0, directLast = -100000, readStrm = -1, readStrmFrame = -100000, pendStrm = -1, pendFrame = -100000, assocUntil = -1; u32 strmBuf[2] = {0, 0}; u32 seqPtr = 0; u32 muteSeq = 0, muteStrm = 0; u32 mutedMask = 0, driverMask = 0; };
static MusicState gM;

static void scanPlayers() {
    if (!gWork) return;
    int foundK = -1, foundP = -1; u32 foundPtr = 0;
    for (int p = 0; p < 16; p++) {
        u32 pa = plAddr(p); if (!(rd8(pa) & 1)) continue;
        u8 t0 = rd8(pa + 8); if (t0 >= 32) continue;
        u32 base = rd32(trAddr(t0) + 0x24); int k = seqOfPtr(base);
        if (k >= 0) { foundK = k; foundP = p; foundPtr = base; break; }
    }
    if (foundK >= 0 && (foundPtr != gM.seqPtr || !gM.seqActive)) {
        gM.seqStarts++;
        if (gLog) fprintf(stderr, "MUSIC f%d SEQ start %d %s (player %d)\n", gFrame, gSeq[foundK].id, gSeq[foundK].name.c_str(), foundP);
    }
    if (foundK < 0 && gM.seqActive && gLog) fprintf(stderr, "MUSIC f%d SEQ stop %d %s\n", gFrame, gSeq[gM.seqK].id, gSeq[gM.seqK].name.c_str());
    gM.seqActive = foundK >= 0; if (foundK >= 0) { gM.seqK = foundK; gM.seqPlayer = foundP; gM.seqPtr = foundPtr; }
    if (gM.seqActive) { u32 pa = plAddr(gM.seqPlayer); gM.seqVol = rd8(pa + 5); gM.seqFader = (s16)rd16(pa + 6); gM.seqPaused = (rd8(pa) >> 2) & 1; } else gM.seqPaused = 0;
}

// is hardware voice c part of a replaced song?
static bool voiceMuted(u32 c) {
    if (!gWork || c >= 16) return false;
    u32 ca = chAddr(c);
    if (rd8(ca + 3) & 1) {                       // a driver voice: its owner track -> player
        u32 ud = rd32(ca + 0x4C); u32 t0 = trAddr(0);
        if (ud < t0 || ud >= t0 + 32 * 0x40 || ((ud - t0) & 0x3F)) return false;
        u8 ti = (u8)((ud - t0) / 0x40);
        if (!gM.seqActive || gM.seqPlayer < 0) return false;
        u32 pa = plAddr(gM.seqPlayer);
        for (int k = 0; k < 16; k++) if (rd8(pa + 8 + k) == ti) return gM.seqK >= 0 && ((gM.muteSeq >> gSeq[gM.seqK].id) & 1);
        return false;
    }
    // not a driver voice: a stream's voice (NNS streams lock their voices and program them directly) - only the buffers the last
    // stream started on, so other direct audio (the .vx movies' sound) is never touched
    const u32 src = gN->SPU.Channels[c].SrcAddr;
    return gM.strmK >= 0 && (src == gM.strmBuf[0] || src == gM.strmBuf[1]) && ((gM.muteStrm >> gStrm[gM.strmK].id) & 1);
}
static bool keyOnHook(u32 c) {
    if (gWork && c < 16 && !(rd8(chAddr(c) + 3) & 1) && gM.pendStrm >= 0 && gFrame - gM.pendFrame < 60) {   // the first voices keyed on after a stream's header read play it
        const u32 src = gN->SPU.Channels[c].SrcAddr;
        if (gFrame > gM.assocUntil) { gM.strmBuf[0] = src; gM.strmBuf[1] = 0; gM.assocUntil = gFrame + 2; gM.strmK = gM.pendStrm; gM.strmStarts++;
            if (gLog) fprintf(stderr, "MUSIC f%d STRM start %d %s (voice %u, buffer %08x)\n", gFrame, gStrm[gM.strmK].id, gStrm[gM.strmK].name.c_str(), c, src); }
        else if (src != gM.strmBuf[0]) gM.strmBuf[1] = src;                                                 // stereo: the second voice
    }
    return voiceMuted(c);
}

static void cartHook(const u8* cmd, u32 len) {
    if (cmd[0] != 0xB7) return; (void)len;
    u32 a = (u32)cmd[1] << 24 | cmd[2] << 16 | cmd[3] << 8 | cmd[4];
    { static const bool rl_ = getenv("CW_READLOG") != nullptr; if (rl_) fprintf(stderr, "READ f%d %08x\n", gFrame, a); }
    for (size_t k = 0; k < gStrm.size(); k++) {
        const SongRec& s = gStrm[k];
        if (a + 0x200 > s.rom && a < s.rom + s.size) {
            if (a <= s.rom + 0x68) { if (gM.pendStrm != (int)k || gFrame - gM.pendFrame > 60) gM.pendStrm = (int)k; gM.pendFrame = gFrame; }   // header block: a stream is being opened (or looped)
            if ((int)k == gM.strmK) gM.strmLastRead = gFrame;
            gM.readStrm = (int)k; gM.readStrmFrame = gFrame;
            return;
        }
    }
}

static void scanVoices() {
    gM.mutedMask = 0; gM.driverMask = 0; int strmOn = 0, dvol = 0, dsh = 0;
    for (int c = 0; c < 16; c++) {
        SPUChannel& ch = gN->SPU.Channels[c]; bool on = (ch.Cnt >> 31) & 1;
        if (!on) continue;
        bool drv = gWork && (rd8(chAddr(c) + 3) & 1);
        if (drv) gM.driverMask |= 1u << c;
        else if (gM.strmK >= 0 && (ch.SrcAddr == gM.strmBuf[0] || ch.SrcAddr == gM.strmBuf[1])) { strmOn++; if (ch.Volume >= dvol) { dvol = ch.Volume; dsh = ch.VolumeShift; } }
        ch.HookMute = voiceMuted(c);                // follows the menu at once (a song switched to / from its replacement mid-play)
        if (ch.HookMute) gM.mutedMask |= 1u << c;
    }
    // a stream already playing that we did not see start (state loaded mid-song): match a direct voice's buffer against the stream
    // the game is reading from the ROM (32 bytes of samples found in that stream's data)
    if (!strmOn && gM.readStrm >= 0 && gFrame - gM.readStrmFrame < 600 && gFrame % 15 == 0) {
        const SongRec& sr = gStrm[gM.readStrm];
        for (int c = 0; c < 16 && !strmOn; c++) {
            SPUChannel& ch = gN->SPU.Channels[c]; if (!((ch.Cnt >> 31) & 1) || (gWork && (rd8(chAddr(c) + 3) & 1))) continue;
            u8 probe[32]; u32 base = ch.SrcAddr + 64; for (int k = 0; k < 32; k++) probe[k] = rd8(base + k);
            bool flat = true; for (int k = 1; k < 32; k++) if (probe[k] != probe[0]) { flat = false; break; }
            if (flat) continue;
            const u8* d0 = gRom.data() + sr.rom; const u8* e0 = d0 + sr.size; const u8* hs = std::search(d0, e0, probe, probe + 32); const u8* hit = hs != e0 ? hs : nullptr;
            if (hit) { gM.strmK = gM.readStrm; gM.strmBuf[0] = ch.SrcAddr; gM.strmBuf[1] = 0; gM.strmStarts++; strmOn = 1; dvol = ch.Volume; dsh = ch.VolumeShift;
                ch.HookMute = voiceMuted(c); if (ch.HookMute) gM.mutedMask |= 1u << c;
                if (gLog) fprintf(stderr, "MUSIC f%d STRM found playing %d %s (voice %d, buffer %08x)\n", gFrame, sr.id, sr.name.c_str(), c, ch.SrcAddr); }
        }
    }
    if (strmOn) gM.directLast = gFrame;
    bool act = gM.strmK >= 0 && (gFrame - gM.directLast) < 20;   // 20 frames of hold-over (a voice restarted between buffers)
    if (!act && gM.strmActive && gLog) fprintf(stderr, "MUSIC f%d STRM stop %d %s\n", gFrame, gStrm[gM.strmK].id, gStrm[gM.strmK].name.c_str());
    gM.strmActive = act; if (strmOn) { gM.strmVol = dvol; gM.strmShift = dsh; }
}

// ---------------------------------------------------------------------------------------------------------- party and cheats (F2)
// Found in YWSE (c002, poke-tested on the status screen): party EXP is one shared u32 at 0x021D10F8; rings [0x021D10AC] + 0x114;
// party members: objects of class 0x020F9200 (see scanMembers); an entity's stats block is [entity + 0x1C]:
//   +0x00 HP, +0x94 Spd, +0x98 Atk, +0x9C Def, +0xA0 max HP, +0xAC Lck, +0xB0 PP (20.12 fixed point), +0xB8 max PP.
static const u32 kPartyExp = 0x021D10F8, kGamePtr = 0x021D10AC;
static inline bool inMain(u32 a) { return a >= 0x02000000 && a < 0x02400000; }
static inline u32 m32(u32 a) { return *(u32*)(gN->MainRAM + (a & gN->MainRAMMask & ~3u)); }
static inline void w32(u32 a, u32 v) { *(u32*)(gN->MainRAM + (a & gN->MainRAMMask & ~3u)) = v; }
// Party members are found by their class (vtable 0x020F9200; enemies use other classes): the field's list at 0x021D2FE0 is empty
// in battle, where the members are separate objects. RAM is scanned every 30 frames; each member is checked again every frame.
static const u32 kCharVtbl = 0x020F9200;
static u32 gMembers[4] = {0, 0, 0, 0}; static int gMemberScan = -1000;
static u32 gAll[16] = {0}; static int gAllN = 0;   // c012: every recruited character (the cheats cover them all: split teams, ch. 5 / 10)
static u32 statsOfEntity(u32 e) {
    if (!inMain(e) || m32(e) != kCharVtbl) return 0;
    u32 st = m32(e + 0x1C); if (!inMain(st) || st < 0x02100000) return 0;
    s32 hp = (s32)m32(st), mh = (s32)m32(st + 0xA0), mp = (s32)m32(st + 0xB8);
    return (mh > 0 && mh < 100000 && hp >= 0 && hp <= 100000 && mp >= 0 && mp < 10000) ? st : 0;
}
// c011: the active party (in the order the game shows it) is a record at 0x0221BF6C: u8 count (1-4), then u8 character ids.
// Each character object keeps its character id at +0x160 (0 Sonic ... 10 Shade) and its creatures.gda row at +0xC8.
// With 5+ characters recruited (late game) the first objects in RAM are not the party, so the record decides; without a valid
// record the first four objects are used (as before).
static const u32 kPartyRec = 0x0221BF6C;
static void scanMembers() {
    int n = 0; u32 all[16] = {0};
    const u32* w = (const u32*)gN->MainRAM;
    for (u32 i = 0x100000 / 4; i < 0x400000 / 4 && n < 16; i++)
        if (w[i] == kCharVtbl) { u32 e = 0x02000000 + i * 4; if (statsOfEntity(e)) all[n++] = e; }
    u32 found[4] = {0, 0, 0, 0};
    const u8* rec = gN->MainRAM + (kPartyRec & gN->MainRAMMask); const int cnt = rec[0];
    bool ok = cnt >= 1 && cnt <= 4;
    for (int k = 0; ok && k < cnt; k++) {
        const int id = rec[1 + k]; if (id > 15) { ok = false; break; }
        for (int j = 0; j < n; j++) if ((int)m32(all[j] + 0x160) == id) { found[k] = all[j]; break; }
        if (!found[k]) ok = false;
    }
    if (!ok) { memset(found, 0, sizeof found); for (int k = 0; k < 4 && k < n; k++) found[k] = all[k]; }
    memcpy(gMembers, found, sizeof found); memcpy(gAll, all, sizeof all); gAllN = n;
}
static u32 statsOf(int k) {
    if (gFrame - gMemberScan >= 30 || (gMembers[k] && !statsOfEntity(gMembers[k]))) { scanMembers(); gMemberScan = gFrame; }
    return statsOfEntity(gMembers[k]);
}
struct Cheats { u32 lastExp = 0xFFFFFFFF; };
static Cheats gC;
static void applyCheats(u32 ch) {
    // c012: HP / PP cheats cover every recruited character, not only the party record: in the split-team parts (chapter 5, and
    // chapter 10 up to the first Ix fight) the record keeps Sonic's team while the other team fights.
    if (ch & 3) { for (int k = 0; k < 4; k++) statsOf(k);                   // rescans (every 30 frames) refresh gAll too
        for (int j = 0; j < gAllN; j++) { u32 st = statsOfEntity(gAll[j]); if (!st) continue;
            if (ch & 1) w32(st + 0x00, m32(st + 0xA0));                     // Infinite HP
            if (ch & 2) w32(st + 0xB0, m32(st + 0xB8) << 12); } }           // Infinite PP
#ifdef CW_TESTHOOKS
    static const char* spd = getenv("CW_TEST_SPD");   // test builds only: force every character's Speed
    if (spd) { for (int k = 0; k < 4; k++) statsOf(k); for (int j = 0; j < gAllN; j++) { u32 st = statsOfEntity(gAll[j]); if (st) w32(st + 0x94, (u32)atoi(spd)); } }
    static const char* pk = getenv("CW_TEST_POKE");   // addr:value[,addr:value] written every frame
    if (pk) { const char* p = pk; while (*p) { char* e; u32 a = strtoul(p, &e, 16); if (*e != ':') break; s32 v = strtol(e + 1, &e, 0); w32(a, (u32)v); p = *e == ',' ? e + 1 : e; } }
#endif
    u32 exp = m32(kPartyExp); const int mul = (ch >> 2) & 3;
    if (mul && gC.lastExp != 0xFFFFFFFF && exp > gC.lastExp && exp - gC.lastExp < 1000000) {   // EXP x2 / x4 / x8: add the extra share of each gain
        u32 d = exp - gC.lastExp; exp += d * ((1u << mul) - 1); if (exp > 9999999) exp = 9999999; w32(kPartyExp, exp); }
    if (u32 add = (ch >> 8) & 0xFF) { exp += add * 100; if (exp > 9999999) exp = 9999999; w32(kPartyExp, exp); }   // one-shot: + n x 100 EXP
    gC.lastExp = exp;
    u32 g = m32(kGamePtr); if (inMain(g) && (ch & 16)) w32(g + 0x114, 99999);  // Max rings
}
static void exportParty(s32* hdr) {
    for (int k = 0; k < 4; k++) { u32 st = statsOf(k); u32 e = gMembers[k];
        if (!st) { hdr[32 + 4 * k] = -1; continue; }
        hdr[32 + 4 * k] = (s32)m32(st); hdr[33 + 4 * k] = (s32)m32(st + 0xA0); hdr[34 + 4 * k] = (s32)(m32(st + 0xB0) >> 12); hdr[35 + 4 * k] = (s32)m32(st + 0xB8);
        hdr[50 + k] = (s32)((m32(st + 0x98) & 0xFF) | (m32(st + 0x9C) & 0xFF) << 8 | (m32(st + 0x94) & 0xFF) << 16 | (m32(st + 0xAC) & 0xFF) << 24);   // Atk Def Spd Lck
        hdr[54 + k] = (s32)m32(e + 0xC8); }                                  // creatures.gda row: 0 Sonic, 1 Knuckles ... 27 Shade
    hdr[48] = (s32)m32(kPartyExp); u32 g = m32(kGamePtr); hdr[49] = inMain(g) ? (s32)m32(g + 0x114) : -1;
}

// ---------------------------------------------------------------------------------------------------------- main loop
int main(int argc, char** argv) {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY); _setmode(_fileno(stdout), _O_BINARY);
#endif
    if (argc < 2) { fprintf(stderr, "usage: chronworker rom.nds\n"); return 1; }
    { std::ifstream f(argv[1], std::ios::binary); gRom.assign(std::istreambuf_iterator<char>(f), {}); }
    if (gRom.size() < 0x200) { fprintf(stderr, "ROM not readable\n"); return 2; }
    fprintf(stderr, "rom %zu bytes, game %.4s\n", gRom.size(), (const char*)gRom.data() + 12);
    gLog = getenv("CW_MUSICLOG") != nullptr; loadSongTab();
    NDSArgs args; args.JIT = std::nullopt;
#ifdef JIT_ENABLED
    // The interpreter is the default: with the JIT (block size 8 and up) the game hung on the first field tutorial (Green Hill, ring pickup).
    // CW_JIT=1 turns the JIT on with blocks of 4 instructions, which passed that spot; CW_JIT_BLOCK overrides the size.
    if (getenv("CW_JIT") && !getenv("CW_NOJIT")) { JITArgs ja; ja.FastMemory = false; ja.MaxBlockSize = getenv("CW_JIT_BLOCK") ? atoi(getenv("CW_JIT_BLOCK")) : 4;
        ja.BranchOptimizations = !getenv("CW_JIT_NOBRANCHOPT"); ja.LiteralOptimizations = !getenv("CW_JIT_NOLITOPT"); args.JIT = ja; }
#endif
    auto ndsp = std::make_unique<NDS>(std::move(args)); NDS& nds = *ndsp; gN = &nds;
    { auto buf = std::make_unique<u8[]>(gRom.size()); memcpy(buf.get(), gRom.data(), gRom.size());
      auto cart = NDSCart::ParseROM(std::move(buf), (u32)gRom.size()); if (!cart) { fprintf(stderr, "ROM parse failed\n"); return 2; }
      nds.SetNDSCart(std::move(cart)); }
    nds.SPU.SetOutputSampleRate(getenv("CW_AUDIO_RATE") ? atof(getenv("CW_AUDIO_RATE")) : 48000.0);
    const char* savePath = getenv("CW_SAVE"); const bool saveWrite = getenv("CW_SAVE_WRITE") != nullptr; std::vector<u8> saveSnap;
    if (savePath) { std::ifstream sf(savePath, std::ios::binary); if (sf) { std::vector<u8> sd((std::istreambuf_iterator<char>(sf)), {}); if (!sd.empty()) { nds.SetNDSSave(sd.data(), (u32)sd.size()); saveSnap = sd; } fprintf(stderr, "save loaded: %zu bytes\n", sd.size()); } }
    nds.Reset(); nds.SetupDirectBoot(argv[1]); nds.Start();
    if (!getenv("CW_NOHOOKS")) { SPUKeyOnHook = keyOnHook; NDSCart::CartCmdHook = cartHook; }
    NDSCart::CartFast = getenv("CW_CARTSLOW") == nullptr;   // fast cartridge transfers: the POW / action tutorial videos crash otherwise (melonDS issue #359: script data still loading)
    const std::string statePath = getenv("CW_STATE") ? getenv("CW_STATE") : "quick.cst";
    const int dumpAt = getenv("CW_RAMDUMP_AT") ? atoi(getenv("CW_RAMDUMP_AT")) : -1;
    std::vector<s16> ab(2 * 4096); static std::vector<u8> rgb(2 * 256 * 192 * 3);
    auto put = [](const void* p, size_t n) { fwrite(p, 1, n, stdout); };
    for (int i = 0; ; i++) {
        gFrame = i;
        u32 in[6]; if (fread(in, 4, 6, stdin) != 6 || in[0] == 0xFFFFFFFFu) break;
        const u32 keys = in[0], tc = in[1], fl = in[2], cheats = in[3]; gM.muteSeq = in[4]; gM.muteStrm = in[5];
        if (fl & 1) { Savestate st; nds.DoSavestate(&st); if (!st.Error) { std::ofstream o(statePath, std::ios::binary); o.write((const char*)st.Buffer(), st.Length()); fprintf(stderr, "state saved: %s\n", statePath.c_str()); } }
        if (fl & 2) { std::ifstream f2(statePath, std::ios::binary); std::vector<u8> b((std::istreambuf_iterator<char>(f2)), {});
            if (!b.empty()) { Savestate st(b.data(), (u32)b.size(), false); if (nds.DoSavestate(&st)) { melonDS::Exp3DTexFirst = true; gC.lastExp = 0xFFFFFFFF; gWork = 0; gSeqOfPtr.clear(); gM.seqActive = 0; gM.strmActive = 0; gM.strmK = -1; gM.readStrm = -1; gM.pendStrm = -1; gM.strmBuf[0] = gM.strmBuf[1] = 0; fprintf(stderr, "state loaded: %s\n", statePath.c_str()); } else fprintf(stderr, "state load FAILED: %s\n", statePath.c_str()); } }
        { static const char* pk_ = getenv("CW_POKES"); if (pk_) { const char* q = pk_; unsigned a, v; int f0;   // debug: "frame:addr=val,..." u32 writes (frame -1 = every frame)
            while (sscanf(q, "%d:%x=%x", &f0, &a, &v) == 3) { if ((f0 < 0 || f0 == i) && (a >> 24) == 2) *(u32*)(nds.MainRAM + (a & nds.MainRAMMask & ~3u)) = v; const char* c = strchr(q, ','); if (!c) break; q = c + 1; } } }
        { const bool want = (fl & 8) != 0;
          if (want != melonDS::Exp3DOn) { melonDS::Exp3DOn = want; melonDS::Hi3DCapOn = want; if (want) melonDS::Exp3DTexFirst = true; } }
        if (melonDS::Hi3DCapOn) memset(melonDS::Hi3DMask, 0, sizeof melonDS::Hi3DMask);
        nds.SetKeyMask(keys & 0xFFF);
        if (tc & 0x10000) nds.TouchScreen(tc & 255, (tc >> 8) & 255); else nds.ReleaseScreen();
        { static const int rf_ = getenv("CW_RINGAT") ? atoi(getenv("CW_RINGAT")) : -1; if (i == rf_) CwRingOn = true; }
        applyCheats(cheats); nds.RunFrame(); applyCheats(cheats & ~0xFF00u);
        if (!gWork && i % 30 == 10) findWork();
        scanPlayers(); scanVoices();
        { static const int pcd_ = getenv("CW_PCDBG") ? atoi(getenv("CW_PCDBG")) : 0;   // debug: CPU program counters (find wait loops)
          if (pcd_ && i >= pcd_) { fprintf(stderr, "PC f%d arm9 %08x lr %08x arm7 %08x lr %08x cpsr9 %08x ime %d ie9 %08x if9 %08x ie7 %08x if7 %08x\n", i, nds.ARM9.R[15], nds.ARM9.R[14], nds.ARM7.R[15], nds.ARM7.R[14], nds.ARM9.CPSR, nds.IME[0], nds.IE[0], nds.IF[0], nds.IE[1], nds.IF[1]); } }
        { static const int dbg_ = getenv("CW_SNDDBG") ? atoi(getenv("CW_SNDDBG")) : 0; if (dbg_ && gWork && i % dbg_ == 0) {   // debug: driver players and voices
            fprintf(stderr, "SND f%d", i);
            for (int p = 0; p < 16; p++) { u32 pa = plAddr(p); if (!(rd8(pa) & 1)) continue; u8 t0 = rd8(pa + 8); u32 b = t0 < 32 ? rd32(trAddr(t0) + 0x24) : 0;
                fprintf(stderr, " | P%d fl=%02x vol=%d fad=%d t0=%d base=%08x [%02x %02x %02x %02x %02x %02x %02x %02x]", p, rd8(pa), rd8(pa + 5), (s16)rd16(pa + 6), t0, b, rd8(b), rd8(b+1), rd8(b+2), rd8(b+3), rd8(b+4), rd8(b+5), rd8(b+6), rd8(b+7)); }
            fprintf(stderr, " | hw"); for (int c = 0; c < 16; c++) { SPUChannel& ch = nds.SPU.Channels[c]; if ((ch.Cnt >> 31) & 1) fprintf(stderr, " %d:%c%08x", c, (rd8(chAddr(c) + 3) & 1) ? 'd' : 'x', ch.SrcAddr); }
            fprintf(stderr, "\n"); } }
        s32 hdr[64] = {0};
        hdr[0] = 0x57524843; hdr[1] = i; hdr[2] = (s32)nds.GPU.GPU2D_A.DispCnt; hdr[3] = (s32)nds.GPU.GPU2D_B.DispCnt; hdr[4] = nds.PowerControl9; hdr[5] = (s32)nds.GPU.GPU3D.RenderNumPolygons;
        const bool pic = !(fl & 4);
        const u32 dcA = nds.GPU.GPU2D_A.DispCnt;
        const bool hi = melonDS::Exp3DOn && pic && (dcA & 0x8) && (dcA & 0x100) && ((dcA >> 16) & 3) == 1;   // 3D shown on engine A, normal display mode
        hdr[6] = (pic ? 1 : 0) | 2 | (hi ? 4 : 0); hdr[7] = nds.GPU.MasterBrightnessA; hdr[27] = (s32)(s16)(nds.GPU.GPU3D.GetRenderXPos() << 7) >> 7;
        hdr[8] = gM.seqActive ? gSeq[gM.seqK].id : -1; hdr[9] = gM.seqActive; hdr[10] = gM.seqFader; hdr[11] = gM.seqVol; hdr[12] = gM.seqStarts; hdr[13] = gM.seqPlayer; hdr[14] = gM.seqPaused;
        hdr[16] = gM.strmActive ? gStrm[gM.strmK].id : -1; hdr[17] = gM.strmActive; hdr[18] = gM.strmVol; hdr[19] = gM.strmShift; hdr[20] = gM.strmStarts; hdr[21] = i - gM.strmLastRead;
        hdr[24] = (s32)gWork; hdr[25] = (s32)gM.mutedMask; hdr[26] = (s32)gM.driverMask;
        exportParty(hdr);
        put(hdr, sizeof hdr);
        { int n = nds.SPU.GetOutputSize(); if (n > 4096) n = 4096; n = nds.SPU.ReadOutput(ab.data(), n); u32 nn = (u32)n; put(&nn, 4); if (n) put(ab.data(), (size_t)n * 4); }
        if (pic) { void *t = nullptr, *b = nullptr;
            if (nds.GPU.GetFramebuffers(&t, &b) && t && b) { const u32* s0 = (const u32*)t; const u32* s1 = (const u32*)b;
                for (int p = 0; p < 256 * 192; p++) { u32 c = s0[p]; rgb[p*3] = c >> 16; rgb[p*3+1] = c >> 8; rgb[p*3+2] = c; c = s1[p]; rgb[(256*192+p)*3] = c >> 16; rgb[(256*192+p)*3+1] = c >> 8; rgb[(256*192+p)*3+2] = c; } }
            put(rgb.data(), rgb.size()); }
        if (hi) {
            put(&melonDS::Exp3DShownSt, sizeof(melonDS::Exp3DState));
            u32 nd = 0; for (int b = 0; b < 160; b++) nd += melonDS::Exp3DTexDirty[b]; put(&nd, 4);
            for (u32 b = 0; b < 160; b++) if (melonDS::Exp3DTexDirty[b]) { put(&b, 4); put(melonDS::Exp3DTexShadow + b * 4096, 4096); melonDS::Exp3DTexDirty[b] = 0; }
            u32 np = (u32)melonDS::Exp3DShown.size(); put(&np, 4); if (np) put(melonDS::Exp3DShown.data(), np * sizeof(melonDS::Exp3DPoly));
            put(melonDS::Hi3DMask, sizeof melonDS::Hi3DMask); put(melonDS::Hi3DUnd, sizeof melonDS::Hi3DUnd); }
        if (savePath && saveWrite && i % 30 == 29 && nds.GetNDSSave()) {
            const u8* sv = nds.GetNDSSave(); u32 sl = nds.GetNDSSaveLength();
            if (saveSnap.size() != sl || memcmp(saveSnap.data(), sv, sl) != 0) {
                std::string tmp = std::string(savePath) + ".tmp"; { std::ofstream o(tmp, std::ios::binary); o.write((const char*)sv, sl); }
                std::remove(savePath); std::rename(tmp.c_str(), savePath); saveSnap.assign(sv, sv + sl); } }
        if (i == dumpAt) { std::ofstream o(getenv("CW_RAMDUMP") ? getenv("CW_RAMDUMP") : "ramdump.bin", std::ios::binary); o.write((const char*)nds.MainRAM, 4 << 20); o.write((const char*)nds.ARM7WRAM, 0x10000); fprintf(stderr, "RAM dumped at frame %d\n", i); }
        fflush(stdout);
    }
    return 0;
}
