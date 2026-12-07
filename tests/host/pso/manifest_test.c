// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-07): the pipeline manifest's format under the sanitizers (tests/host/check-silverspot-pso-manifest.py).
#include "../../../build/silverspot-pso/SilverspotPsoManifest.h"

#include <stdio.h>

static int failed;
#define CHECK(what, cond)                                    \
  do {                                                       \
    if (cond) printf("ok   %s\n", what);                     \
    else { printf("FAIL %s\n", what); failed = 1; }          \
  } while (0)

static uint64_t rng = 0x9e3779b97f4a7c15ull;
static uint32_t rnd(void) {
  rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17;
  return (uint32_t)rng;
}

/* A function's bytes: library, name, constants (a float and a bool). */
static size_t make_func(uint8_t *out, size_t cap, uint64_t lib, const char *name, int consts) {
  struct ssm_buf b = {out, 0, cap, 0};
  float f = 1.5f;
  uint8_t yes = 1;
  ssm_func_begin(&b, lib, name, (uint16_t)consts);
  if (consts) {
    ssm_func_const(&b, 3, 0, &f, 4);
    ssm_func_const(&b, 53, 7, &yes, 1);
  }
  return b.bad ? 0 : b.n;
}

/* A payload of the kind with stand-in info bytes. */
static size_t make_payload(uint8_t *out, size_t cap, unsigned kind, const uint8_t *f0, uint32_t l0, const uint8_t *f1, uint32_t l1) {
  uint8_t info[200], vd[1000];
  const uint8_t *fb[3] = {f0, f1, NULL};
  uint32_t fl[3] = {l0, l1, 0};
  struct ssm_buf b = {out, 0, cap, 0};
  for (unsigned i = 0; i < sizeof info; i++) info[i] = (uint8_t)(i * 7 + kind);
  for (unsigned i = 0; i < sizeof vd; i++) vd[i] = (uint8_t)(i * 3);
  ssm_payload(&b, kind, info, sizeof info, vd, kind == SSM_RENDER_VD ? sizeof vd : 0, fb, fl);
  return b.bad ? 0 : b.n;
}

