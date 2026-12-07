/* SPDX-License-Identifier: GPL-3.0-only */
/* Silverspot (2026-12-07): the shader scavenger's plain-C core (roadmap S7; docs/silverspot/shader-scavenger.md).
 *
 * Finds Direct3D 10/11 shader programs (DXBC containers) in a game's files and works out the keys DXMT's shader cache looks
 * them up by, so tools/patch-winemetal-shader-scavenge.py can convert them with airconv before the game first runs:
 *   - ssx_dxbc_at: a container whose sizes, chunk table and checksum (DXBC's MD5 variant, as vkd3d's checksum.c and
 *     tests/host/check-dx-tests.py) all add up;
 *   - ssx_dxbc_info: program type, model, a vertex shader's non-system inputs, a pixel shader's colour targets;
 *   - ssx_variants: the (bytecode SHA-1, variant digest) keys and function names of the variants that do not depend on the
 *     game's input layouts or pipeline state (dxmt/src/d3d11/d3d11_shader.cpp, CreateVariantShader);
 *   - containers: loose files, Unity's UnityFS bundles (LZ4, LZ4HC, LZMA blocks) and the compressed shader blobs inside Unity
 *     serialized files, Unreal's ShaderArchive (.ushaderbytecode, version 2, per-shader LZ4 or zlib). Oodle and encrypted
 *     data are counted as skipped.
 * Header only, no allocation it does not free, every read checked against its buffer (tests/host/shaders/scan_test.c runs it
 * under ASan and UBSan). zlib and LZMA come from the caller (struct ssx_codecs); LZ4 blocks are decoded here. */
#ifndef SILVERSPOT_SHADER_SCAN_H
#define SILVERSPOT_SHADER_SCAN_H

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define SSX_MAX_DXBC (16u << 20)       /* a container larger than this is not a shader */
#define SSX_MAX_CHUNKS 64u
#define SSX_MAX_BLOB (64u << 20)       /* a decompressed blob or block larger than this is skipped */
#ifndef SSX_WINDOW
#define SSX_WINDOW (64u << 20)         /* scanning window over a file or stream */
#define SSX_OVERLAP (24u << 20)        /* ... of which this much is scanned again with the next window */
#endif
#define SSX_MAX_LIST 256u              /* entries in one of Unity's shader blob lists */

static inline uint32_t ssx_rd32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static inline uint64_t ssx_rd64(const uint8_t *p) { return (uint64_t)ssx_rd32(p) | (uint64_t)ssx_rd32(p + 4) << 32; }
static inline uint32_t ssx_be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | (uint32_t)p[3]; }
static inline uint64_t ssx_be64(const uint8_t *p) { return (uint64_t)ssx_be32(p) << 32 | ssx_be32(p + 4); }
static inline void ssx_wr32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }

/* ------------------------------------------------------------------ the DXBC checksum */

static const uint32_t ssx_md5_k[64] = {
  0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501, 0x698098d8, 0x8b44f7af,
  0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821, 0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa,
  0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8, 0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed, 0xa9e3e905, 0xfcefa3f8,
  0x676f02d9, 0x8d2a4c8a, 0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70,
  0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665, 0xf4292244, 0x432aff97,
  0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1, 0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1,
  0xf7537e82, 0xbd3af235, 0x2ad7d2bb, 0xeb86d391};
static const uint8_t ssx_md5_s[64] = {7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 7, 12, 17, 22, 5, 9,  14, 20, 5, 9,
                                      14, 20, 5, 9,  14, 20, 5, 9,  14, 20, 4, 11, 16, 23, 4, 11, 16, 23, 4, 11, 16, 23,
                                      4, 11, 16, 23, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21, 6, 10, 15, 21};

static void ssx_md5_block(uint32_t st[4], const uint8_t *blk) {
  uint32_t m[16], a = st[0], b = st[1], c = st[2], d = st[3];
  for (int i = 0; i < 16; i++) m[i] = ssx_rd32(blk + 4 * i);
  for (int i = 0; i < 64; i++) {
    uint32_t f, g;
    if (i < 16) { f = d ^ (b & (c ^ d)); g = (uint32_t)i; }
    else if (i < 32) { f = c ^ (d & (b ^ c)); g = (uint32_t)(5 * i + 1) % 16; }
    else if (i < 48) { f = b ^ c ^ d; g = (uint32_t)(3 * i + 5) % 16; }
    else { f = c ^ (b | ~d); g = (uint32_t)(7 * i) % 16; }
    f = f + a + ssx_md5_k[i] + m[g];
    a = d; d = c; c = b;
    b = b + ((f << ssx_md5_s[i]) | (f >> (32 - ssx_md5_s[i])));
  }
  st[0] += a; st[1] += b; st[2] += c; st[3] += d;
}

