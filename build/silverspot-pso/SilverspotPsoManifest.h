// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-07): the pipeline manifest's file format (roadmap S6). Plain C, no Metal: compiled into winemetal's unix
// side by tools/patch-winemetal-pso-manifest.py (which pastes this file in, so there is one copy of it) and by the host check
// (tests/host/check-silverspot-pso-manifest.py) with sanitizers.
//
// A manifest is one append-only file, manifest.ssm, next to a pipeline archive's chunks. It starts with a 16-byte header:
//   u32 "SSPM", u32 version (1), u32 layout (a hash of the sizes of winemetal's pipeline structs), u32 0
// and then holds records:
//   u32 "SSPR", u32 payload length, u64 FNV-1a hash of the payload, payload
// A payload is one pipeline as winemetal's builders take it:
//   u8 kind (1 compute, 2 render, 3 render with a vertex descriptor, 4 mesh), u8 function slots, u16 0,
//   u32 info length, u32 vertex descriptor length, info bytes (pointers zeroed), vertex descriptor bytes,
//   per slot: u32 function length (0: none), function bytes
// A function is: u64 library id (ssm_library_id of the metallib's bytes), u16 name length, u16 constants, the name, then per
// constant u16 type, u16 index, u32 value length, value bytes.
//
// A reader stops at the first record whose magic, length or hash is wrong: that and everything after it is a write that did not
// finish, and the writer cuts the file back to the last good record before it appends again. Nothing here decides what a pipeline
// compiles to: Metal looks a pipeline up in an archive by its own key, so a wrong or stale record only costs a compile.
#ifndef SILVERSPOT_PSO_MANIFEST_H
#define SILVERSPOT_PSO_MANIFEST_H

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define SSM_FILE_MAGIC 0x4d505353u   /* "SSPM" */
#define SSM_RECORD_MAGIC 0x52505353u /* "SSPR" */
#define SSM_VERSION 1u
#define SSM_HEADER_BYTES 16u
#define SSM_RECORD_HEAD 16u
#define SSM_MAX_PAYLOAD (1u << 20)
#define SSM_MAX_SLOTS 3u

enum ssm_kind { SSM_COMPUTE = 1, SSM_RENDER = 2, SSM_RENDER_VD = 3, SSM_MESH = 4 };

static inline unsigned ssm_slots_for(unsigned kind) {
  return kind == SSM_COMPUTE ? 1u : kind == SSM_RENDER || kind == SSM_RENDER_VD ? 2u : kind == SSM_MESH ? 3u : 0u;
}

static inline uint32_t ssm_rd32(const uint8_t *p) {
  return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static inline uint16_t ssm_rd16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }
static inline uint64_t ssm_rd64(const uint8_t *p) { return (uint64_t)ssm_rd32(p) | (uint64_t)ssm_rd32(p + 4) << 32; }
static inline void ssm_wr16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void ssm_wr32(uint8_t *p, uint32_t v) { ssm_wr16(p, (uint16_t)v); ssm_wr16(p + 2, (uint16_t)(v >> 16)); }
static inline void ssm_wr64(uint8_t *p, uint64_t v) { ssm_wr32(p, (uint32_t)v); ssm_wr32(p + 4, (uint32_t)(v >> 32)); }

/* FNV-1a, 64-bit. */
static inline uint64_t ssm_hash(const void *data, size_t len, uint64_t h) {
  const uint8_t *p = (const uint8_t *)data;
  for (size_t i = 0; i < len; i++) h = (h ^ p[i]) * 0x100000001b3ull;
  return h;
}
#define SSM_HASH_SEED 0xcbf29ce484222325ull

/* A metallib's id: its bytes and its length; never 0 (0 means "no library"). */
static inline uint64_t ssm_library_id(const void *data, size_t len) {
  uint8_t n[8];
  uint64_t h;
  ssm_wr64(n, (uint64_t)len);
  h = ssm_hash(n, 8, ssm_hash(data, len, SSM_HASH_SEED));
  return h ? h : 1;
}

/* The header's layout word: the sizes of the structs a record copies, so a winemetal whose structs changed starts a new file. */
static inline uint32_t ssm_layout(uint32_t compute, uint32_t render, uint32_t vd, uint32_t mesh) {
  uint8_t b[16];
  uint64_t h;
  ssm_wr32(b, compute); ssm_wr32(b + 4, render); ssm_wr32(b + 8, vd); ssm_wr32(b + 12, mesh);
  h = ssm_hash(b, 16, SSM_HASH_SEED);
  return (uint32_t)(h ^ (h >> 32));
}

static inline void ssm_header(uint8_t out[SSM_HEADER_BYTES], uint32_t layout) {
  ssm_wr32(out, SSM_FILE_MAGIC); ssm_wr32(out + 4, SSM_VERSION); ssm_wr32(out + 8, layout); ssm_wr32(out + 12, 0);
}