int main(void) {
  uint8_t fa[512], fb[512], pay[4096];
  uint8_t file[65536];
  size_t la, lb, lp, n = 0, ends[8];
  uint64_t hashes[8];
  const uint32_t layout = ssm_layout(40, 280, 1000, 290);

  /* header */
  ssm_header(file, layout);
  n = SSM_HEADER_BYTES;
  CHECK("a header of this layout reads back", ssm_header_ok(file, n, layout));
  CHECK("another layout is refused", !ssm_header_ok(file, n, ssm_layout(40, 288, 1000, 290)));
  CHECK("an empty file has no header", !ssm_header_ok(file, 0, layout));

  /* functions */
  la = make_func(fa, sizeof fa, ssm_library_id("vertex-metallib", 15), "vs_main", 2);
  lb = make_func(fb, sizeof fb, ssm_library_id("fragment-metallib", 17), "ps_main", 0);
  CHECK("functions encode", la && lb);
  {
    struct ssm_func f;
    uint16_t type, index;
    const uint8_t *value;
    uint32_t vl;
    float x;
    int ok = ssm_func_parse(fa, (uint32_t)la, &f) && f.nconst == 2 && !strcmp(f.name, "vs_main") &&
             f.library == ssm_library_id("vertex-metallib", 15);
    if (ok) {
      ssm_const_at(&f, 0, &type, &index, &value, &vl);
      memcpy(&x, value, 4);
      ok = type == 3 && index == 0 && vl == 4 && x == 1.5f;
      ssm_const_at(&f, 1, &type, &index, &value, &vl);
      ok = ok && type == 53 && index == 7 && vl == 1 && value[0] == 1;
    }
    CHECK("a function with constants reads back (library, name, each constant)", ok);
    CHECK("a function cut short is refused", !ssm_func_parse(fa, (uint32_t)la - 1, &f));
    CHECK("a function with a byte too many is refused", !ssm_func_parse(fa, (uint32_t)la + 1, &f));
  }
  {
    uint8_t big[600];
    char name[300];
    memset(name, 'n', sizeof name - 1);
    name[sizeof name - 1] = 0;
    CHECK("a name the reader cannot hold is refused on reading", !ssm_func_parse(big, (uint32_t)make_func(big, sizeof big, 9, name, 0), &(struct ssm_func){0}));
    CHECK("library 0 (no library) is refused on writing", make_func(big, sizeof big, 0, "f", 0) == 0);
    {
      struct ssm_buf b = {big, 0, sizeof big, 0};
      uint8_t v[65] = {0};
      ssm_func_begin(&b, 9, "f", 1);
      ssm_func_const(&b, 3, 0, v, 65);
      CHECK("a constant over 64 bytes is refused on writing", b.bad);
    }
    CHECK("ssm_library_id is never 0 and sees the length", ssm_library_id("", 0) && ssm_library_id("a\0", 1) != ssm_library_id("a\0", 2));
  }

  /* payloads of every kind, and records of them */
  {
    struct ssm_pipeline p;
    unsigned kinds[3] = {SSM_COMPUTE, SSM_RENDER, SSM_RENDER_VD};
    int ok = 1;
    for (unsigned k = 0; k < 3; k++) {
      lp = make_payload(pay, sizeof pay, kinds[k], fa, (uint32_t)la, kinds[k] == SSM_COMPUTE ? NULL : fb,
                        kinds[k] == SSM_COMPUTE ? 0 : (uint32_t)lb);
      ok = ok && lp && ssm_payload_parse(pay, (uint32_t)lp, &p) && p.kind == kinds[k] && p.slots == ssm_slots_for(kinds[k]) &&
           p.info_len == 200 && p.info[1] == (uint8_t)(7 + kinds[k]) && p.func_len[0] == la && !memcmp(p.func[0], fa, la) &&
           (kinds[k] == SSM_COMPUTE || (p.func_len[1] == lb && !memcmp(p.func[1], fb, lb))) &&
           (kinds[k] == SSM_RENDER_VD ? p.vd_len == 1000 && p.vd[999] == (uint8_t)(999 * 3) : p.vd == NULL);
      ok = ok && n + SSM_RECORD_HEAD + lp <= sizeof file;
      if (!ok) break;
      n += ssm_record(file + n, pay, (uint32_t)lp, &hashes[k]);
      ends[k] = n;
    }
    CHECK("compute, render and render-with-vertex-descriptor payloads read back field by field", ok);
    lp = make_payload(pay, sizeof pay, SSM_RENDER, fa, (uint32_t)la, NULL, 0);
    CHECK("a render pipeline without a fragment function has an empty slot",
          lp && ssm_payload_parse(pay, (uint32_t)lp, &p) && p.func[1] == NULL && p.func_len[1] == 0);
    {
      struct ssm_buf b = {pay, 0, sizeof pay, 0};
      const uint8_t *f[3] = {0};
      uint32_t l[3] = {0};
      ssm_payload(&b, SSM_RENDER, "x", 1, "v", 1, f, l);
      CHECK("a vertex descriptor on a plain render pipeline is refused on writing", b.bad);
    }
  }
  {
    const uint8_t *pl;
    uint32_t len;
    uint64_t hh;
    size_t off = SSM_HEADER_BYTES, next;
    int count = 0, ok = 1;
    while ((next = ssm_next(file, n, off, &pl, &len, &hh))) {
      ok = ok && hh == hashes[count] && next == ends[count];
      count++;
      off = next;
    }
    CHECK("three records walk back with their hashes", ok && count == 3 && ssm_good_end(file, n) == n);
  }
  {
    size_t cut;
    int ok = 1;
    for (cut = ends[1] + 1; cut < ends[2]; cut++) ok = ok && ssm_good_end(file, cut) == ends[1];
    CHECK("a last record cut anywhere ends the good part before it", ok);
    file[ends[1] + SSM_RECORD_HEAD + 5] ^= 0x40;
    CHECK("a changed byte in a payload ends the good part before it", ssm_good_end(file, n) == ends[1]);
    file[ends[1] + SSM_RECORD_HEAD + 5] ^= 0x40;
    file[ends[0] + 1] ^= 1;
    CHECK("a damaged record magic ends the good part before it", ssm_good_end(file, n) == ends[0]);
    file[ends[0] + 1] ^= 1;
    ssm_wr32(file + ends[1] + 4, SSM_MAX_PAYLOAD + 1);
    CHECK("an impossible length ends the good part before it", ssm_good_end(file, n) == ends[1]);
    ssm_wr32(file + ends[1] + 4, (uint32_t)(ends[2] - ends[1] - SSM_RECORD_HEAD));
    CHECK("put back, all three records are good again", ssm_good_end(file, n) == n);
  }

  /* any payload bytes: the reader stays inside them (the sanitizers watch) */
  {
    int accepted = 0;
    lp = make_payload(pay, sizeof pay, SSM_RENDER_VD, fa, (uint32_t)la, fb, (uint32_t)lb);
    for (int i = 0; i < 200000; i++) {
      uint8_t m[4096];
      uint32_t len = (uint32_t)lp;
      struct ssm_pipeline p;
      memcpy(m, pay, lp);
      for (int k = 0, flips = 1 + (int)(rnd() % 4); k < flips; k++) m[rnd() % lp] ^= (uint8_t)(1u << (rnd() % 8));
      if (rnd() % 4 == 0) len = rnd() % (uint32_t)lp;
      if (ssm_payload_parse(m, len, &p)) {
        accepted++;
        for (unsigned s = 0; s < p.slots; s++) {
          struct ssm_func f;
          if (p.func[s] && ssm_func_parse(p.func[s], p.func_len[s], &f))
            for (unsigned c = 0; c < f.nconst; c++) {
              uint16_t t, ix;
              const uint8_t *v;
              uint32_t vl;
              ssm_const_at(&f, c, &t, &ix, &v, &vl);
              rng += v[vl - 1];
            }
        }
      }
    }
    printf("     %d of 200000 changed payloads still parse\n", accepted);
    CHECK("200000 changed or cut payloads read within their bytes", 1);
  }

  /* the set of hashes */
  {
    struct ssm_set s = {0};
    int ok = 1;
    for (uint64_t i = 0; i < 100000 && ok; i++) ok = ssm_set_add(&s, i * 0x100000001b3ull) == 1;
    for (uint64_t i = 0; i < 100000 && ok; i++) ok = ssm_set_add(&s, i * 0x100000001b3ull) == 0;
    CHECK("100000 hashes added once each, a second add finds each", ok && s.n == 100000);
    CHECK("a hash of 0 is kept as 1", ssm_set_add(&s, 1) == 0);
    ssm_set_free(&s);
  }

  /* the index line */
  {
    char line[128];
    CHECK("an index line is folder, tab, directory, newline",
          ssm_index_line(line, sizeof line, "C:\\Games\\Foo", "/var/x/y") == 22 && !strcmp(line, "C:\\Games\\Foo\t/var/x/y\n"));
    CHECK("a tab or line break in either is refused",
          !ssm_index_line(line, sizeof line, "C:\\a\tb", "/x") && !ssm_index_line(line, sizeof line, "C:\\a", "/x\ny"));
    CHECK("a line that does not fit is refused", !ssm_index_line(line, 8, "C:\\Games", "/x"));
  }
  return failed;
}