/* The checksum of the bytes after a container's 20-byte header: MD5's rounds with DXBC's own final block. */
static void ssx_dxbc_checksum(const uint8_t *data, size_t n, uint8_t out[16]) {
  uint32_t st[4] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476};
  uint8_t buf[64];
  size_t full = n / 64, rest = n % 64, count;
  uint32_t bits = (uint32_t)(n << 3);
  for (size_t i = 0; i < full; i++) ssx_md5_block(st, data + 64 * i);
  memset(buf, 0, sizeof buf);
  memcpy(buf, data + 64 * full, rest);
  buf[rest] = 0x80;
  count = rest + 1;
  if (64 - count < 8) {
    ssx_md5_block(st, buf);
    memset(buf, 0, sizeof buf);
  } else {
    memmove(buf + 4, buf, count);
    memset(buf + 4 + count, 0, 64 - 4 - count);
  }
  ssx_wr32(buf, bits);
  ssx_wr32(buf + 60, (bits >> 2) | 1);
  ssx_md5_block(st, buf);
  for (int i = 0; i < 4; i++) ssx_wr32(out + 4 * i, st[i]);
}

/* The size of the DXBC container at p (avail bytes readable there), or 0 when it is not one whose sizes, chunks and checksum
 * add up. */
static uint32_t ssx_dxbc_at(const uint8_t *p, size_t avail) {
  uint32_t total, count;
  uint8_t sum[16];
  if (avail < 32 || memcmp(p, "DXBC", 4) || ssx_rd32(p + 20) != 1) return 0;
  total = ssx_rd32(p + 24);
  count = ssx_rd32(p + 28);
  if (count == 0 || count > SSX_MAX_CHUNKS || total > avail || total > SSX_MAX_DXBC || total < 32 + 4 * count) return 0;
  for (uint32_t i = 0; i < count; i++) {
    uint32_t off = ssx_rd32(p + 32 + 4 * i);
    if (off < 32 + 4 * count || off > total - 8 || ssx_rd32(p + off + 4) > total - 8 - off) return 0;
  }
  ssx_dxbc_checksum(p + 20, total - 20, sum);
  return memcmp(sum, p + 4, 16) ? 0 : total;
}

/* A chunk's data and size by its four characters, from a container ssx_dxbc_at accepted. */
static const uint8_t *ssx_dxbc_chunk(const uint8_t *p, const char *fourcc, uint32_t *size) {
  uint32_t count = ssx_rd32(p + 28);
  for (uint32_t i = 0; i < count; i++) {
    uint32_t off = ssx_rd32(p + 32 + 4 * i);
    if (!memcmp(p + off, fourcc, 4)) {
      *size = ssx_rd32(p + off + 4);
      return p + off + 8;
    }
  }
  return NULL;
}

enum { SSX_PS = 0, SSX_VS = 1, SSX_GS = 2, SSX_HS = 3, SSX_DS = 4, SSX_CS = 5 };

struct ssx_info {
  int kind;               /* SSX_PS ... SSX_CS, -1 when the container holds no program */
  int major, minor;
  int vs_inputs;          /* vertex shader inputs that are not system values (these need the game's input layout) */
  uint32_t ps_targets;    /* SV_Target registers a pixel shader writes */
};

/* Whether a signature element's name, at offset off of the chunk's data, starts with prefix (ASCII, any case). */
static int ssx_name_is(const uint8_t *d, uint32_t size, uint32_t off, const char *prefix, int whole) {
  size_t k = 0;
  if (off >= size) return 0;
  for (; prefix[k]; k++) {
    char c;
    if (off + k >= size) return 0;
    c = (char)d[off + k];
    if (c >= 'a' && c <= 'z') c = (char)(c - 32);
    if (c != (prefix[k] >= 'a' && prefix[k] <= 'z' ? prefix[k] - 32 : prefix[k])) return 0;
  }
  return !whole || (off + k < size && d[off + k] == 0);
}

/* A signature chunk's elements: whether each is a system value (a system-value type, or a name starting with SV_), whether
 * it is SV_Target, and its register. ISGN/OSGN: 24 bytes each, OSG5: 28 (stream first), ISG1/OSG1: 32 (stream first,
 * minimum precision last). fxc writes SV_Target with no system-value type, so names are looked at too. Returns the element
 * count, or -1 when the chunk is cut. */
static int ssx_signature(const uint8_t *d, uint32_t size, int stride, int first, uint8_t *sys, uint8_t *target, uint32_t *reg) {
  uint32_t n;
  if (size < 8) return -1;
  n = ssx_rd32(d);
  if (n > 128 || ssx_rd32(d + 4) != 8 || 8 + (uint64_t)n * (uint32_t)stride > size) return -1;
  for (uint32_t i = 0; i < n; i++) {
    const uint8_t *e = d + 8 + i * (uint32_t)stride + first;
    uint32_t name = ssx_rd32(e), sv = ssx_rd32(e + 8);
    target[i] = (uint8_t)(sv == 64 || ssx_name_is(d, size, name, "SV_Target", 1));
    sys[i] = (uint8_t)(sv != 0 || ssx_name_is(d, size, name, "SV_", 0));
    reg[i] = ssx_rd32(e + 16);
  }
  return (int)n;
}

