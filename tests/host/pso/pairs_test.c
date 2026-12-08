// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-08): roadmap S4's shader-pair count (ssm_pairs_count in build/silverspot-pso/SilverspotPsoManifest.h) under
// the sanitizers (tests/host/check-silverspot-pso-pairs.py).
#include "../../../build/silverspot-pso/SilverspotPsoManifest.h"

#include <stdio.h>

static int failed;
#define CHECK(what, cond)                                    \
  do {                                                       \
    if (cond) printf("ok   %s\n", what);                     \
    else { printf("FAIL %s\n", what); failed = 1; }          \
  } while (0)

/* A stand-in render info of 64 bytes: bytes 0-31 are output state (colours), 32-47 stay (sample count, topology), 48-63 are
 * handles and padding. */
#define INFO 64u
static uint8_t keep[INFO];

static size_t func(uint8_t *out, size_t cap, const char *name, int with_const, uint8_t value) {
  struct ssm_buf b = {out, 0, cap, 0};
  ssm_func_begin(&b, ssm_library_id("metallib", 8), name, (uint16_t)(with_const ? 1 : 0));
  if (with_const) ssm_func_const(&b, 53, 0, &value, 1);
  return b.bad ? 0 : b.n;
}

/* Appends one render record: vertex and fragment function names, colour byte, kept byte, handle byte, vertex descriptor byte
 * (0: none). */
static size_t add(uint8_t *file, size_t n, size_t cap, const char *vs, const char *fs, uint8_t colour, uint8_t kept,
                  uint8_t handle, uint8_t vdbyte) {
  uint8_t f0[256], f1[256], info[INFO], vd[16], pay[1024];
  const uint8_t *fb[3] = {f0, f1, NULL};
  uint32_t fl[3];
  struct ssm_buf b = {pay, 0, sizeof pay, 0};
  fl[0] = (uint32_t)func(f0, sizeof f0, vs, 0, 0);
  fl[1] = fs ? (uint32_t)func(f1, sizeof f1, fs, 0, 0) : 0;
  fl[2] = 0;
  memset(info, 0, sizeof info);
  memset(info, colour, 32);
  memset(info + 32, kept, 16);
  memset(info + 48, handle, 16);
  memset(vd, vdbyte, sizeof vd);
  ssm_payload(&b, vdbyte ? SSM_RENDER_VD : SSM_RENDER, info, INFO, vd, vdbyte ? sizeof vd : 0, fb, fl);
  if (b.bad || n + SSM_RECORD_HEAD + b.n > cap) return 0;
  return n + ssm_record(file + n, pay, (uint32_t)b.n, NULL);
}

