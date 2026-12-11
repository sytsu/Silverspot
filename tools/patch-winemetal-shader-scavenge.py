#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-07): the shader scavenger (roadmap S7; docs/silverspot/shader-scavenger.md).
#
# Adds silverspot_shader_scavenge(folder, databases, metal version, state file, codecs, status) to winemetal's unix side
# (dxmt/src/winemetal/unix/winemetal_unix.c), which the app's Prepare calls before a game's first start: it walks the game's
# install folder, finds the Direct3D 10/11 programs in its files (build/silverspot-shaders/SilverspotShaderScan.h, pasted in
# here: loose DXBC, Unity bundles and serialized files, Unreal ShaderArchives), converts each once with airconv (the same
# SM50Initialize and SM50Compile calls, arguments and function names as DXMT's d3d11_shader.cpp) and stores the metallibs in
# DXMT's own shader cache databases (dxmt/<exe>/shaders_<metal version>.db, table cache_<kDXMTShaderCacheVersion>, key: the
# bytecode's SHA-1 and the variant digest), so the game's first start finds them there. Only variants whose digest does not
# depend on the game's input layouts or pipeline state are made (ssx_variants). CPU only: no Metal device, no GPU. What a file
# held is remembered in the state file, so a stopped run goes on where it stopped. Native only (the app calls it); remote mode
# is not involved. Idempotent; refuses by name when an anchor moved. Run from the repository root after the other
# patch-winemetal-* scripts except the pipeline count.
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("dxmt/src/winemetal/unix/winemetal_unix.c")
CACHE_HPP = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path("dxmt/src/dxmt/dxmt_shader_cache.hpp")
HEADER = ROOT / "build/silverspot-shaders/SilverspotShaderScan.h"
MARK = "/* Silverspot (2026-12-07): shader scavenger */"
ANCHOR = "static NTSTATUS _madeira_ctl(void *args) {\n"
# Silverspot (2026-12-11): BCD's render-pass check (tests/host/check-render-pass-traffic.py) cuts winemetal_unix.c from its
# late-store helper to _madeira_ctl and compiles that as plain C, so nothing of Silverspot's may stand between the two (the
# first whole IPA build stopped there). With that helper in the file, this code goes in front of it.
RP_STORE = "/* madeira-bcd: late render-pass store actions (tools/patch-winemetal-rp-store.py).\n"


def before_ctl(text, anchor):
    """Where Silverspot's code goes: in front of BCD's late-store helper when it stands right before _madeira_ctl's part of the
    file, else in front of _madeira_ctl."""
    if text.count(RP_STORE) == 1 and text.index(RP_STORE) < text.index(anchor):
        return RP_STORE
    return anchor


def fail(why):
    sys.exit("patch-winemetal-shader-scavenge: " + why + " (winemetal_unix.c moved; update the script)")