static int ssx_dxbc_info(const uint8_t *p, struct ssx_info *out) {
  uint32_t size, reg[128];
  uint8_t sys[128], target[128];
  const uint8_t *d;
  int n;
  memset(out, 0, sizeof *out);
  out->kind = -1;
  if (!(d = ssx_dxbc_chunk(p, "SHEX", &size)) && !(d = ssx_dxbc_chunk(p, "SHDR", &size))) return 0;
  if (size < 8) return 0;
  {
    uint32_t v = ssx_rd32(d);
    out->kind = (int)(v >> 16);
    out->major = (int)((v >> 4) & 15);
    out->minor = (int)(v & 15);
    if (out->kind > SSX_CS) { out->kind = -1; return 0; }
  }
  if (out->kind == SSX_VS) {
    if ((d = ssx_dxbc_chunk(p, "ISGN", &size))) n = ssx_signature(d, size, 24, 0, sys, target, reg);
    else if ((d = ssx_dxbc_chunk(p, "ISG1", &size))) n = ssx_signature(d, size, 32, 4, sys, target, reg);
    else n = 0;
    if (n < 0) { out->kind = -1; return 0; }
    for (int i = 0; i < n; i++) out->vs_inputs += !sys[i];
  } else if (out->kind == SSX_PS) {
    if ((d = ssx_dxbc_chunk(p, "OSGN", &size))) n = ssx_signature(d, size, 24, 0, sys, target, reg);
    else if ((d = ssx_dxbc_chunk(p, "OSG5", &size))) n = ssx_signature(d, size, 28, 4, sys, target, reg);
    else if ((d = ssx_dxbc_chunk(p, "OSG1", &size))) n = ssx_signature(d, size, 32, 4, sys, target, reg);
    else n = 0;
    if (n < 0) { out->kind = -1; return 0; }
    for (int i = 0; i < n; i++)
      if (target[i] && reg[i] < 8) out->ps_targets |= 1u << reg[i];
  }
  return 1;
}

/* ------------------------------------------------------------------ SHA-1 (DXMT's Sha1HashState) */

struct ssx_sha1 { uint32_t h[5]; uint64_t len; uint8_t buf[64]; size_t n; };

static void ssx_sha1_block(uint32_t h[5], const uint8_t *b) {
  uint32_t w[80], a = h[0], bb = h[1], c = h[2], d = h[3], e = h[4];
  for (int i = 0; i < 16; i++) w[i] = ssx_be32(b + 4 * i);
  for (int i = 16; i < 80; i++) { uint32_t x = w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]; w[i] = (x << 1) | (x >> 31); }
  for (int i = 0; i < 80; i++) {
    uint32_t f, k, t;
    if (i < 20) { f = (bb & c) | (~bb & d); k = 0x5a827999; }
    else if (i < 40) { f = bb ^ c ^ d; k = 0x6ed9eba1; }
    else if (i < 60) { f = (bb & c) | (bb & d) | (c & d); k = 0x8f1bbcdc; }
    else { f = bb ^ c ^ d; k = 0xca62c1d6; }
    t = ((a << 5) | (a >> 27)) + f + e + k + w[i];
    e = d; d = c; c = (bb << 30) | (bb >> 2); bb = a; a = t;
  }
  h[0] += a; h[1] += bb; h[2] += c; h[3] += d; h[4] += e;
}

static void ssx_sha1_init(struct ssx_sha1 *s) {
  static const uint32_t iv[5] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0};
  memcpy(s->h, iv, sizeof iv);
  s->len = 0;
  s->n = 0;
}

static void ssx_sha1_update(struct ssx_sha1 *s, const void *data, size_t n) {
  const uint8_t *p = (const uint8_t *)data;
  s->len += n;
  while (n) {
    size_t take = 64 - s->n < n ? 64 - s->n : n;
    if (s->n == 0 && n >= 64) { ssx_sha1_block(s->h, p); p += 64; n -= 64; continue; }
    memcpy(s->buf + s->n, p, take);
    s->n += take; p += take; n -= take;
    if (s->n == 64) { ssx_sha1_block(s->h, s->buf); s->n = 0; }
  }
}

static void ssx_sha1_final(struct ssx_sha1 *s, uint8_t out[20]) {
  uint64_t bits = s->len * 8;
  uint8_t pad = 0x80, zero = 0, lenb[8];
  ssx_sha1_update(s, &pad, 1);
  while (s->n != 56) ssx_sha1_update(s, &zero, 1);
  for (int i = 0; i < 8; i++) lenb[i] = (uint8_t)(bits >> (56 - 8 * i));
  ssx_sha1_update(s, lenb, 8);
  for (int i = 0; i < 5; i++) {
    out[4 * i] = (uint8_t)(s->h[i] >> 24); out[4 * i + 1] = (uint8_t)(s->h[i] >> 16);
    out[4 * i + 2] = (uint8_t)(s->h[i] >> 8); out[4 * i + 3] = (uint8_t)s->h[i];
  }
}

static void ssx_sha1_of(const void *p, size_t n, uint8_t out[20]) {
  struct ssx_sha1 s;
  ssx_sha1_init(&s);
  ssx_sha1_update(&s, p, n);
  ssx_sha1_final(&s, out);
}

static void ssx_hex(const uint8_t *p, size_t n, char *out) {
  static const char x[] = "0123456789abcdef";
  for (size_t i = 0; i < n; i++) { out[2 * i] = x[p[i] >> 4]; out[2 * i + 1] = x[p[i] & 15]; }
  out[2 * n] = 0;
}

