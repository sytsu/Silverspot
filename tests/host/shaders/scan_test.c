// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-07): the shader scavenger's scan core under the sanitizers (tests/host/check-silverspot-shader-scavenge.py).
//   scan_test <vs.dxbc> <ps.dxbc>          the checks below
//   scan_test --checksum <file>            the DXBC checksum of a whole file, in hex
// A 1 MB window with 256 KB overlap, so the fixtures cross window ends.
#define SSX_WINDOW (1u << 20)
#define SSX_OVERLAP (256u << 10)
#include "../../../build/silverspot-shaders/SilverspotShaderScan.h"

#ifndef SSX_TEST_NO_LZMA
#include <lzma.h>
#endif
#include <stdio.h>
#include <zlib.h>

static int failed;
#define CHECK(what, cond)                                    \
  do {                                                       \
    if (cond) printf("ok   %s\n", what);                     \
    else { printf("FAIL %s\n", what); failed = 1; }          \
  } while (0)

static long zlib_codec(const uint8_t *src, size_t sn, uint8_t *dst, size_t dn) {
  uLongf out = dn;
  return uncompress(dst, &out, src, sn) == Z_OK ? (long)out : -1;
}

static long lzma_codec(const uint8_t *src, size_t sn, uint8_t *dst, size_t dn) {
#ifdef SSX_TEST_NO_LZMA
  (void)src; (void)sn; (void)dst; (void)dn;
  return -1;
#else
  lzma_filter filters[2] = {{LZMA_FILTER_LZMA1, NULL}, {LZMA_VLI_UNKNOWN, NULL}};
  lzma_stream s = LZMA_STREAM_INIT;
  long got = -1;
  if (sn < 5 || lzma_properties_decode(&filters[0], NULL, src, 5) != LZMA_OK) return -1;
  if (lzma_raw_decoder(&s, filters) == LZMA_OK) {
    lzma_ret r;
    s.next_in = src + 5; s.avail_in = sn - 5; s.next_out = dst; s.avail_out = dn;
    r = lzma_code(&s, LZMA_FINISH);
    if (r == LZMA_OK || r == LZMA_STREAM_END || r == LZMA_BUF_ERROR) got = (long)(dn - s.avail_out);
    lzma_end(&s);
  }
  free(filters[0].options);
  return got;
#endif
}

static const struct ssx_codecs codecs = {zlib_codec, lzma_codec};

static uint8_t *load(const char *path, size_t *n) {
  FILE *f = fopen(path, "rb");
  uint8_t *p;
  long len;
  if (!f) return NULL;
  fseek(f, 0, SEEK_END);
  len = ftell(f);
  fseek(f, 0, SEEK_SET);
  p = (uint8_t *)malloc(len ? (size_t)len : 1);
  if (p && fread(p, 1, (size_t)len, f) != (size_t)len) { free(p); p = NULL; }
  fclose(f);
  *n = (size_t)len;
  return p;
}

/* What was found: the SHA-1 of each container, in order. */
struct found { uint8_t sha[256][20]; int n; };
static void on_dxbc(void *ctx, const uint8_t *p, uint32_t n) {
  struct found *f = (struct found *)ctx;
  if (f->n < 256) ssx_sha1_of(p, n, f->sha[f->n++]);
}

/* --checksum <file>: the DXBC checksum of the whole file, in hex (the check compares it with check-dx-tests.py's). */
static int checksum_file(const char *path) {
  size_t n;
  uint8_t *p = load(path, &n), sum[16];
  char hex[33];
  if (!p) return 2;
  ssx_dxbc_checksum(p, n, sum);
  ssx_hex(sum, 16, hex);
  printf("%s\n", hex);
  free(p);
  return 0;
}