GLUE = r'''
/* Silverspot (2026-12-07): shader scavenger */
/* Roadmap S7, tools/patch-winemetal-shader-scavenge.py, docs/silverspot/shader-scavenger.md. silverspot_shader_scavenge walks a
 * game's install folder, finds its Direct3D 10/11 programs (SilverspotShaderScan.h, below), converts each with airconv exactly
 * as DXMT's d3d11_shader.cpp would for the variants that need none of the game's state, and stores them in DXMT's shader cache
 * databases, where the game's first start looks them up. Log tag: [shader-scavenge]. */
#include <sqlite3.h>
#include <ctype.h>
#include <dirent.h>
#include <sys/file.h>
@@HEADER@@

#define SSV_CACHE_VERSION @@VERSION@@   /* kDXMTShaderCacheVersion, dxmt/src/dxmt/dxmt_shader_cache.hpp, at patch time */
#define SSV_MAX_DB 4

struct silverspot_shader_codecs {
  long (*zlib)(const uint8_t *src, size_t sn, uint8_t *dst, size_t dn);
  long (*lzma)(const uint8_t *src, size_t sn, uint8_t *dst, size_t dn);
};

struct silverspot_shader_status {
  int64_t files_total, files_done, bytes_total, bytes_done;
  int64_t found, converted, cached, failed, skipped, other;
  int32_t cancel, workers;
};

struct ssv_db {
  sqlite3 *db;
  sqlite3_stmt *get, *put;
  int pending;
};

struct ssv_run {
  struct ssv_db db[SSV_MAX_DB];
  int ndb;
  uint32_t metal;
  os_unfair_lock dblock, setlock;
  struct ssx_set seen;
  struct silverspot_shader_status *st;
  dispatch_group_t group;
  dispatch_semaphore_t slots;
  dispatch_queue_t q;
  struct ssx_codecs codecs;
  struct ssx_sink sink;
  FILE *state;
  uint64_t pending[256];   /* files looked at whose programs may still be converting */
  int npending;
};

static void ssv_mkdirs(const char *file) {
  char dir[PATH_MAX];
  size_t n = strlen(file);
  if (n >= sizeof dir) return;
  memcpy(dir, file, n + 1);
  for (char *p = dir + 1; *p; p++) {
    if (*p != '/') continue;
    *p = 0;
    mkdir(dir, 0755);
    *p = '/';
  }
}

/* One of DXMT's databases, opened as its CacheWriter does (cache.c): WAL, the table created under the -lock file's lock. */
static int ssv_db_open(struct ssv_db *d, const char *path) {
  char lock[PATH_MAX + 8], sql[160];
  int fd;
  memset(d, 0, sizeof *d);
  ssv_mkdirs(path);
  snprintf(lock, sizeof lock, "%s-lock", path);
  if ((fd = open(lock, O_RDWR | O_CREAT, 0666)) < 0) return 0;
  flock(fd, LOCK_EX);
  if (sqlite3_open_v2(path, &d->db, SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE | SQLITE_OPEN_NOMUTEX, NULL) != SQLITE_OK) {
    sqlite3_close(d->db);
    d->db = NULL;
    flock(fd, LOCK_UN);
    close(fd);
    return 0;
  }
  sqlite3_busy_timeout(d->db, 5000);
  sqlite3_exec(d->db, "PRAGMA journal_mode=WAL;", NULL, NULL, NULL);
  sqlite3_exec(d->db, "PRAGMA synchronous=NORMAL;", NULL, NULL, NULL);
  snprintf(sql, sizeof sql, "CREATE TABLE IF NOT EXISTS cache_%d (key BLOB PRIMARY KEY, value BLOB NOT NULL);", SSV_CACHE_VERSION);
  sqlite3_exec(d->db, sql, NULL, NULL, NULL);
  flock(fd, LOCK_UN);
  close(fd);
  snprintf(sql, sizeof sql, "SELECT value FROM cache_%d WHERE key = ?;", SSV_CACHE_VERSION);
  if (sqlite3_prepare_v2(d->db, sql, -1, &d->get, NULL) != SQLITE_OK) goto bad;
  snprintf(sql, sizeof sql, "INSERT OR IGNORE INTO cache_%d (key, value) VALUES (?, ?);", SSV_CACHE_VERSION);
  if (sqlite3_prepare_v2(d->db, sql, -1, &d->put, NULL) != SQLITE_OK) goto bad;
  return 1;
bad:
  sqlite3_finalize(d->get);
  sqlite3_close(d->db);
  memset(d, 0, sizeof *d);
  return 0;
}

static void ssv_db_commit(struct ssv_db *d) {
  if (d->pending) sqlite3_exec(d->db, "COMMIT;", NULL, NULL, NULL);
  d->pending = 0;
}

static void ssv_db_close(struct ssv_db *d) {
  if (!d->db) return;
  ssv_db_commit(d);
  sqlite3_finalize(d->get);
  sqlite3_finalize(d->put);
  sqlite3_close(d->db);
  memset(d, 0, sizeof *d);
}

/* Caller holds dblock. 1 when the database has the key; when out is given, its value (malloc'd) and size too. */
static int ssv_db_get(struct ssv_db *d, const uint8_t key[40], void **out, size_t *out_n) {
  int has = 0;
  sqlite3_reset(d->get);
  sqlite3_bind_blob(d->get, 1, key, 40, SQLITE_STATIC);
  if (sqlite3_step(d->get) == SQLITE_ROW) {
    has = 1;
    if (out) {
      int n = sqlite3_column_bytes(d->get, 0);
      const void *b = sqlite3_column_blob(d->get, 0);
      *out = n > 0 ? malloc((size_t)n) : NULL;
      if (*out) memcpy(*out, b, (size_t)n);
      else has = 0;
      *out_n = (size_t)n;
    }
  }
  sqlite3_reset(d->get);
  return has;
}

/* Caller holds dblock. Batched: a transaction per 64 entries. */
static void ssv_db_put(struct ssv_db *d, const uint8_t key[40], const void *v, size_t n) {
  if (!d->pending) sqlite3_exec(d->db, "BEGIN;", NULL, NULL, NULL);
  sqlite3_reset(d->put);
  sqlite3_bind_blob(d->put, 1, key, 40, SQLITE_STATIC);
  sqlite3_bind_blob64(d->put, 2, v, n, SQLITE_STATIC);
  sqlite3_step(d->put);
  sqlite3_reset(d->put);
  if (++d->pending >= 64) ssv_db_commit(d);
}

/* One program: the variants ssx_variants names, converted where a database lacks them (copied where another has them). */
static void ssv_convert(struct ssv_run *r, const uint8_t *p, uint32_t n) {
  uint8_t sha[20];
  struct ssx_info si;
  struct ssx_variant v[4];
  int nv, lacks[4][SSV_MAX_DB], todo = 0;
  sm50_shader_t sh = NULL;
  sm50_error_t err = NULL;
  struct MTL_SHADER_REFLECTION refl;
  ssx_sha1_of(p, n, sha);
  if (!ssx_dxbc_info(p, &si) || !(nv = ssx_variants(sha, &si, SSX_PS_DEFAULT, v))) {
    __atomic_add_fetch(&r->st->other, 1, __ATOMIC_RELAXED);
    return;
  }
  os_unfair_lock_lock(&r->dblock);
  for (int k = 0; k < nv; k++) {
    int have = -1, missing = 0;
    for (int d = 0; d < r->ndb; d++) {
      lacks[k][d] = !ssv_db_get(&r->db[d], v[k].key, NULL, NULL);
      if (lacks[k][d]) missing++;
      else if (have < 0) have = d;
    }
    if (missing && have >= 0) {   /* another database has it: copy */
      void *val = NULL;
      size_t vn = 0;
      if (ssv_db_get(&r->db[have], v[k].key, &val, &vn)) {
        for (int d = 0; d < r->ndb; d++)
          if (lacks[k][d]) { ssv_db_put(&r->db[d], v[k].key, val, vn); lacks[k][d] = 0; }
        missing = 0;
      }
      free(val);
    }
    if (missing) todo++;
    else lacks[k][0] = -1;   /* nothing to do for this variant */
  }
  os_unfair_lock_unlock(&r->dblock);
  if (!todo) {
    __atomic_add_fetch(&r->st->cached, 1, __ATOMIC_RELAXED);
    return;
  }
  if (SM50Initialize(p, n, &sh, &refl, &err)) {
    if (err) SM50FreeError(err);
    __atomic_add_fetch(&r->st->failed, 1, __ATOMIC_RELAXED);
    return;
  }
  for (int k = 0; k < nv && !r->st->cancel; k++) {
    struct SM50_SHADER_COMMON_DATA common;
    struct SM50_SHADER_GS_PASS_THROUGH_DATA gs;
    struct SM50_SHADER_PSO_PIXEL_SHADER_DATA ps;
    struct SM50_COMPILED_BITCODE out;
    sm50_bitcode_t bc = NULL;
    void *args = &common;
    if (lacks[k][0] == -1) continue;
    memset(&common, 0, sizeof common);
    common.next = NULL;
    common.type = SM50_SHADER_COMMON;
    common.metal_version = (enum SM50_SHADER_METAL_VERSION)r->metal;
    if (v[k].kind == SSX_VS) {   /* CreateVariantShader(ShaderVariantVertex), no input layout */
      memset(&gs, 0, sizeof gs);
      gs.type = SM50_SHADER_GS_PASS_THROUGH;
      gs.DataEncoded = 0;
      gs.RasterizationDisabled = false;
      gs.next = &common;
      args = &gs;
    } else if (v[k].kind == SSX_PS) {   /* CreateVariantShader(ShaderVariantPixel) */
      memset(&ps, 0, sizeof ps);
      ps.type = SM50_SHADER_PSO_PIXEL_SHADER;
      ps.next = &common;
      ps.sample_mask = v[k].sample_mask;
      ps.dual_source_blending = v[k].dual_source != 0;
      ps.disable_depth_output = v[k].no_depth != 0;
      ps.unorm_output_reg_mask = v[k].unorm_mask;
      args = &ps;
    }                               /* compute: ShaderVariantDefault, the common data alone */
    err = NULL;
    if (SM50Compile(sh, (struct SM50_SHADER_COMPILATION_ARGUMENT_DATA *)args, v[k].name, &bc, &err) || !bc) {
      if (err) SM50FreeError(err);
      __atomic_add_fetch(&r->st->failed, 1, __ATOMIC_RELAXED);
      continue;
    }
    SM50GetCompiledBitcode(bc, &out);
    os_unfair_lock_lock(&r->dblock);
    for (int d = 0; d < r->ndb; d++)
      if (lacks[k][d]) ssv_db_put(&r->db[d], v[k].key, (const void *)out.Data, (size_t)out.Size);
    os_unfair_lock_unlock(&r->dblock);
    SM50DestroyBitcode(bc);
    __atomic_add_fetch(&r->st->converted, 1, __ATOMIC_RELAXED);
  }
  SM50Destroy(sh);
}

struct ssv_job {
  struct ssv_run *r;
  uint32_t n;
  uint8_t p[];
};

static void ssv_job_run(void *ctx) {
  struct ssv_job *j = (struct ssv_job *)ctx;
  struct ssv_run *r = j->r;
  if (!r->st->cancel) ssv_convert(r, j->p, j->n);
  free(j);
  dispatch_semaphore_signal(r->slots);
}

/* The scan found a container: once per run, converted on a worker (at most two per worker waiting). */
static void ssv_found(void *ctx, const uint8_t *p, uint32_t n) {
  struct ssv_run *r = (struct ssv_run *)ctx;
  uint8_t sha[20];
  uint64_t h;
  int added;
  struct ssv_job *j;
  __atomic_add_fetch(&r->st->found, 1, __ATOMIC_RELAXED);
  ssx_sha1_of(p, n, sha);
  memcpy(&h, sha, 8);
  os_unfair_lock_lock(&r->setlock);
  added = ssx_set_add(&r->seen, h);
  os_unfair_lock_unlock(&r->setlock);
  if (added != 1 || !(j = (struct ssv_job *)malloc(sizeof *j + n))) return;
  j->r = r;
  j->n = n;
  memcpy(j->p, p, n);
  dispatch_semaphore_wait(r->slots, DISPATCH_TIME_FOREVER);
  dispatch_group_async_f(r->group, r->q, j, ssv_job_run);
}

static int ssv_pread_all(void *ctx, uint64_t off, void *dst, size_t n) {
  int fd = *(int *)ctx;
  size_t done = 0;
  while (done < n) {
    ssize_t got = pread(fd, (uint8_t *)dst + done, n - done, (off_t)(off + done));
    if (got <= 0) return -1;
    done += (size_t)got;
  }
  return 0;
}

/* One file, by what its name says it is. */
static void ssv_file(struct ssv_run *r, const char *path, const char *name, uint64_t size) {
  char lower[256];
  size_t i;
  int kind, fd, done = 0;
  for (i = 0; name[i] && i < sizeof lower - 1; i++) lower[i] = (char)tolower((unsigned char)name[i]);
  lower[i] = 0;
  kind = ssx_file_kind(lower);
  if (!kind || size < 32 || (fd = open(path, O_RDONLY)) < 0) {
    __atomic_add_fetch(&r->st->bytes_done, (int64_t)size, __ATOMIC_RELAXED);
    return;
  }
  if (kind == 3) {   /* an Unreal ShaderArchive: its header, then each program on its own */
    size_t have = 0;
    uint8_t *head = NULL;
    long need = 8;
    while (need > 0 && (size_t)need > have) {
      size_t want = (size_t)need < (1u << 20) ? (1u << 20) : (size_t)need;
      uint8_t *grown;
      if ((uint64_t)need > size || need > (256l << 20)) { need = -1; break; }
      if (want > size) want = (size_t)size;
      if (!(grown = (uint8_t *)realloc(head, want))) { need = -1; break; }
      head = grown;
      if (ssv_pread_all(&fd, 0, head, want)) { need = -1; break; }
      have = want;
      need = ssx_ue_header_size(head, have);
    }
    if (need > 0 && (size_t)need <= have) done = ssx_ue_archive(head, (size_t)need, size, ssv_pread_all, &fd, &r->sink) >= 0;
    free(head);
  }
  if (!done && kind == 2 && size <= (2ull << 30)) {   /* a UnityFS bundle, mapped */
    uint8_t magic[8];
    if (ssv_pread_all(&fd, 0, magic, 8) == 0 && !memcmp(magic, "UnityFS\0", 8)) {
      void *m = mmap(NULL, (size_t)size, PROT_READ, MAP_PRIVATE, fd, 0);
      if (m != MAP_FAILED) {
        done = ssx_unityfs((const uint8_t *)m, (size_t)size, &r->sink);
        munmap(m, (size_t)size);
      }
    }
  }
  if (!done) {   /* any other file, and an archive that did not open: read in windows */
    struct ssx_stream w;
    uint8_t *chunk = (uint8_t *)malloc(4 << 20);
    if (chunk && ssx_stream_init(&w, kind == 2, &r->sink)) {
      for (uint64_t at = 0; at < size && !r->st->cancel;) {
        ssize_t got = pread(fd, chunk, 4 << 20, (off_t)at);
        if (got <= 0) break;
        ssx_stream_put(&w, chunk, (size_t)got);
        at += (uint64_t)got;
        __atomic_add_fetch(&r->st->bytes_done, got, __ATOMIC_RELAXED);
      }
      ssx_stream_end(&w);
      size = 0;   /* counted as it was read */
    }
    free(chunk);
  }
  __atomic_add_fetch(&r->st->bytes_done, (int64_t)size, __ATOMIC_RELAXED);
  close(fd);
}

/* What a file was when it was looked at (FNV-1a of its path, size and time): a line of the state file. */
static uint64_t ssv_file_id(const char *path, const struct stat *s) {
  char line[PATH_MAX + 64];
  int n = snprintf(line, sizeof line, "%s|%lld|%lld", path, (long long)s->st_size, (long long)s->st_mtime);
  uint64_t h = 0xcbf29ce484222325ull;
  for (int i = 0; i < n && i < (int)sizeof line; i++) h = (h ^ (uint8_t)line[i]) * 0x100000001b3ull;
  return h ? h : 1;
}

/* Waits for the conversions under way, commits them, then writes the files they came from into the state file (when keep). */
static void ssv_settle(struct ssv_run *r, int keep) {
  dispatch_group_wait(r->group, DISPATCH_TIME_FOREVER);
  os_unfair_lock_lock(&r->dblock);
  for (int k = 0; k < r->ndb; k++) ssv_db_commit(&r->db[k]);
  os_unfair_lock_unlock(&r->dblock);
  if (keep && r->state) {
    for (int i = 0; i < r->npending; i++) fprintf(r->state, "%016llx\n", (unsigned long long)r->pending[i]);
    fflush(r->state);
  }
  r->npending = 0;
}

/* Every regular file under dir (symbolic links not followed); count only, or each looked at once. */
static void ssv_walk(struct ssv_run *r, const char *dir, int count, struct ssx_set *done, int depth) {
  DIR *d;
  struct dirent *e;
  if (depth > 24 || !(d = opendir(dir))) return;
  while ((e = readdir(d)) && !r->st->cancel) {
    char path[PATH_MAX];
    struct stat s;
    if (e->d_name[0] == '.' && (!e->d_name[1] || (e->d_name[1] == '.' && !e->d_name[2]))) continue;
    if (snprintf(path, sizeof path, "%s/%s", dir, e->d_name) >= (int)sizeof path || lstat(path, &s)) continue;
    if (S_ISDIR(s.st_mode)) {
      ssv_walk(r, path, count, done, depth + 1);
    } else if (S_ISREG(s.st_mode)) {
      uint64_t id = ssv_file_id(path, &s);
      if (count) {
        r->st->files_total++;
        r->st->bytes_total += s.st_size;
        continue;
      }
      if (ssx_set_add(done, id) == 1) {
        ssv_file(r, path, e->d_name, (uint64_t)s.st_size);
        if (r->st->cancel) break;   /* not finished: looked at again next time */
        r->pending[r->npending++] = id;
        if (r->npending == 256 || s.st_size > (16 << 20)) ssv_settle(r, 1);
      } else {
        __atomic_add_fetch(&r->st->bytes_done, s.st_size, __ATOMIC_RELAXED);
      }
      r->st->files_done++;
    }
  }
  closedir(d);
}

/* Called by the app's Prepare (SilverspotShaderScavenge.swift) on a utility thread. databases: DXMT's database paths, one per
 * line (one per program name the game may run as, SSV_MAX_DB at most); metal_version: 310 or 320, as DXMT's device picks it
 * (dxmt_device.cpp); state: the file that remembers which files were looked at. Returns 0 when done (or stopped: st->cancel),
 * -1 no such folder, -2 no database opened, -4 another Metal version. */
int silverspot_shader_scavenge(const char *folder, const char *databases, uint32_t metal_version, const char *state_path,
                               const struct silverspot_shader_codecs *codecs, struct silverspot_shader_status *st) {
  struct ssv_run *r;
  struct ssx_set done = {0};
  struct stat fs;
  uint64_t t0 = mach_absolute_time();
  mach_timebase_info_data_t tb;
  if (metal_version != 310 && metal_version != 320) return -4;
  if (!folder || stat(folder, &fs) || !S_ISDIR(fs.st_mode)) return -1;
  if (!(r = (struct ssv_run *)calloc(1, sizeof *r))) return -2;
  for (const char *p = databases; p && *p && r->ndb < SSV_MAX_DB;) {
    const char *nl = strchr(p, '\n');
    size_t len = nl ? (size_t)(nl - p) : strlen(p);
    char path[PATH_MAX];
    if (len && len < sizeof path) {
      memcpy(path, p, len);
      path[len] = 0;
      if (ssv_db_open(&r->db[r->ndb], path)) r->ndb++;
      else NSLog(@"[shader-scavenge] cannot open %s", path);
    }
    p += len + (nl != NULL);
  }
  if (!r->ndb) { free(r); return -2; }
  r->metal = metal_version;
  r->st = st;
  r->dblock = OS_UNFAIR_LOCK_INIT;
  r->setlock = OS_UNFAIR_LOCK_INIT;
  if (st->workers < 1) st->workers = 1;
  if (st->workers > 4) st->workers = 4;
  r->group = dispatch_group_create();
  r->slots = dispatch_semaphore_create(st->workers * 2);
  r->q = dispatch_queue_create_with_target("silverspot.shader-scavenge", DISPATCH_QUEUE_CONCURRENT,
                                           dispatch_get_global_queue(QOS_CLASS_UTILITY, 0));
  if (codecs) { r->codecs.zlib = codecs->zlib; r->codecs.lzma = codecs->lzma; }
  r->sink.dxbc = ssv_found;
  r->sink.ctx = r;
  r->sink.codecs = &r->codecs;
  r->sink.cancel = &st->cancel;
  if (state_path) {
    FILE *in = fopen(state_path, "r");
    char line[64];
    if (in) {
      while (fgets(line, sizeof line, in)) {
        unsigned long long id;
        if (sscanf(line, "%16llx", &id) == 1) ssx_set_add(&done, id);
      }
      fclose(in);
    }
    ssv_mkdirs(state_path);
    r->state = fopen(state_path, "a");
  }
  ssv_walk(r, folder, 1, NULL, 0);
  ssv_walk(r, folder, 0, &done, 0);
  ssv_settle(r, !st->cancel);   /* stopped: the files of conversions that were skipped are looked at again next time */
  for (int k = 0; k < r->ndb; k++) ssv_db_close(&r->db[k]);
  if (r->state) fclose(r->state);
  mach_timebase_info(&tb);
  NSLog(@"[shader-scavenge] %s: %lld of %lld files (%lld MB): %lld programs found, %lld converted, %lld already in the cache, "
        @"%lld failed, %lld left to the game, %llu blobs opened, %llu skipped (Oodle, encrypted or too large), Metal %u, "
        @"%d database(s), %.1f s%s",
        folder, st->files_done, st->files_total, st->bytes_total >> 20, st->found, st->converted, st->cached, st->failed,
        st->other, (unsigned long long)r->sink.blobs, (unsigned long long)r->sink.skipped, metal_version, r->ndb,
        (double)(mach_absolute_time() - t0) * tb.numer / tb.denom / 1e9, st->cancel ? " (stopped)" : "");
  st->skipped = (int64_t)r->sink.skipped;
  ssx_set_free(&r->seen);
  ssx_set_free(&done);
  dispatch_release(r->q);
  dispatch_release(r->slots);
  dispatch_release(r->group);
  free(r);
  return 0;
}

'''