/* ------------------------------------------------------------------ the variants DXMT will look up */

/* One cache entry: the 40-byte key (bytecode SHA-1, variant digest), the function name and the compile arguments. */
struct ssx_variant {
  uint8_t key[40];
  char name[64];
  int kind;
  uint32_t sample_mask, unorm_mask;
  uint8_t dual_source, no_depth;
};

/* Pixel shader variants to make: */
#define SSX_PS_DEPTH 1u       /* a depth buffer bound */
#define SSX_PS_NO_DEPTH 2u    /* none bound (post-processing) */
#define SSX_PS_FLOAT 4u       /* no 8-bit UNORM colour target */
#define SSX_PS_UNORM 8u       /* every written colour target 8-bit UNORM */
#define SSX_PS_DEFAULT (SSX_PS_DEPTH | SSX_PS_NO_DEPTH | SSX_PS_FLOAT | SSX_PS_UNORM)

/* The variants of a program whose digest does not depend on the game's input layouts, geometry or tessellation stages:
 *   compute: ShaderVariantDefault, key (sha, sha), "shader_<8 hex>";
 *   vertex, no inputs other than system values: ShaderVariantVertex without an input layout, no geometry pass-through,
 *     rasterisation on;
 *   pixel: ShaderVariantPixel with sample mask 0xffffffff, no dual-source blending, a depth buffer or none, colour targets
 *     (registers 0 to the highest one written) all 8-bit UNORM or none, as ps_flags says.
 * Geometry, hull and domain programs, and vertex programs with inputs, are compiled with the game's state, so none.
 * Returns the count written to out (at most 4). */
static int ssx_variants(const uint8_t sha[20], const struct ssx_info *si, unsigned ps_flags, struct ssx_variant out[4]) {
  char hex[41], dhex[41];
  int n = 0;
  ssx_hex(sha, 20, hex);
  if (si->major < 4) return 0;
  if (si->kind == SSX_CS) {
    memcpy(out[0].key, sha, 20);
    memcpy(out[0].key + 20, sha, 20);
    memcpy(out[0].name, "shader_", 7);
    memcpy(out[0].name + 7, hex, 8);
    out[0].name[15] = 0;
    out[0].kind = SSX_CS;
    return 1;
  }
  if (si->kind == SSX_VS && si->vs_inputs == 0) {
    uint8_t buf[5] = {0, 0, 0, 0, 0}, dig[20];   /* gs_passthrough (uint32 0), rasterization_disabled (bool false) */
    ssx_sha1_of(buf, sizeof buf, dig);
    ssx_hex(dig, 20, dhex);
    memcpy(out[0].key, sha, 20);
    memcpy(out[0].key + 20, dig, 20);
    memcpy(out[0].name, "vs_", 3);
    memcpy(out[0].name + 3, hex, 8);
    out[0].name[11] = '_';
    memcpy(out[0].name + 12, dhex, 41);
    out[0].kind = SSX_VS;
    return 1;
  }
  if (si->kind == SSX_PS) {
    uint32_t all = 0;
    for (int r = 7; r >= 0; r--)
      if (si->ps_targets >> r & 1) { all = (1u << (r + 1)) - 1; break; }
    for (int depth = 0; depth < 2; depth++) {
      if (!(ps_flags & (depth ? SSX_PS_NO_DEPTH : SSX_PS_DEPTH))) continue;
      for (int unorm = 0; unorm < 2; unorm++) {
        uint8_t buf[10], dig[20];
        struct ssx_variant *v = &out[n];
        if (!(ps_flags & (unorm ? SSX_PS_UNORM : SSX_PS_FLOAT)) || (unorm && !all)) continue;
        v->sample_mask = 0xffffffffu;
        v->unorm_mask = unorm ? all : 0;
        v->dual_source = 0;
        v->no_depth = (uint8_t)depth;
        /* Sha1HashState in CreateVariantShader's order: sample_mask, unorm_output_reg_mask, dual_source_blending,
         * disable_depth_output. */
        ssx_wr32(buf, v->sample_mask);
        ssx_wr32(buf + 4, v->unorm_mask);
        buf[8] = v->dual_source;
        buf[9] = v->no_depth;
        ssx_sha1_of(buf, sizeof buf, dig);
        ssx_hex(dig, 20, dhex);
        memcpy(v->key, sha, 20);
        memcpy(v->key + 20, dig, 20);
        memcpy(v->name, "ps_", 3);
        memcpy(v->name + 3, hex, 8);
        v->name[11] = '_';
        memcpy(v->name + 12, dhex, 41);
        v->kind = SSX_PS;
        n++;
      }
    }
  }
  return n;
}

/* ------------------------------------------------------------------ finding containers */

struct ssx_codecs {
  /* A zlib stream (2-byte header, deflate, Adler-32) into dst; bytes written, or -1. */
  long (*zlib)(const uint8_t *src, size_t sn, uint8_t *dst, size_t dn);
  /* Unity's LZMA: 5 property bytes, then a raw LZMA1 stream; bytes written, or -1. */
  long (*lzma)(const uint8_t *src, size_t sn, uint8_t *dst, size_t dn);
};