int main(int argc, char **argv) {
  size_t vn, pn;
  uint8_t *vs, *ps;
  struct ssx_info vi, pi;
  if (argc == 3 && !strcmp(argv[1], "--checksum")) return checksum_file(argv[2]);
  if (argc != 3 || !(vs = load(argv[1], &vn)) || !(ps = load(argv[2], &pn))) {
    fprintf(stderr, "usage: scan_test vs.dxbc ps.dxbc | --checksum file\n");
    return 2;
  }

  /* containers */
  CHECK("the vertex shader is a container of its own size, checksum and all", ssx_dxbc_at(vs, vn) == vn);
  CHECK("the pixel shader too", ssx_dxbc_at(ps, pn) == pn);
  CHECK("a container cut short is refused", ssx_dxbc_at(vs, vn - 1) == 0);
  vs[vn / 2] ^= 0x10;
  CHECK("a changed byte fails the checksum", ssx_dxbc_at(vs, vn) == 0);
  vs[vn / 2] ^= 0x10;
  {
    uint8_t save = vs[28];
    vs[28] = 200;
    CHECK("an impossible chunk count is refused", ssx_dxbc_at(vs, vn) == 0);
    vs[28] = save;
  }
  CHECK("the vertex shader: vs_5_0 with inputs from the input layout",
        ssx_dxbc_info(vs, &vi) && vi.kind == SSX_VS && vi.major == 5 && vi.vs_inputs == 1);
  CHECK("the pixel shader: ps_5_0 writing SV_Target0", ssx_dxbc_info(ps, &pi) && pi.kind == SSX_PS && pi.major == 5 && pi.ps_targets == 1);

  /* SHA-1 against known answers */
  {
    uint8_t d[20];
    char hex[41];
    struct ssx_sha1 s;
    ssx_sha1_of("abc", 3, d);
    ssx_hex(d, 20, hex);
    CHECK("SHA-1 of abc", !strcmp(hex, "a9993e364706816aba3e25717850c26c9cd0d89d"));
    ssx_sha1_of("", 0, d);
    ssx_hex(d, 20, hex);
    CHECK("SHA-1 of nothing", !strcmp(hex, "da39a3ee5e6b4b0d3255bfef95601890afd80709"));
    ssx_sha1_init(&s);
    uint8_t a1000[1000];
    memset(a1000, 'a', sizeof a1000);
    for (int i = 0; i < 1000; i++) ssx_sha1_update(&s, a1000, (size_t)(i % 7 == 3 ? 999 : 1000)), (void)(i % 7 == 3 && (ssx_sha1_update(&s, a1000, 1), 0));
    ssx_sha1_final(&s, d);
    ssx_hex(d, 20, hex);
    CHECK("SHA-1 of a million a, a thousand at a time", !strcmp(hex, "34aa973cd4c4daa4f61eeb2bdbad27316534016f"));
  }

  /* variants */
  {
    struct ssx_variant v[4];
    struct ssx_info cs = {SSX_CS, 5, 0, 0, 0}, vs0 = {SSX_VS, 5, 0, 0, 0}, gs = {SSX_GS, 5, 0, 0, 0}, ps3 = {SSX_PS, 5, 0, 0, 5};
    uint8_t sha[20];
    char hex[41];
    ssx_sha1_of(ps, pn, sha);
    ssx_hex(sha, 20, hex);
    CHECK("a compute program: one variant keyed by its own hash twice, named shader_<8 hex>",
          ssx_variants(sha, &cs, SSX_PS_DEFAULT, v) == 1 && !memcmp(v[0].key, sha, 20) && !memcmp(v[0].key + 20, sha, 20) &&
              !strncmp(v[0].name, "shader_", 7) && !strncmp(v[0].name + 7, hex, 8) && strlen(v[0].name) == 15);
    CHECK("a vertex program with inputs: none", ssx_variants(sha, &vi, SSX_PS_DEFAULT, v) == 0);
    CHECK("a vertex program without inputs: one, vs_<8 hex>_<40 hex>",
          ssx_variants(sha, &vs0, SSX_PS_DEFAULT, v) == 1 && strlen(v[0].name) == 52 && !strncmp(v[0].name, "vs_", 3));
    CHECK("a geometry program: none", ssx_variants(sha, &gs, SSX_PS_DEFAULT, v) == 0);
    CHECK("a pixel program writing SV_Target0: four (depth or not, float or UNORM)",
          ssx_variants(sha, &pi, SSX_PS_DEFAULT, v) == 4 && v[0].unorm_mask == 0 && v[1].unorm_mask == 1 && v[2].no_depth &&
              strlen(v[3].name) == 52);
    CHECK("targets 0 and 2: the UNORM mask covers 0 to 2", ssx_variants(sha, &ps3, SSX_PS_DEPTH | SSX_PS_UNORM, v) == 1 && v[0].unorm_mask == 7);
    {
      int distinct = 1;
      ssx_variants(sha, &pi, SSX_PS_DEFAULT, v);
      for (int a = 0; a < 4; a++)
        for (int b = a + 1; b < 4; b++) distinct = distinct && memcmp(v[a].key + 20, v[b].key + 20, 20);
      CHECK("the four pixel digests differ", distinct);
    }
    for (int k = 0; k < 4; k++) {
      char dig[41];
      ssx_hex(v[k].key + 20, 20, dig);
      printf("     ps digest %d %s\n", k, dig);
    }
  }

  /* LZ4 */
  {
    /* "abcabcabcabcabcabc!" : 3 literals, a match of 15 at offset 3, then one literal. */
    static const uint8_t blk[] = {0x3b, 'a', 'b', 'c', 3, 0, 0x10, '!'};
    uint8_t out[32];
    CHECK("an LZ4 block with an overlapping match", ssx_lz4_block(blk, sizeof blk, out, 19) == 19 && !memcmp(out, "abcabcabcabcabcabc!", 19));
    CHECK("an LZ4 match before the start is refused", ssx_lz4_block((const uint8_t[]){0x10, 'a', 9, 0, 0x10, 'b'}, 6, out, 32) == -1);
    CHECK("an LZ4 block larger than its output is refused", ssx_lz4_block(blk, sizeof blk, out, 18) == -1);
    {
      int bad = 0;
      uint64_t r = 99;
      for (int i = 0; i < 100000; i++) {
        uint8_t m[64];
        size_t len = 1 + (size_t)(r % 63);
        for (size_t k = 0; k < len; k++) { r ^= r << 13; r ^= r >> 7; r ^= r << 17; m[k] = (uint8_t)r; }
        if (ssx_lz4_block(m, len, out, sizeof out) > (long)sizeof out) bad = 1;
      }
      CHECK("100000 random LZ4 blocks stay inside their buffers", !bad);
    }
  }

  /* containers in a stream: embedded at window ends, a broken copy left out */
  {
    size_t n = 3u << 20;
    uint8_t *buf = (uint8_t *)malloc(n);
    struct found f = {0};
    struct ssx_sink s = {on_dxbc, &f, &codecs, NULL, 0, 0, 0};
    struct ssx_stream w;
    size_t at[5] = {100, (1u << 20) - 50, (1u << 20) + (768u << 10) - 10, (2u << 20) + 77, n - pn};
    uint64_t r = 7;
    for (size_t i = 0; i < n; i++) { r ^= r << 13; r ^= r >> 7; r ^= r << 17; buf[i] = (uint8_t)r; }
    memcpy(buf + at[0], vs, vn);
    memcpy(buf + at[1], ps, pn);
    memcpy(buf + at[2], vs, vn);
    memcpy(buf + at[3], ps, pn);
    buf[at[3] + 40] ^= 1;
    memcpy(buf + at[4], ps, pn);
    ssx_stream_init(&w, 1, &s);
    for (size_t i = 0; i < n; i += 4096) ssx_stream_put(&w, buf + i, n - i < 4096 ? n - i : 4096);
    ssx_stream_end(&w);
    CHECK("four whole containers found once each across three window ends, the broken one not", f.n == 4 && s.containers == 4);
    free(buf);
  }

  /* the set */
  {
    struct ssx_set s = {0};
    int ok = 1;
    for (uint64_t i = 0; i < 50000 && ok; i++) ok = ssx_set_add(&s, i * 0x9e3779b97f4a7c15ull) == 1;
    for (uint64_t i = 0; i < 50000 && ok; i++) ok = ssx_set_add(&s, i * 0x9e3779b97f4a7c15ull) == 0;
    CHECK("50000 hashes, each added once", ok && s.n == 50000);
    ssx_set_free(&s);
  }

  /* file kinds */
  CHECK("file kinds by name",
        ssx_file_kind("shaderarchive-global-pcd3d_sm5.ushaderbytecode") == 3 && ssx_file_kind("sharedassets0.assets") == 2 &&
            ssx_file_kind("data.unity3d") == 2 && ssx_file_kind("level12") == 2 && ssx_file_kind("sharedassets0.assets.ress") == 0 &&
            ssx_file_kind("movie.bk2") == 0 && ssx_file_kind("game.exe") == 0 && ssx_file_kind("pakchunk0-windows.pak") == 1 &&
            ssx_file_kind("shaders.cso") == 1);
  free(vs);
  free(ps);
  return failed;
}