/* 1: a header of this version and layout. */
static inline int ssm_header_ok(const uint8_t *p, size_t n, uint32_t layout) {
  return n >= SSM_HEADER_BYTES && ssm_rd32(p) == SSM_FILE_MAGIC && ssm_rd32(p + 4) == SSM_VERSION && ssm_rd32(p + 8) == layout &&
         ssm_rd32(p + 12) == 0;
}

/* The record at off: its payload and hash, and the offset after it. 0 when there is none, or it is cut short or damaged. */
static inline size_t ssm_next(const uint8_t *p, size_t n, size_t off, const uint8_t **payload, uint32_t *len, uint64_t *hash) {
  uint32_t l;
  uint64_t h;
  if (off < SSM_HEADER_BYTES || off > n || n - off < SSM_RECORD_HEAD) return 0;
  if (ssm_rd32(p + off) != SSM_RECORD_MAGIC) return 0;
  l = ssm_rd32(p + off + 4);
  if (!l || l > SSM_MAX_PAYLOAD || n - off - SSM_RECORD_HEAD < l) return 0;
  h = ssm_rd64(p + off + 8);
  if (ssm_hash(p + off + SSM_RECORD_HEAD, l, SSM_HASH_SEED) != h) return 0;
  if (payload) *payload = p + off + SSM_RECORD_HEAD;
  if (len) *len = l;
  if (hash) *hash = h;
  return off + SSM_RECORD_HEAD + l;
}

/* Where the good records end (the header's end for none); everything after is a write that did not finish. */
static inline size_t ssm_good_end(const uint8_t *p, size_t n) {
  size_t off = SSM_HEADER_BYTES, next;
  while ((next = ssm_next(p, n, off, NULL, NULL, NULL))) off = next;
  return off;
}

/* --- building a record ------------------------------------------------------------------------------------------------- */

struct ssm_buf {
  uint8_t *p;
  size_t n, cap;
  int bad; /* out of room: the record is not written */
};

static inline void ssm_put(struct ssm_buf *b, const void *data, size_t len) {
  if (b->bad || len > b->cap - b->n) { b->bad = 1; return; }
  if (len) memcpy(b->p + b->n, data, len);
  b->n += len;
}
static inline void ssm_put16(struct ssm_buf *b, uint16_t v) { uint8_t t[2]; ssm_wr16(t, v); ssm_put(b, t, 2); }
static inline void ssm_put32(struct ssm_buf *b, uint32_t v) { uint8_t t[4]; ssm_wr32(t, v); ssm_put(b, t, 4); }
static inline void ssm_put64(struct ssm_buf *b, uint64_t v) { uint8_t t[8]; ssm_wr64(t, v); ssm_put(b, t, 8); }

/* A function's bytes: begin, then one ssm_func_const per constant (nconst counted by the caller beforehand). */
static inline void ssm_func_begin(struct ssm_buf *b, uint64_t library, const char *name, uint16_t nconst) {
  size_t nl = name ? strlen(name) : 0;
  if (!library || !nl || nl > 0xffff) { b->bad = 1; return; }
  ssm_put64(b, library);
  ssm_put16(b, (uint16_t)nl);
  ssm_put16(b, nconst);
  ssm_put(b, name, nl);
}
static inline void ssm_func_const(struct ssm_buf *b, uint16_t type, uint16_t index, const void *value, uint32_t len) {
  if (!len || len > 64) { b->bad = 1; return; }
  ssm_put16(b, type);
  ssm_put16(b, index);
  ssm_put32(b, len);
  ssm_put(b, value, len);
}

/* A payload. funcs[i] / flen[i]: slot i's function bytes (flen 0: no function there). */
static inline void ssm_payload(struct ssm_buf *b, unsigned kind, const void *info, uint32_t info_len, const void *vd, uint32_t vd_len,
                               const uint8_t *const *funcs, const uint32_t *flen) {
  unsigned slots = ssm_slots_for(kind);
  uint8_t head[4] = {(uint8_t)kind, (uint8_t)slots, 0, 0};
  if (!slots || !info_len || (kind == SSM_RENDER_VD) != (vd_len != 0)) { b->bad = 1; return; }
  ssm_put(b, head, 4);
  ssm_put32(b, info_len);
  ssm_put32(b, vd_len);
  ssm_put(b, info, info_len);
  ssm_put(b, vd, vd_len);
  for (unsigned i = 0; i < slots; i++) {
    ssm_put32(b, flen[i]);
    ssm_put(b, funcs[i], flen[i]);
  }
}