struct ssx_sink {
  void (*dxbc)(void *ctx, const uint8_t *p, uint32_t n);   /* every valid container found */
  void *ctx;
  const struct ssx_codecs *codecs;
  volatile const int32_t *cancel;                          /* stops between blocks when non-zero */
  uint64_t containers;                                     /* containers found */
  uint64_t blobs;                                          /* compressed blobs and blocks opened */
  uint64_t skipped;                                        /* blobs that could not be opened (Oodle, encrypted, too large) */
};

static inline int ssx_cancelled(const struct ssx_sink *s) { return s->cancel && *s->cancel; }

/* Every container that starts in buf[0, limit) and fits in buf[0, n). Returns the count. */
static size_t ssx_scan_dxbc(const uint8_t *buf, size_t n, size_t limit, struct ssx_sink *s) {
  size_t i = 0, found = 0;
  if (limit > n) limit = n;
  while (i + 32 <= n && i < limit) {
    const uint8_t *hit = (const uint8_t *)memchr(buf + i, 'D', limit - i);
    uint32_t len;
    if (!hit) break;
    i = (size_t)(hit - buf);
    if (i + 32 <= n && hit[1] == 'X' && hit[2] == 'B' && hit[3] == 'C' && (len = ssx_dxbc_at(hit, n - i))) {
      s->dxbc(s->ctx, hit, len);
      s->containers++;
      found++;
      i += len;
      continue;
    }
    i++;
  }
  return found;
}

/* An LZ4 block (no frame) into exactly dn bytes; bytes written, or -1. */
static long ssx_lz4_block(const uint8_t *src, size_t sn, uint8_t *dst, size_t dn) {
  size_t ip = 0, op = 0;
  while (ip < sn) {
    unsigned token = src[ip++];
    size_t lit = token >> 4, mlen, off;
    if (lit == 15) {
      unsigned b;
      do { if (ip >= sn) return -1; b = src[ip++]; lit += b; } while (b == 255);
    }
    if (lit > sn - ip || lit > dn - op) return -1;
    memcpy(dst + op, src + ip, lit);
    ip += lit; op += lit;
    if (ip == sn) break;                       /* the last sequence has literals only */
    if (sn - ip < 2) return -1;
    off = (size_t)src[ip] | (size_t)src[ip + 1] << 8;
    ip += 2;
    if (off == 0 || off > op) return -1;
    mlen = (token & 15) + 4;
    if ((token & 15) == 15) {
      unsigned b;
      do { if (ip >= sn) return -1; b = src[ip++]; mlen += b; } while (b == 255);
    }
    if (mlen > dn - op) return -1;
    for (size_t k = 0; k < mlen; k++, op++) dst[op] = dst[op - off];
  }
  return (long)op;
}

/* One compressed blob into a new buffer of exactly raw bytes, then scanned. method: 0 stored, 1 LZMA, 2/3 LZ4, 4 zlib,
 * -1 LZ4 then zlib. Returns 1 when it opened. */
static int ssx_open_blob(const uint8_t *src, size_t sn, size_t raw, int method, struct ssx_sink *s) {
  uint8_t *out;
  long got = -1;
  if (raw == 0 || raw > SSX_MAX_BLOB) { s->skipped++; return 0; }
  if (method == 0) {
    if (sn < raw) { s->skipped++; return 0; }
    ssx_scan_dxbc(src, raw, raw, s);
    return 1;
  }
  if (!(out = (uint8_t *)malloc(raw))) { s->skipped++; return 0; }
  if (method == 2 || method == 3 || method == -1) got = ssx_lz4_block(src, sn, out, raw);
  if ((method == 4 || (method == -1 && got != (long)raw)) && s->codecs && s->codecs->zlib) got = s->codecs->zlib(src, sn, out, raw);
  if (method == 1 && s->codecs && s->codecs->lzma) got = s->codecs->lzma(src, sn, out, raw);
  if (got == (long)raw) {
    s->blobs++;
    ssx_scan_dxbc(out, raw, raw, s);
  } else {
    s->skipped++;
  }
  free(out);
  return got == (long)raw;
}

/* ------------------------------------------------------------------ Unity */

/* A list of uint32 at p: flat (count, values) or nested (count, then for each: count, values), flattened into vals.
 * Returns the bytes it takes, or 0 when it is not one (or holds more than SSX_MAX_LIST values). */
static size_t ssx_u32_list(const uint8_t *p, size_t avail, int nested, uint32_t *vals, uint32_t *nvals) {
  size_t at = 4;
  uint32_t outer;
  *nvals = 0;
  if (avail < 4) return 0;
  outer = ssx_rd32(p);
  if (outer == 0 || outer > SSX_MAX_LIST) return 0;
  if (!nested) {
    if ((uint64_t)outer * 4 > avail - 4) return 0;
    for (uint32_t i = 0; i < outer; i++) vals[i] = ssx_rd32(p + 4 + 4 * i);
    *nvals = outer;
    return 4 + (size_t)outer * 4;
  }
  for (uint32_t i = 0; i < outer; i++) {
    uint32_t inner;
    if (avail - at < 4) return 0;
    inner = ssx_rd32(p + at);
    at += 4;
    if (inner > SSX_MAX_LIST - *nvals || (uint64_t)inner * 4 > avail - at) return 0;
    for (uint32_t k = 0; k < inner; k++) vals[(*nvals)++] = ssx_rd32(p + at + 4 * k);
    at += (size_t)inner * 4;
  }
  return *nvals ? at : 0;
}

