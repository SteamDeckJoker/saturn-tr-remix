// A Cinepak encoder for the Saturn's player (saturn/cinepak.cpp): the same bitstream as ffmpeg's, chosen by what
// each byte buys. Two thirds of ffmpeg's frames are codebooks, 6 bytes an entry; here an entry stays only where the
// error it saves is worth its bytes, and the blocks' ways (kept, V1, V4) and the codebooks are settled together.
//
//   cpkenc IN.rgb LINES LAMBDA OUT.cpk [FIRST COUNT]
//
// IN.rgb: 320-pixel rgb24 frames. LAMBDA: squared error (over a pixel's brightness, colour at CW) a bit must save:
// smaller is better and bigger. OUT.cpk: each frame as its length (4 bytes, big-endian) and its bytes. Every 12th
// frame is a keyframe. Each strip uses only entries it sent itself (the strip rule, tools/cinepak.py).
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
using namespace std;

typedef vector<uint8_t> Bytes;
struct Vec { float a[8]; };         // 4 brightnesses, u, v, scaled so a plain squared distance is the error
typedef vector<Vec> Book;

static const int W = 320, BW = W / 4, GOP = 12;
static const float CW = 0.5f;       // the weight of a pixel's u and v errors
static const float ENTRY_BITS = 48;
static const float SU4 = 2 * sqrtf(CW), SU1 = 4 * sqrtf(CW);     // a V4 entry's colour covers 4 pixels, V1's 16
static int H;
static float lam;