int main(void) {
  static uint8_t file[1 << 20];
  struct ssm_pairs s;
  size_t n;
  memset(keep + 32, 0xff, 16);

  ssm_header(file, 7);
  n = SSM_HEADER_BYTES;
  CHECK("an empty manifest counts nothing", ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == 0 && s.pairs == 0 &&
                                                s.compiles == 0 && ssm_pairs_permille(&s) == 0);

  /* one shader pair drawn into four different targets: one compile, three specializations */
  n = add(file, n, sizeof file, "vs", "ps", 1, 4, 0, 0);
  n = add(file, n, sizeof file, "vs", "ps", 2, 4, 0, 0);
  n = add(file, n, sizeof file, "vs", "ps", 3, 4, 9, 0);   /* a different handle byte: zeroed by keep, still the same */
  n = add(file, n, sizeof file, "vs", "ps", 4, 4, 0, 0);
  CHECK("one pair in four output states: 4 pipelines, 1 pair, 1 to compile, 75 %",
        n && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == 4 && s.pairs == 1 && s.compiles == 1 &&
        ssm_pairs_permille(&s) == 750);

  /* the same pair with another sample count (kept state): a second full compile */
  n = add(file, n, sizeof file, "vs", "ps", 1, 5, 0, 0);
  CHECK("state that stays part of the pipeline makes a second compile of the same pair",
        n && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == 5 && s.pairs == 1 && s.compiles == 2 &&
        ssm_pairs_permille(&s) == 600);

  /* the same pair with a vertex descriptor: fetch code differs */
  n = add(file, n, sizeof file, "vs", "ps", 1, 4, 0, 7);
  n = add(file, n, sizeof file, "vs", "ps", 2, 4, 0, 7);
  n = add(file, n, sizeof file, "vs", "ps", 3, 4, 0, 8);
  CHECK("a vertex descriptor is never left open (two descriptors: two more compiles)",
        n && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == 8 && s.pairs == 1 && s.compiles == 4);

  /* other pairs: a vertex-only pipeline (no fragment), another fragment, a swapped pair */
  n = add(file, n, sizeof file, "vs", NULL, 1, 4, 0, 0);
  n = add(file, n, sizeof file, "vs", "ps2", 1, 4, 0, 0);
  n = add(file, n, sizeof file, "ps", "vs", 1, 4, 0, 0);
  CHECK("a missing fragment, another fragment and a swapped pair are three more pairs",
        n && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == 11 && s.pairs == 4 && s.compiles == 7 &&
        ssm_pairs_permille(&s) == 363);

  /* function constants are part of the function */
  {
    uint8_t f0[256], f1[256], info[INFO], pay[1024];
    const uint8_t *fb[3] = {f0, f1, NULL};
    uint32_t fl[3] = {0, 0, 0};
    long before;
    struct ssm_buf b = {pay, 0, sizeof pay, 0};
    ssm_pairs_count(file, n, keep, INFO, &s);
    before = s.pairs;
    fl[0] = (uint32_t)func(f0, sizeof f0, "vs", 1, 1);
    fl[1] = (uint32_t)func(f1, sizeof f1, "ps", 0, 0);
    memset(info, 0, sizeof info);
    memset(info + 32, 4, 16);
    ssm_payload(&b, SSM_RENDER, info, INFO, NULL, 0, fb, fl);
    n += ssm_record(file + n, pay, (uint32_t)b.n, NULL);
    CHECK("a function with other constants makes another pair",
          !b.bad && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.pairs == before + 1);

    /* compute records are not counted */
    b.n = 0;
    ssm_payload(&b, SSM_COMPUTE, info, 40, NULL, 0, fb, fl);
    n += ssm_record(file + n, pay, (uint32_t)b.n, NULL);
    CHECK("a compute record is counted apart", !b.bad && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.other == 1 &&
                                                 s.render == 12);

    /* render info of another size (another winemetal) is not compared */
    b.n = 0;
    ssm_payload(&b, SSM_RENDER, info, INFO - 8, NULL, 0, fb, fl);
    n += ssm_record(file + n, pay, (uint32_t)b.n, NULL);
    CHECK("render info of another size is counted as bad, not compared",
          !b.bad && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.bad == 1 && s.render == 12);
  }

  /* a damaged record ends the count there, as every reader stops */
  {
    size_t good = n;
    long render;
    ssm_pairs_count(file, n, keep, INFO, &s);
    render = s.render;
    n = add(file, n, sizeof file, "vx", "px", 1, 4, 0, 0);
    file[good + SSM_RECORD_HEAD + 3] ^= 1;
    n = add(file, n, sizeof file, "vy", "py", 1, 4, 0, 0);
    CHECK("records after a damaged one are not read", ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == render);
    file[good + SSM_RECORD_HEAD + 3] ^= 1;
    CHECK("put back, both are read", ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == render + 2);
  }

  /* many pipelines: the sets grow; 3000 pipelines over 300 pairs in 10 output states each */
  {
    char vs[16], ps[16];
    ssm_header(file, 7);
    n = SSM_HEADER_BYTES;
    for (int i = 0; i < 3000 && n; i++) {
      snprintf(vs, sizeof vs, "v%d", i / 10);
      snprintf(ps, sizeof ps, "p%d", i / 10);
      n = add(file, n, sizeof file, vs, ps, (uint8_t)(i % 10), 4, (uint8_t)i, 0);
    }
    CHECK("3000 pipelines, 300 pairs in 10 output states: 300 compiles, 90 %",
          n && ssm_pairs_count(file, n, keep, INFO, &s) == 0 && s.render == 3000 && s.pairs == 300 && s.compiles == 300 &&
          ssm_pairs_permille(&s) == 900);
  }

  /* any bytes after the header: the count stays inside them (the sanitizers watch) */
  {
    uint64_t x = 0x9e3779b97f4a7c15ull;
    size_t len = 8192;
    for (int round = 0; round < 20000; round++) {
      x ^= x << 13; x ^= x >> 7; x ^= x << 17;
      file[SSM_HEADER_BYTES + (x % (len - SSM_HEADER_BYTES))] ^= (uint8_t)(x >> 32);
      ssm_pairs_count(file, len, keep, INFO, &s);
    }
    CHECK("20000 changed files are counted within their bytes", 1);
  }

  printf(failed ? "FAILED\n" : "PASSED\n");
  return failed;
}