/* Unity's Shader object (5.5 and later) keeps its programs as LZ4 chunks in one byte array: offsets, compressedLengths and
 * decompressedLengths (flat lists, or per platform from 2019.3), then compressedBlob. At p: those three lists, the same number
 * of entries, then the blob, every chunk inside it and the last one ending where it ends. Opens each chunk and returns the
 * bytes the pattern takes, or 0 when p does not start one. */
static size_t ssx_unity_shader_at(const uint8_t *p, size_t avail, struct ssx_sink *s) {
  for (int f = 0; f < 2; f++) {
    uint32_t o[SSX_MAX_LIST], c[SSX_MAX_LIST], d[SSX_MAX_LIST], no, nc, nd, blob;
    size_t at = 0, used, end = 0;
    int ok = 1;
    if (!(used = ssx_u32_list(p, avail, f, o, &no))) continue;
    at += used;
    if (!(used = ssx_u32_list(p + at, avail - at, f, c, &nc)) || nc != no) continue;
    at += used;
    if (!(used = ssx_u32_list(p + at, avail - at, f, d, &nd)) || nd != no) continue;
    at += used;
    if (avail - at < 4) continue;
    blob = ssx_rd32(p + at);
    at += 4;
    if (blob == 0 || blob > avail - at) continue;
    for (uint32_t i = 0; i < no && ok; i++) {
      ok = c[i] > 0 && d[i] >= 16 && d[i] <= SSX_MAX_BLOB && o[i] <= blob && c[i] <= blob - o[i];
      if (ok && o[i] + c[i] > end) end = o[i] + c[i];
    }
    if (!ok || end != blob) continue;
    for (uint32_t i = 0; i < no && !ssx_cancelled(s); i++) ssx_open_blob(p + at + o[i], c[i], d[i], 2, s);
    return at + blob;
  }
  return 0;
}

/* Unity shader blobs that start in buf[0, limit), at every 4th byte from align. */
static void ssx_scan_unity(const uint8_t *buf, size_t n, size_t limit, size_t align, struct ssx_sink *s) {
  if (limit > n) limit = n;
  for (size_t i = align % 4; i + 16 <= n && i < limit;) {
    size_t used;
    uint32_t first = ssx_rd32(buf + i);
    if (first == 0 || first > SSX_MAX_LIST || !(used = ssx_unity_shader_at(buf + i, n - i, s))) { i += 4; continue; }
    i += (used + 3) & ~(size_t)3;
    if (ssx_cancelled(s)) return;
  }
}

/* A growing window over a file or decompressed stream: containers and Unity blobs are looked for in what came in, and the
 * last SSX_OVERLAP bytes are looked at again with what comes next, so a container cut by the window's end is found then. */
struct ssx_stream {
  uint8_t *buf;
  size_t n, cap;
  int unity;               /* look for Unity shader blobs too */
  struct ssx_sink *sink;
};

static int ssx_stream_init(struct ssx_stream *w, int unity, struct ssx_sink *s) {
  w->cap = SSX_WINDOW;
  w->n = 0;
  w->unity = unity;
  w->sink = s;
  w->buf = (uint8_t *)malloc(w->cap);
  return w->buf != NULL;
}

static void ssx_stream_scan(struct ssx_stream *w, size_t limit) {
  ssx_scan_dxbc(w->buf, w->n, limit, w->sink);
  if (w->unity) {
    for (size_t a = 0; a < 4; a++) ssx_scan_unity(w->buf, w->n, limit, a, w->sink);
  }
}

static void ssx_stream_put(struct ssx_stream *w, const uint8_t *p, size_t n) {
  while (n) {
    size_t take = w->cap - w->n < n ? w->cap - w->n : n;
    memcpy(w->buf + w->n, p, take);
    w->n += take; p += take; n -= take;
    if (w->n == w->cap) {
      ssx_stream_scan(w, w->n - SSX_OVERLAP);
      memmove(w->buf, w->buf + w->n - SSX_OVERLAP, SSX_OVERLAP);
      w->n = SSX_OVERLAP;
    }
  }
}

static void ssx_stream_end(struct ssx_stream *w) {
  ssx_stream_scan(w, w->n);
  free(w->buf);
  w->buf = NULL;
}

/* A UnityFS bundle in memory (version 6 to 8): every data block decompressed in order into a stream that is scanned for
 * containers and Unity shader blobs. Returns 1 when it was a bundle whose blocks opened, 0 otherwise. */