static inline float dist(const float* a, const float* b)
{
    float s = 0;
    for (int i = 0; i < 8; i++) { float d = a[i] - b[i]; s += d * d; }
    return s;
}
static int clamp8(int i) { return i < 0 ? 0 : i > 255 ? 255 : i; }
static float clampTo(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

// assignments and the two nearest entries
static void nearest(const Book& b, const float* v, int& bi, float& bd)
{
    bd = 1e30f; bi = 0;
    for (size_t k = 0; k < b.size(); k++) { float d = dist(b[k].a, v); if (d < bd) { bd = d; bi = k; } }
}

static void recentre(Book& b, const vector<Vec>& x, const vector<int>& at)
{
    vector<Vec> s(b.size()); vector<int> c(b.size());
    for (auto& v : s) memset(&v, 0, sizeof v);
    for (size_t i = 0; i < x.size(); i++) { for (int j = 0; j < 8; j++) s[at[i]].a[j] += x[i].a[j]; c[at[i]]++; }
    for (size_t k = 0; k < b.size(); k++) if (c[k]) for (int j = 0; j < 8; j++) b[k].a[j] = s[k].a[j] / c[k];
}

static void train(Book& b, const vector<Vec>& x, int n, int iters)
{
    const size_t N = x.size();
    vector<float> bd(N, 1e30f); vector<int> bi(N, 0);
    auto upd = [&](int k) { for (size_t i = 0; i < N; i++) { float d = dist(b[k].a, x[i].a); if (d < bd[i]) { bd[i] = d; bi[i] = k; } } };
    if (b.empty()) b.push_back(x[N / 2]);
    for (size_t k = 0; k < b.size(); k++) upd(k);
    uint32_t r = 12345;
    while ((int)b.size() < n)
    {
        double s = 0; for (auto d : bd) s += d;
        if (s < N * 0.3) break;
        r = r * 1103515245 + 12345;
        double t = s * ((r >> 8) % 65536) / 65536.0;
        size_t i = 0;
        for (; i < N - 1; i++) { t -= bd[i]; if (t <= 0) break; }
        if (bd[i] <= 0) { size_t m = 0; for (size_t j = 0; j < N; j++) if (bd[j] > bd[m]) m = j; i = m; if (bd[i] <= 0) break; }
        b.push_back(x[i]); upd(b.size() - 1);
    }
    for (int it = 0; it < iters; it++)
    {
        recentre(b, x, bi);
        fill(bd.begin(), bd.end(), 1e30f);
        for (size_t k = 0; k < b.size(); k++) upd(k);
    }
}

// entries whose bytes cost more than the error they save, out
static void prune(Book& b, const vector<Vec>& x)
{
    const size_t N = x.size(); const int K = b.size();
    if (K < 2) return;
    vector<int> b1(N), b2(N); vector<float> e1(N), e2(N); vector<char> dead(K, 0);
    auto scan = [&](size_t i) {
        e1[i] = e2[i] = 1e30f; b1[i] = b2[i] = -1;
        for (int k = 0; k < K; k++) if (!dead[k]) {
            float d = dist(b[k].a, x[i].a);
            if (d < e1[i]) { e2[i] = e1[i]; b2[i] = b1[i]; e1[i] = d; b1[i] = k; }
            else if (d < e2[i]) { e2[i] = d; b2[i] = k; }
        } };
    for (size_t i = 0; i < N; i++) scan(i);
    vector<float> loss(K);
    for (int alive = K; alive > 1;)
    {
        fill(loss.begin(), loss.end(), 0);
        for (size_t i = 0; i < N; i++) loss[b1[i]] += e2[i] - e1[i];
        vector<pair<float, int>> o;
        for (int k = 0; k < K; k++) if (!dead[k] && loss[k] < lam * ENTRY_BITS) o.push_back({ loss[k], k });
        if (o.empty()) break;
        sort(o.begin(), o.end());
        int take = min(max(1, (int)o.size() / 5), alive - 1);
        for (int t = 0; t < take; t++) dead[o[t].second] = 1;
        alive -= take;
        for (size_t i = 0; i < N; i++) if (dead[b1[i]] || (b2[i] >= 0 && dead[b2[i]])) scan(i);
    }
    Book n; vector<int> to(K, 0);
    for (int k = 0; k < K; k++) if (!dead[k]) { to[k] = n.size(); n.push_back(b[k]); }
    for (auto& i : b1) i = to[i];
    b = n;
    recentre(b, x, b1);
}

static void quantise(Book& b, float ys, float us)
{
    for (auto& z : b) {
        for (int k = 0; k < 4; k++) z.a[k] = clampTo(rintf(z.a[k] / ys), 0, 255) * ys;
        for (int k = 4; k < 6; k++) z.a[k] = clampTo(rintf(z.a[k] / us), -128, 127) * us;
    }
}

struct Yuv { vector<float> y, u, v; };
static void toYuv(const Bytes& s, Yuv& o)
{
    int n = W * H; o.y.resize(n); o.u.resize(n); o.v.resize(n);
    for (int i = 0; i < n; i++) {
        float r = s[3 * i], g = s[3 * i + 1], b = s[3 * i + 2], y = (2 * r + 4 * g + b) / 7;
        o.y[i] = y; o.u[i] = (b - y) / 2; o.v[i] = (r - y) / 2;
    }
}

static void put16(Bytes& o, int v) { o.push_back(v >> 8); o.push_back(v); }
static void put24(Bytes& o, int v) { o.push_back(v >> 16); put16(o, v); }
static void set24(Bytes& o, size_t at, int v) { o[at] = v >> 16; o[at + 1] = v >> 8; o[at + 2] = v; }

// a strip's block rows r0 to r1 - 1: its bytes appended, its pixels into rec; returns error + lambda * bits
static double strip(const Yuv& cur, const Yuv* ref, int r0, int r1, Bytes& out, Bytes& rec)
{
    enum { KEEP, V1, V4 };
    const int nb = (r1 - r0) * BW;
    vector<Vec> x4(nb * 4), x1(nb);
    vector<float> keep(nb, 1e30f), base1(nb, 0);
    memset(x4.data(), 0, x4.size() * sizeof(Vec)); memset(x1.data(), 0, x1.size() * sizeof(Vec));
    for (int b = 0; b < nb; b++)
    {
        const int bx = b % BW * 4, by = (r0 + b / BW) * 4;
        float m[4] = { 0 }, U = 0, Z = 0;
        for (int q = 0; q < 4; q++) {
            const int o = (by + (q >> 1) * 2) * W + bx + (q & 1) * 2;
            Vec& z = x4[b * 4 + q]; float u = 0, v = 0;
            for (int k = 0; k < 4; k++) { int i = o + (k >> 1) * W + (k & 1); z.a[k] = cur.y[i]; m[q] += cur.y[i] / 4; u += cur.u[i] / 4; v += cur.v[i] / 4; }
            z.a[4] = u * SU4; z.a[5] = v * SU4; U += u / 4; Z += v / 4;
        }
        Vec& z = x1[b];
        for (int q = 0; q < 4; q++) z.a[q] = m[q] * 2;
        z.a[4] = U * SU1; z.a[5] = Z * SU1;
        for (int q = 0; q < 4; q++) {
            for (int k = 0; k < 4; k++) { float d = x4[b * 4 + q].a[k] - m[q]; base1[b] += d * d; }
            float du = x4[b * 4 + q].a[4] - U * SU4, dv = x4[b * 4 + q].a[5] - Z * SU4;
            base1[b] += du * du + dv * dv;
        }
        if (ref) {
            float e = 0;
            for (int j = 0; j < 4; j++) {
                // the colour kept is the entry's, flat over 2x2: compared with the 2x2's own, as V1 and V4 are
                for (int i = 0; i < 4; i++) { int a = (by + j) * W + bx + i; float d = cur.y[a] - ref->y[a]; e += d * d; }
            }
            for (int q = 0; q < 4; q++) {
                const int o = (by + (q >> 1) * 2) * W + bx + (q & 1) * 2; float du = 0, dv = 0;
                for (int k = 0; k < 4; k++) { int i = o + (k >> 1) * W + (k & 1); du += cur.u[i] - ref->u[i]; dv += cur.v[i] - ref->v[i]; }
                e += CW * (du * du + dv * dv) / 4;
            }
            keep[b] = e;
        }
    }
    vector<int> way(nb, V4), i4(nb * 4), i1(nb);
    for (int b = 0; b < nb; b++) { if (ref && keep[b] < lam * 16) way[b] = KEEP; else if (base1[b] < lam * 40) way[b] = V1; }
    Book B4, B1;
    const int coded = ref ? 1 : 0;
    auto choose = [&](bool fixed) {
        double J = 0;
        for (int b = 0; b < nb; b++) {
            float e4 = B4.empty() ? 1e30f : 0, e1 = 1e30f, d;
            if (!B4.empty() && (!fixed || way[b] == V4)) for (int q = 0; q < 4; q++) { nearest(B4, x4[b * 4 + q].a, i4[b * 4 + q], d); e4 += d; }
            if (!B1.empty() && (!fixed || way[b] == V1)) { nearest(B1, x1[b].a, i1[b], d); e1 = d + base1[b]; }
            const float j[3] = { ref ? keep[b] + lam : 1e35f, e1 + lam * (9 + coded), e4 + lam * (33 + coded) };
            if (!fixed) way[b] = j[KEEP] <= j[V1] && j[KEEP] <= j[V4] ? KEEP : j[V1] <= j[V4] ? V1 : V4;
            J += j[way[b]];
        }
        return J;
    };
    for (int it = 0; it < 5; it++)
    {
        vector<Vec> t4, t1;
        for (int b = 0; b < nb; b++) { if (way[b] == V4) for (int q = 0; q < 4; q++) t4.push_back(x4[b * 4 + q]); if (way[b] == V1) t1.push_back(x1[b]); }
        if (it == 0 || it == 2) { B4.clear(); B1.clear(); }
        if (t4.empty()) B4.clear(); else { train(B4, t4, min(256, (int)t4.size()), 2); prune(B4, t4); }
        if (t1.empty()) B1.clear(); else { train(B1, t1, min(256, (int)t1.size()), 2); prune(B1, t1); }
        quantise(B4, 1, SU4); quantise(B1, 2, SU1);
        choose(false);
    }
    // the unused out, each entry moved to the middle of what it stands for
    double J = 0;
    for (int pass = 0; pass < 2; pass++)
    {
        for (int w = 0; w < 2; w++) {
            Book& B = w ? B1 : B4; vector<int>& at = w ? i1 : i4; const int per = w ? 1 : 4;
            vector<int> to(B.size(), -1); Book n; vector<Vec> x; vector<int> a;
            for (int b = 0; b < nb; b++) if (way[b] == (w ? V1 : V4)) for (int q = 0; q < per; q++) {
                int& i = at[b * per + q];
                if (to[i] < 0) { to[i] = n.size(); n.push_back(B[i]); }
                i = to[i]; x.push_back((w ? x1 : x4)[b * per + q]); a.push_back(i);
            }
            recentre(n, x, a); quantise(n, w ? 2 : 1, w ? SU1 : SU4); B = n;
        }
        J = choose(true);
    }
    // entries that fell out of use in the last pass
    for (int w = 0; w < 2; w++) {
        Book& B = w ? B1 : B4; vector<int>& at = w ? i1 : i4; const int per = w ? 1 : 4;
        vector<int> to(B.size(), -1); Book n;
        for (int b = 0; b < nb; b++) if (way[b] == (w ? V1 : V4)) for (int q = 0; q < per; q++) {
            int& i = at[b * per + q]; if (to[i] < 0) { to[i] = n.size(); n.push_back(B[i]); } i = to[i];
        }
        B = n;
    }

    const size_t start = out.size();
    out.push_back(ref ? 0x11 : 0x10); put24(out, 0); put16(out, 0); put16(out, 0); put16(out, (r1 - r0) * 4); put16(out, W);
    for (int w = 0; w < 2; w++) {
        const Book& B = w ? B1 : B4; const float ys = w ? 2 : 1, us = w ? SU1 : SU4;
        if (B.empty()) continue;
        out.push_back(w ? 0x22 : 0x20); put24(out, 4 + 6 * B.size());
        for (auto& z : B) { for (int k = 0; k < 4; k++) out.push_back((int)lrintf(z.a[k] / ys)); for (int k = 4; k < 6; k++) out.push_back((int)lrintf(z.a[k] / us)); }
    }
    const size_t vec = out.size();
    out.push_back(ref ? 0x31 : 0x30); put24(out, 0);
    size_t slot = 0; int used = 32; uint32_t word = 0;
    auto store = [&]() { if (slot) for (int k = 0; k < 4; k++) out[slot + k] = word >> (24 - 8 * k); };
    auto bit = [&](bool v) { if (used == 32) { store(); slot = out.size(); out.resize(slot + 4); word = 0; used = 0; } if (v) word |= 0x80000000u >> used; used++; };
    for (int b = 0; b < nb; b++)
    {
        const int bx = b % BW * 4, by = (r0 + b / BW) * 4;
        if (ref) { bit(way[b] != KEEP); if (way[b] == KEEP) continue; }
        bit(way[b] == V4);
        if (way[b] == V4) for (int q = 0; q < 4; q++) out.push_back(i4[b * 4 + q]); else out.push_back(i1[b]);
        for (int j = 0; j < 4; j++) for (int i = 0; i < 4; i++) {
            const int q = (j >> 1) * 2 + (i >> 1); const bool v4 = way[b] == V4;
            const float* z = v4 ? B4[i4[b * 4 + q]].a : B1[i1[b]].a;
            const int y = v4 ? lrintf(z[(j & 1) * 2 + (i & 1)]) : lrintf(z[q] / 2), u = lrintf(z[4] / (v4 ? SU4 : SU1)), v = lrintf(z[5] / (v4 ? SU4 : SU1));
            uint8_t* o = &rec[((by + j) * W + bx + i) * 3];
            o[0] = clamp8(y + 2 * v); o[1] = clamp8(y - u / 2 - v); o[2] = clamp8(y + 2 * u);
        }
    }
    store();
    set24(out, vec + 1, out.size() - vec); set24(out, start + 1, out.size() - start);
    double e = 0;       // J's bits are the blocks'; the real bytes count
    for (int b = 0; b < nb; b++) e += lam * (way[b] == KEEP ? 1 : way[b] == V1 ? 9 + coded : 33 + coded);
    return J - e + lam * 8 * (out.size() - start);
}

int main(int argc, char** argv)
{
    if (argc < 5) { fprintf(stderr, "cpkenc IN.rgb LINES LAMBDA OUT.cpk [FIRST COUNT]\n"); return 2; }
    H = atoi(argv[2]); lam = atof(argv[3]);
    const long first = argc > 5 ? atol(argv[5]) : 0, count = argc > 6 ? atol(argv[6]) : 1 << 30;
    FILE* in = fopen(argv[1], "rb"); FILE* out = fopen(argv[4], "wb");
    if (!in || !out) { perror("cpkenc"); return 1; }
    fseek(in, first * W * H * 3, SEEK_SET);
    Bytes pic(W * H * 3), prev(W * H * 3);
    const int rows = H / 4; const int counts[] = { 1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20 }; const int NC = 11;
    int at = 6;
    for (long f = 0; f < count && fread(pic.data(), 1, pic.size(), in) == pic.size(); f++)
    {
        const bool key = f % GOP == 0;
        Yuv cur, ref; toYuv(pic, cur); if (!key) toYuv(prev, ref);
        Bytes best, bestRec; double bestJ = 1e99; int bestAt = at;
        double tried[NC]; fill(tried, tried + NC, -1);
        auto attempt = [&](int a) {
            if (a < 0 || a >= NC || tried[a] >= 0) return;
            Bytes o, rec = prev; double J = 0; const int S = counts[a];
            o.push_back(key ? 0 : 1); put24(o, 0); put16(o, W); put16(o, H); put16(o, S);
            for (int s = 0; s < S; s++) J += strip(cur, key ? nullptr : &ref, s * rows / S, (s + 1) * rows / S, o, rec);
            set24(o, 1, o.size());
            tried[a] = J; if (J < bestJ) { bestJ = J; best = o; bestRec = rec; bestAt = a; }
        };
        // the strip count: one step about the last frame of its kind, further while it helps
        static int last[2] = { 6, 6 }; at = last[key];
        attempt(at);
        if (key || f % 3 == 1) { attempt(at - 1); attempt(at + 1); for (int k = 0; k < 4 && bestAt != at; k++) { int d = bestAt > at ? 1 : -1; at = bestAt; attempt(at + d); } }
        last[key] = bestAt;
        uint8_t n[4] = { uint8_t(best.size() >> 24), uint8_t(best.size() >> 16), uint8_t(best.size() >> 8), uint8_t(best.size()) };
        fwrite(n, 1, 4, out); fwrite(best.data(), 1, best.size(), out);
        prev = bestRec;
    }
    return fclose(out) ? 1 : 0;
}