/* A whole record around a payload: out must hold SSM_RECORD_HEAD + len. */
static inline size_t ssm_record(uint8_t *out, const uint8_t *payload, uint32_t len, uint64_t *hash) {
  uint64_t h = ssm_hash(payload, len, SSM_HASH_SEED);
  ssm_wr32(out, SSM_RECORD_MAGIC);
  ssm_wr32(out + 4, len);
  ssm_wr64(out + 8, h);
  memcpy(out + SSM_RECORD_HEAD, payload, len);
  if (hash) *hash = h;
  return SSM_RECORD_HEAD + len;
}

/* --- reading a payload ------------------------------------------------------------------------------------------------- */

struct ssm_pipeline {
  unsigned kind, slots;
  const uint8_t *info, *vd;
  uint32_t info_len, vd_len;
  const uint8_t *func[SSM_MAX_SLOTS];
  uint32_t func_len[SSM_MAX_SLOTS];
};

struct ssm_func {
  uint64_t library;
  char name[256];
  unsigned nconst;
  const uint8_t *consts; /* nconst entries, each read with ssm_const_at */
  uint32_t consts_len;
};

/* 1: a function's bytes are whole (bounds only; the constants are walked here too). */
static inline int ssm_func_parse(const uint8_t *p, uint32_t n, struct ssm_func *f) {
  uint32_t nl, off;
  if (n < 12) return 0;
  f->library = ssm_rd64(p);
  nl = ssm_rd16(p + 8);
  f->nconst = ssm_rd16(p + 10);
  if (!f->library || !nl || nl >= sizeof f->name || n - 12 < nl) return 0;
  memcpy(f->name, p + 12, nl);
  f->name[nl] = 0;
  if (memchr(f->name, 0, nl)) return 0;
  off = 12 + nl;
  f->consts = p + off;
  for (unsigned i = 0; i < f->nconst; i++) {
    uint32_t vl;
    if (n - off < 8) return 0;
    vl = ssm_rd32(p + off + 4);
    if (!vl || vl > 64 || n - off - 8 < vl) return 0;
    off += 8 + vl;
  }
  if (off != n) return 0;
  f->consts_len = n - 12 - nl;
  return 1;
}

/* Constant i of a parsed function (i < nconst). */
static inline void ssm_const_at(const struct ssm_func *f, unsigned i, uint16_t *type, uint16_t *index, const uint8_t **value,
                                uint32_t *len) {
  const uint8_t *p = f->consts;
  for (unsigned k = 0; k < i; k++) p += 8 + ssm_rd32(p + 4);
  *type = ssm_rd16(p);
  *index = ssm_rd16(p + 2);
  *len = ssm_rd32(p + 4);
  *value = p + 8;
}

/* 1: a payload is whole and of a kind this build knows; the functions' bytes are checked too. */
static inline int ssm_payload_parse(const uint8_t *p, uint32_t n, struct ssm_pipeline *o) {
  uint32_t off = 12;
  struct ssm_func f;
  memset(o, 0, sizeof *o);
  if (n < 12) return 0;
  o->kind = p[0];
  o->slots = p[1];
  if (!o->slots || o->slots != ssm_slots_for(o->kind) || p[2] || p[3]) return 0;
  o->info_len = ssm_rd32(p + 4);
  o->vd_len = ssm_rd32(p + 8);
  if (!o->info_len || o->info_len > 4096 || o->vd_len > 4096 || (o->kind == SSM_RENDER_VD) != (o->vd_len != 0)) return 0;
  if (n - off < o->info_len + o->vd_len) return 0;
  o->info = p + off;
  off += o->info_len;
  o->vd = o->vd_len ? p + off : NULL;
  off += o->vd_len;
  for (unsigned i = 0; i < o->slots; i++) {
    uint32_t fl;
    if (n - off < 4) return 0;
    fl = ssm_rd32(p + off);
    off += 4;
    if (n - off < fl) return 0;
    if (fl && !ssm_func_parse(p + off, fl, &f)) return 0;
    o->func[i] = fl ? p + off : NULL;
    o->func_len[i] = fl;
    off += fl;
  }
  return off == n;
}

/* --- a set of record hashes (the writer's "seen", the rebuild's "done") ----------------------------------------------------- */

struct ssm_set {
  uint64_t *slot; /* 0 = empty; a hash of 0 is kept as 1 */
  size_t cap, n;
};

/* 1: added, 0: there already, -1: out of memory. */
static inline int ssm_set_add(struct ssm_set *s, uint64_t h) {
  size_t i;
  if (!h) h = 1;
  if ((s->n + 1) * 2 > s->cap) {
    size_t cap = s->cap ? s->cap * 2 : 1024;
    uint64_t *slot = (uint64_t *)calloc(cap, sizeof *slot);
    if (!slot) return -1;
    for (size_t k = 0; k < s->cap; k++) {
      if (!s->slot[k]) continue;
      for (i = (size_t)(s->slot[k] * 0x9e3779b97f4a7c15ull >> 20) & (cap - 1); slot[i]; i = (i + 1) & (cap - 1)) {}
      slot[i] = s->slot[k];
    }
    free(s->slot);
    s->slot = slot;
    s->cap = cap;
  }
  for (i = (size_t)(h * 0x9e3779b97f4a7c15ull >> 20) & (s->cap - 1); s->slot[i]; i = (i + 1) & (s->cap - 1))
    if (s->slot[i] == h) return 0;
  s->slot[i] = h;
  s->n++;
  return 1;
}