static int ssx_unityfs(const uint8_t *f, size_t n, struct ssx_sink *s) {
  size_t at = 8, info_at, data_at, csize, usize;
  uint32_t version, flags, blocks;
  uint8_t *info = NULL;
  int ok = 0;
  if (n < 64 || memcmp(f, "UnityFS\0", 8)) return 0;
  version = ssx_be32(f + at);
  at += 4;
  if (version < 6 || version > 8) return 0;
  for (int str = 0; str < 2; str++) {
    const uint8_t *z = (const uint8_t *)memchr(f + at, 0, n - at < 64 ? n - at : 64);
    if (!z) return 0;
    at = (size_t)(z - f) + 1;
  }
  if (n - at < 20) return 0;
  csize = ssx_be32(f + at + 8);
  usize = ssx_be32(f + at + 12);
  flags = ssx_be32(f + at + 16);
  at += 20;
  if (version >= 7) at = (at + 15) & ~(size_t)15;
  if (csize > n || usize > (64u << 20) || usize < 20) return 0;
  info_at = (flags & 0x80) ? n - csize : at;
  if (info_at > n || csize > n - info_at) return 0;
  data_at = (flags & 0x80) ? at : at + csize;
  if (!(info = (uint8_t *)malloc(usize))) return 0;
  switch (flags & 0x3f) {
  case 0: ok = csize == usize && (memcpy(info, f + info_at, usize), 1); break;
  case 1: ok = s->codecs && s->codecs->lzma && s->codecs->lzma(f + info_at, csize, info, usize) == (long)usize; break;
  case 2: case 3: ok = ssx_lz4_block(f + info_at, csize, info, usize) == (long)usize; break;
  default: ok = 0;
  }
  if (!ok || (blocks = ssx_be32(info + 16)) == 0 || (uint64_t)blocks * 10 > usize - 20) { free(info); s->skipped += !ok; return 0; }
  /* Unity 2019.4.? and later can pad the data to 16 bytes (flag 0x200; some builds set it without saying so): the first block
   * that opens says which. */
  for (int pad = 0; pad < 2 && ok; pad++) {
    size_t pos = pad ? (data_at + 15) & ~(size_t)15 : data_at;
    struct ssx_stream w;
    int first = 1, opened = 0;
    if (pad && pos == data_at) break;
    if (!ssx_stream_init(&w, 1, s)) { free(info); return 0; }
    for (uint32_t b = 0; b < blocks && !ssx_cancelled(s); b++) {
      const uint8_t *e = info + 20 + 10 * b;
      uint32_t ub = ssx_be32(e), cb = ssx_be32(e + 4), m = (uint32_t)(e[8] << 8 | e[9]) & 0x3f;
      uint8_t *out;
      long got = -1;
      if (cb > n - pos || pos > n || ub > SSX_MAX_BLOB) break;
      if (m == 0) {
        got = cb == ub ? (long)ub : -1;
        if (got >= 0) ssx_stream_put(&w, f + pos, ub);
      } else if ((out = (uint8_t *)malloc(ub ? ub : 1))) {
        if (m == 2 || m == 3) got = ssx_lz4_block(f + pos, cb, out, ub);
        else if (m == 1 && s->codecs && s->codecs->lzma) got = s->codecs->lzma(f + pos, cb, out, ub);
        if (got == (long)ub) ssx_stream_put(&w, out, ub);
        free(out);
      }
      if (got != (long)ub) {
        if (first) break;      /* try the padded start */
        s->skipped++;
      } else {
        s->blobs++;
        opened = 1;
      }
      first = 0;
      pos += cb;
    }
    ssx_stream_end(&w);
    if (opened) { free(info); return 1; }
  }
  free(info);
  s->skipped++;
  return 0;
}

/* ------------------------------------------------------------------ Unreal */

/* Reads n bytes at off of the file being looked at; returns 0 when all were read. */
typedef int (*ssx_read_fn)(void *ctx, uint64_t off, void *dst, size_t n);

/* An Unreal ShaderArchive (.ushaderbytecode, FSerializedShaderArchive with GShaderCodeArchiveVersion 2, Unreal 4.25 to 5):
 * version, the shader-map and shader hashes, the shader-map entries, the shader code entries (offset u64, size u32,
 * uncompressed size u32, frequency u8), the preload entries, the shader indices, then the code. head is the file's first
 * head_n bytes (at least as many as the header takes), size the file's. Each program is read on its own and opened (stored,
 * LZ4, or zlib; Oodle is skipped). Returns the number of programs, or -1 when it is not such an archive. */