def main():
    if not SRC.is_file():
        sys.exit(f"patch-winemetal-shader-scavenge: {SRC} not found (run from the repository root)")
    text = SRC.read_text()
    if MARK in text:
        print("patch-winemetal-shader-scavenge: already applied")
        return
    if not HEADER.is_file():
        sys.exit(f"patch-winemetal-shader-scavenge: {HEADER} missing")
    if not CACHE_HPP.is_file():
        sys.exit(f"patch-winemetal-shader-scavenge: {CACHE_HPP} missing")
    m = re.search(r"constexpr int kDXMTShaderCacheVersion = (\d+);", CACHE_HPP.read_text())
    if not m:
        sys.exit("patch-winemetal-shader-scavenge: kDXMTShaderCacheVersion not found in dxmt_shader_cache.hpp (update the script)")
    for need in ('#include "../airconv_thunks.h"', "#include <os/lock.h>", "#include <mach/mach_time.h>"):
        if need not in text:
            fail(f"{need!r} not found")
    if text.count(ANCHOR) != 1:
        fail("_madeira_ctl not found once")
    if text.index("#include <os/lock.h>") > text.index(ANCHOR):
        fail("os/lock.h is included after _madeira_ctl")
    header = HEADER.read_text()
    body = header[header.index("#ifndef SILVERSPOT_SHADER_SCAN_H"):]
    glue = GLUE.replace("@@HEADER@@", body).replace("@@VERSION@@", m.group(1))
    at = before_ctl(text, ANCHOR)
    text = text.replace(at, glue + at, 1)
    SRC.write_text(text)
    print(f"patch-winemetal-shader-scavenge: shader scavenger patched in (DXMT cache version {m.group(1)})")


if __name__ == "__main__":
    main()