static inline void ssm_set_free(struct ssm_set *s) {
  free(s->slot);
  s->slot = NULL;
  s->cap = s->n = 0;
}

/* --- render pipelines that share their shaders (Silverspot 2026-12-08, roadmap S4; docs/silverspot/metal4-unspecialized.md) -- */

/* Metal 4 can compile a render pipeline once with its output state left open (colour formats, write masks and blending
 * unspecialized; depth and stencil formats are not part of a Metal 4 render pipeline at all) and specialize it cheaply per pass.
 * S4 counts how much of a manifest that would save. keep has one byte per byte of the recorded render info: 0xff where the byte
 * stays part of the pipeline then, 0 for output state, function handles, archive fields and padding. */
struct ssm_pairs {
  long render; /* render pipelines (each recorded once) */
  long pairs;  /* distinct (vertex, fragment) function pairs among them, constants included */
  long compiles; /* distinct pipelines once the output state is left open: what Metal 4 would compile in full */
  long other;  /* compute records (not counted) */
  long bad;    /* records that did not parse, or render info that is not keep_len bytes */
};

static inline uint64_t ssm_pairs_bytes(uint64_t h, const uint8_t *p, uint32_t n) {
  uint8_t l[4];
  ssm_wr32(l, n);
  return ssm_hash(p, n, ssm_hash(l, 4, h));
}

/* Counts the records after a manifest's header (the caller checked it with ssm_header_ok), up to the first damaged one as every
 * reader does. 0, or -1 when out of memory. */
static inline int ssm_pairs_count(const uint8_t *p, size_t n, const uint8_t *keep, uint32_t keep_len, struct ssm_pairs *out) {
  struct ssm_set pairs, whole;
  struct ssm_pipeline pl;
  size_t off = SSM_HEADER_BYTES, next;
  const uint8_t *pay;
  uint32_t len;
  int r = 0;
  memset(out, 0, sizeof *out);
  memset(&pairs, 0, sizeof pairs);
  memset(&whole, 0, sizeof whole);
  while ((next = ssm_next(p, n, off, &pay, &len, NULL))) {
    uint64_t pair, h;
    off = next;
    if (!ssm_payload_parse(pay, len, &pl)) { out->bad++; continue; }
    if (pl.kind != SSM_RENDER && pl.kind != SSM_RENDER_VD) { out->other++; continue; }
    if (pl.info_len != keep_len) { out->bad++; continue; }
    pair = ssm_pairs_bytes(ssm_pairs_bytes(SSM_HASH_SEED, pl.func[0], pl.func_len[0]), pl.func[1], pl.func_len[1]);
    h = ssm_pairs_bytes(pair, pl.vd, pl.vd_len);   /* the vertex descriptor is fetch code: never left open */
    for (uint32_t i = 0; i < keep_len; i++) h = (h ^ (uint8_t)(pl.info[i] & keep[i])) * 0x100000001b3ull;
    out->render++;
    if (ssm_set_add(&pairs, pair) < 0 || ssm_set_add(&whole, h) < 0) { r = -1; break; }
  }
  out->pairs = (long)pairs.n;
  out->compiles = (long)whole.n;
  ssm_set_free(&pairs);
  ssm_set_free(&whole);
  return r;
}

/* The share of render pipelines Metal 4 would specialize instead of compiling, in tenths of a percent. */
static inline long ssm_pairs_permille(const struct ssm_pairs *s) {
  return s->render > 0 ? (s->render - s->compiles) * 1000 / s->render : 0;
}

/* --- the index of manifests (Application Support/Silverspot/PipelineManifests.txt) ------------------------------------------ */

/* One line: the game's folder as the app published it (BCD_GAME_FOLDER, a Windows path), a tab, the manifest's directory. Tabs
 * and line breaks cannot be in either; 0 when one is. */
static inline size_t ssm_index_line(char *out, size_t cap, const char *owner, const char *dir) {
  size_t a = strlen(owner), b = strlen(dir);
  if (!a || !b || strpbrk(owner, "\t\r\n") || strpbrk(dir, "\t\r\n") || a + b + 3 > cap) return 0;
  memcpy(out, owner, a);
  out[a] = '\t';
  memcpy(out + a + 1, dir, b);
  out[a + 1 + b] = '\n';
  out[a + 2 + b] = 0;
  return a + 2 + b;
}

#endif