static long ssx_ue_archive(const uint8_t *head, size_t head_n, uint64_t size, ssx_read_fn rd, void *rctx, struct ssx_sink *s) {
  size_t at = 4, entries_at;
  uint32_t maps, shaders, n;
  uint64_t code_at;
  long programs = 0;
  if (head_n < 8 || ssx_rd32(head) != 2) return -1;
#define SSX_ARRAY(count, stride)                                                     \
  do {                                                                               \
    if (head_n - at < 4) return -1;                                                  \
    count = ssx_rd32(head + at);                                                     \
    at += 4;                                                                         \
    if (count > (1u << 24) || (uint64_t)count * (stride) > head_n - at) return -1;   \
    at += (size_t)count * (stride);                                                  \
  } while (0)
  SSX_ARRAY(maps, 20);
  SSX_ARRAY(shaders, 20);
  SSX_ARRAY(n, 16);
  if (n != maps) return -1;
  entries_at = at + 4;
  SSX_ARRAY(n, 17);
  if (n != shaders || shaders == 0) return -1;
  SSX_ARRAY(n, 16);
  SSX_ARRAY(n, 4);
#undef SSX_ARRAY
  code_at = at;
  if (code_at > size) return -1;
  for (uint32_t i = 0; i < shaders; i++) {
    const uint8_t *e = head + entries_at + 17 * (size_t)i;
    uint64_t off = ssx_rd64(e);
    uint32_t sz = ssx_rd32(e + 8);
    if (sz == 0 || off > size - code_at || sz > size - code_at - off) return programs ? programs : -1;
  }
  for (uint32_t i = 0; i < shaders && !ssx_cancelled(s); i++) {
    const uint8_t *e = head + entries_at + 17 * (size_t)i;
    uint64_t off = ssx_rd64(e);
    uint32_t sz = ssx_rd32(e + 8), raw = ssx_rd32(e + 12);
    uint8_t *code;
    if (sz > SSX_MAX_BLOB || raw > SSX_MAX_BLOB) { s->skipped++; continue; }
    if (!(code = (uint8_t *)malloc(sz))) { s->skipped++; continue; }
    if (rd(rctx, code_at + off, code, sz) == 0) {
      ssx_open_blob(code, sz, raw, sz == raw ? 0 : -1, s);
      programs++;
    } else {
      s->skipped++;
    }
    free(code);
  }
  return programs;
}

/* The bytes an Unreal ShaderArchive's header takes, from its first head_n bytes, or -1 when it is not one. A result larger
 * than head_n means: read at least that much and ask again. */
static long ssx_ue_header_size(const uint8_t *head, size_t head_n) {
  static const uint32_t stride[6] = {20, 20, 16, 17, 16, 4};
  size_t at = 4;
  if (head_n < 4) return 8;
  if (ssx_rd32(head) != 2) return -1;
  for (int k = 0; k < 6; k++) {
    uint32_t count;
    if (head_n < at + 4) return (long)(at + 4);
    count = ssx_rd32(head + at);
    if (count > (1u << 24)) return -1;
    at += 4 + (size_t)count * stride[k];
  }
  return (long)at;
}

/* ------------------------------------------------------------------ a set of 64-bit hashes */

struct ssx_set { uint64_t *v; size_t cap, n; };

/* 1 added, 0 there already, -1 out of memory. 0 is kept as 1. */
static int ssx_set_add(struct ssx_set *s, uint64_t h) {
  if (!h) h = 1;
  if ((s->n + 1) * 4 > s->cap * 3) {
    size_t cap = s->cap ? s->cap * 2 : 1024;
    uint64_t *v = (uint64_t *)calloc(cap, sizeof *v);
    if (!v) return -1;
    for (size_t i = 0; i < s->cap; i++)
      if (s->v[i]) {
        size_t j = (size_t)(s->v[i] * 0x9e3779b97f4a7c15ull >> 17) & (cap - 1);
        while (v[j]) j = (j + 1) & (cap - 1);
        v[j] = s->v[i];
      }
    free(s->v);
    s->v = v;
    s->cap = cap;
  }
  {
    size_t j = (size_t)(h * 0x9e3779b97f4a7c15ull >> 17) & (s->cap - 1);
    while (s->v[j]) {
      if (s->v[j] == h) return 0;
      j = (j + 1) & (s->cap - 1);
    }
    s->v[j] = h;
    s->n++;
  }
  return 1;
}

static void ssx_set_free(struct ssx_set *s) { free(s->v); s->v = NULL; s->cap = s->n = 0; }

/* ------------------------------------------------------------------ which files */

/* What a file is by its name: 0 skip (media and executables), 1 plain scan, 2 Unity serialized or bundle (scan for Unity
 * shader blobs too, open UnityFS), 3 Unreal ShaderArchive. name is the file's name, lower case. */
static int ssx_file_kind(const char *name) {
  static const char *const skip[] = {".bik", ".bk2", ".mp4", ".webm", ".wmv", ".avi", ".usm", ".ogv", ".wem", ".bnk", ".ogg",
                                     ".wav", ".mp3", ".flac", ".fsb", ".xwb", ".xsb", ".png", ".jpg", ".jpeg", ".tga",
                                     ".bmp", ".ttf", ".otf", ".exe", ".dll", ".pdb", ".log", ".txt", ".ini", ".json",
                                     ".xml", ".cfg", ".lua", ".py", ".sig", ".utoc", NULL};
  size_t n = strlen(name);
  const char *dot = strrchr(name, '.');
  if (dot && !strcmp(dot, ".ushaderbytecode")) return 3;
  if (dot) {
    for (int i = 0; skip[i]; i++)
      if (!strcmp(dot, skip[i])) return 0;
    if (!strcmp(dot, ".ress") || !strcmp(dot, ".resource")) return 0;   /* Unity's streamed textures and audio */
    if (!strcmp(dot, ".assets") || !strcmp(dot, ".unity3d") || !strcmp(dot, ".bundle")) return 2;
  }
  if (!strncmp(name, "level", 5) || !strncmp(name, "globalgamemanagers", 18) || !strncmp(name, "sharedassets", 12) ||
      !strncmp(name, "resources.assets", 16) || (n >= 6 && !strncmp(name, "unity_", 6)))
    return 2;
  return 1;
}

#endif /* SILVERSPOT_SHADER_SCAN_H */
