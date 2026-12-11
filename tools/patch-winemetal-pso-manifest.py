#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-07): the pipeline manifest and its rebuild (roadmap S6; docs/silverspot/pipeline-manifest.md).
#
# Adds to winemetal's unix side (dxmt/src/winemetal/unix/winemetal_unix.c):
#   - a recorder: with the pipeline archive on (madeira-d3d12's pso-archive, which names a folder through MadeiraCtl op 11) and
#     pso-manifest = 1, every render and compute pipeline that session creates is written once into <folder>/manifest.ssm
#     (build/silverspot-pso/SilverspotPsoManifest.h, pasted in here), with the metallibs its functions came from in <folder>/lib;
#   - silverspot_pso_rebuild(folder, status): the app's Prepare builds every recorded descriptor again with the same builders and
#     compiles it into new archive chunks (one archive per worker thread), so pipelines an iOS update made unreadable come back
#     without playing.
#   - silverspot_pso_count_pairs(folder, counts) (2026-12-08, roadmap S4): how many recorded render pipelines share their shaders
#     and differ only in output state, i.e. what Metal 4's unspecialized pipelines (S8) would save. Read-only.
# Hooks: newLibrary, newFunction, newFunctionWithConstants, the compute / render / render-with-vertex-descriptor builders (a note at
# their start and a capture point the rebuild uses before they look in any archive) and madeira_arch_name. Mesh pipelines are
# left out: on iOS they never use an archive. Remote mode records and rebuilds nothing. Idempotent; refuses by name when an
# anchor moved. Run from the repository root after every other patch-winemetal-* except the pipeline count.
import pathlib
import re
import sys

SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path("dxmt/src/winemetal/unix/winemetal_unix.c")
HEADER = pathlib.Path(__file__).resolve().parents[1] / "build/silverspot-pso/SilverspotPsoManifest.h"
MARK = "/* Silverspot (2026-12-07): pipeline manifest */"


def fail(why):
    sys.exit("patch-winemetal-pso-manifest: " + why + " (winemetal_unix.c moved; update the script)")


RECORDER = r'''
/* Silverspot (2026-12-07): pipeline manifest */
/* Roadmap S6, tools/patch-winemetal-pso-manifest.py, docs/silverspot/pipeline-manifest.md. With the pipeline archive on
 * (madeira-d3d12's pso-archive names a folder through MadeiraCtl op 11) and pso-manifest = 1, every render and compute pipeline
 * created in that session is written once into <folder>/manifest.ssm: winemetal's own pipeline info (pointers zeroed) and, for
 * each function, the id of the metallib it came from, its name and its constants. The metallibs are kept in
 * <folder>/lib/<id>.metallib, MADEIRA_PSO_MANIFEST_MB (default 512) at most. silverspot_pso_rebuild (further down, called by the
 * app's Prepare) builds the descriptors again with the same builders and compiles them into new chunks of that folder. Only the
 * session of the game that named the folder is recorded (BCD_GAME_FOLDER), and Application Support/Silverspot/
 * PipelineManifests.txt says which game's folder it is. Log tag: [pso-manifest]. */
#include <dirent.h>
@@HEADER@@
struct silverspot_pso_status {
  int64_t total, done, built, found, failed, skipped;
  int32_t cancel, workers;
};

static _Atomic int ssm_on;
static char ssm_dir[1024], ssm_owner[1024];
static os_unfair_lock ssm_lock = OS_UNFAIR_LOCK_INIT;
static int ssm_fd = -1;
static struct ssm_set ssm_seen;
static _Atomic long ssm_recorded, ssm_unrecorded, ssm_libs_kept, ssm_libs_over;
static _Atomic unsigned long long ssm_lib_bytes, ssm_lib_cap;
static dispatch_queue_t ssm_q;
static __thread int ssm_rebuilding;
static __thread id *ssm_capture_to;
static char ssm_lib_key, ssm_fn_key;

static uint32_t ssm_layout_now(void) {
  return ssm_layout((uint32_t)sizeof(struct WMTComputePipelineInfo), (uint32_t)sizeof(struct WMTRenderPipelineInfo),
                    (uint32_t)sizeof(struct WMTVertexDescriptorInfo), (uint32_t)sizeof(struct WMTMeshRenderPipelineInfo));
}

/* ssm_lock held: the bytes of the folder's kept metallibs. */
static void ssm_count_libs_locked(void) {
  char path[1100], file[1400];
  unsigned long long total = 0;
  struct dirent *e;
  struct stat st;
  DIR *d;
  snprintf(path, sizeof path, "%s/lib", ssm_dir);
  mkdir(path, 0755);
  if ((d = opendir(path))) {
    while ((e = readdir(d))) {
      if (e->d_name[0] == '.') continue;
      snprintf(file, sizeof file, "%s/%s", path, e->d_name);
      if (!stat(file, &st)) total += (unsigned long long)st.st_size;
    }
    closedir(d);
  }
  atomic_store_explicit(&ssm_lib_bytes, total, memory_order_relaxed);
}

/* ssm_lock held: opens the folder's manifest, cut back to its last good record (a new one when it has another layout), and
 * puts the records' hashes in ssm_seen. */
static int ssm_open_locked(void) {
  char path[1100];
  struct stat st;
  uint8_t *buf = NULL;
  size_t good = 0;
  long kept = 0;
  int fd;
  snprintf(path, sizeof path, "%s/manifest.ssm", ssm_dir);
  fd = open(path, O_RDWR | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
  if (fd < 0) return 0;
  if (fstat(fd, &st)) { close(fd); return 0; }
  if (st.st_size > 0 && st.st_size <= (64ll << 20) && (buf = malloc((size_t)st.st_size))) {
    ssize_t got = pread(fd, buf, (size_t)st.st_size, 0);
    if (got == (ssize_t)st.st_size && ssm_header_ok(buf, (size_t)got, ssm_layout_now())) {
      size_t off = SSM_HEADER_BYTES, next;
      uint64_t h;
      while ((next = ssm_next(buf, (size_t)got, off, NULL, NULL, &h))) {
        if (ssm_set_add(&ssm_seen, h) < 0) break;
        kept++;
        off = next;
      }
      good = off;
    }
  }
  free(buf);
  if ((off_t)good != st.st_size && ftruncate(fd, (off_t)good)) { close(fd); return 0; }
  if (!good) {
    uint8_t head[SSM_HEADER_BYTES];
    ssm_set_free(&ssm_seen);
    kept = 0;
    ssm_header(head, ssm_layout_now());
    if (write(fd, head, sizeof head) != (ssize_t)sizeof head) { close(fd); return 0; }
  }
  ssm_fd = fd;
  fprintf(stderr, "[pso-manifest] recording into %s: %ld pipelines there already, %llu MB of metallibs of %llu "
                  "(pso-manifest, MADEIRA_PSO_MANIFEST_MB)\n", ssm_dir, kept,
          atomic_load_explicit(&ssm_lib_bytes, memory_order_relaxed) >> 20,
          atomic_load_explicit(&ssm_lib_cap, memory_order_relaxed) >> 20);
  return 1;
}

/* Application Support/Silverspot/PipelineManifests.txt gets "<game folder>\t<folder>" once. */
static void ssm_index_add(const char *owner, const char *dir) {
  char line[2200];
  size_t n = ssm_index_line(line, sizeof line, owner, dir);
  if (!n) return;
  @autoreleasepool {
    NSString *base = NSSearchPathForDirectoriesInDomains(NSApplicationSupportDirectory, NSUserDomainMask, YES).firstObject;
    NSString *folder = base ? [base stringByAppendingPathComponent:@"Silverspot"] : nil;
    struct stat st;
    int fd, found = 0;
    if (!folder) return;
    [[NSFileManager defaultManager] createDirectoryAtPath:folder withIntermediateDirectories:YES attributes:nil error:nil];
    fd = open([[folder stringByAppendingPathComponent:@"PipelineManifests.txt"] fileSystemRepresentation],
              O_RDWR | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (fd < 0) return;
    if (!fstat(fd, &st) && st.st_size > 0 && st.st_size < (1 << 20)) {
      char *all = malloc((size_t)st.st_size + 1);
      if (all && pread(fd, all, (size_t)st.st_size, 0) == (ssize_t)st.st_size) {
        const char *p = all;
        all[st.st_size] = 0;
        while ((p = strstr(p, line))) {
          if (p == all || p[-1] == '\n') { found = 1; break; }
          p++;
        }
      }
      free(all);
    }
    if (!found) {
      ssize_t w = write(fd, line, n);
      (void)w;
    }
    close(fd);
  }
}

/* madeira_arch_name: the pipeline archive's folder for this session (ok), or a refusal (another folder was named before). */
static void ssm_named(const char *dir, int ok) {
  const char *owner = getenv("BCD_GAME_FOLDER"), *env = getenv("MADEIRA_PSO_MANIFEST_MB");
  int wanted = ok && dir && madeira_cfg_int("pso-manifest", 0) > 0, on = 0;
  char o[1024] = "", d[1024] = "";
  os_unfair_lock_lock(&ssm_lock);
  atomic_store_explicit(&ssm_on, 0, memory_order_release);
  if (ssm_fd >= 0) { close(ssm_fd); ssm_fd = -1; }
  ssm_set_free(&ssm_seen);
  ssm_dir[0] = ssm_owner[0] = 0;
  if (wanted && owner && *owner && strlen(owner) < sizeof ssm_owner && strlen(dir) < sizeof ssm_dir - 64) {
    strcpy(ssm_dir, dir);
    strcpy(ssm_owner, owner);
    atomic_store_explicit(&ssm_lib_cap, (unsigned long long)(env && atoi(env) > 0 ? atoi(env) : 512) << 20, memory_order_relaxed);
    if (!ssm_q) ssm_q = dispatch_queue_create("silverspot.pso-manifest",
                                              dispatch_queue_attr_make_with_qos_class(DISPATCH_QUEUE_SERIAL, QOS_CLASS_UTILITY, 0));
    ssm_count_libs_locked();
    if (ssm_open_locked()) {
      on = 1;
      strcpy(o, ssm_owner);
      strcpy(d, ssm_dir);
      atomic_store_explicit(&ssm_on, 1, memory_order_release);
    } else {
      ssm_dir[0] = ssm_owner[0] = 0;
    }
  }
  os_unfair_lock_unlock(&ssm_lock);
  if (on) ssm_index_add(o, d);
  else if (wanted)
    fprintf(stderr, "[pso-manifest] not recording: %s\n",
            !owner || !*owner ? "the app published no game folder (BCD_GAME_FOLDER)" : "the manifest could not be opened");
}

/* newLibraryWithData: the library's id, and its bytes kept once (on a utility queue). */
static void ssm_note_library(id lib, dispatch_data_t data) {
  const void *bytes = NULL;
  size_t len = 0;
  dispatch_data_t flat;
  uint64_t lid;
  char path[1100], dir[1024];
  char *p;
  if (!lib || !data || ssm_rebuilding || atomic_load_explicit(&ssm_on, memory_order_acquire) != 1) return;
  flat = dispatch_data_create_map(data, &bytes, &len);
  if (!flat) return;
  if (!len || !bytes) { dispatch_release(flat); return; }
  lid = ssm_library_id(bytes, len);
  {
    NSNumber *n = [[NSNumber alloc] initWithUnsignedLongLong:lid];
    objc_setAssociatedObject(lib, &ssm_lib_key, n, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    [n release];
  }
  os_unfair_lock_lock(&ssm_lock);
  strcpy(dir, ssm_dir);
  os_unfair_lock_unlock(&ssm_lock);
  snprintf(path, sizeof path, "%s/lib/%016llx.metallib", dir, (unsigned long long)lid);
  if (!dir[0] || !access(path, F_OK)) { dispatch_release(flat); return; }
  if (atomic_fetch_add_explicit(&ssm_lib_bytes, len, memory_order_relaxed) + len >
      atomic_load_explicit(&ssm_lib_cap, memory_order_relaxed)) {
    atomic_fetch_sub_explicit(&ssm_lib_bytes, len, memory_order_relaxed);
    atomic_fetch_add_explicit(&ssm_libs_over, 1, memory_order_relaxed);
    dispatch_release(flat);
    return;
  }
  if (!(p = strdup(path))) { dispatch_release(flat); return; }
  dispatch_async(ssm_q, ^{
    char tmp[1200];
    int fd, ok = 0;
    snprintf(tmp, sizeof tmp, "%s.tmp", p);
    fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd >= 0) {
      ok = write(fd, bytes, len) == (ssize_t)len;
      close(fd);
      if (ok && !rename(tmp, p)) atomic_fetch_add_explicit(&ssm_libs_kept, 1, memory_order_relaxed);
      else unlink(tmp);
    }
    dispatch_release(flat);
    free(p);
  });
}

/* newFunction / newFunctionWithConstants: the function's bytes (library id, name, constants), kept on the function. */
static void ssm_note_function(id fn, id lib, const char *name, const struct WMTFunctionConstant *cs, uint64_t n) {
  uint8_t buf[2048];
  struct ssm_buf b = {buf, 0, sizeof buf, 0};
  NSNumber *lid;
  if (!fn || !lib || !name || n > 64 || ssm_rebuilding || atomic_load_explicit(&ssm_on, memory_order_acquire) != 1) return;
  if (!(lid = objc_getAssociatedObject(lib, &ssm_lib_key))) return;
  ssm_func_begin(&b, [lid unsignedLongLongValue], name, (uint16_t)n);
  for (uint64_t k = 0; k < n && !b.bad; k++) {
    uint32_t vl = wmt_const_size((unsigned)cs[k].type);
    if (!vl || !cs[k].data.ptr) { b.bad = 1; break; }
    ssm_func_const(&b, (uint16_t)cs[k].type, cs[k].index, cs[k].data.ptr, vl);
  }
  if (!b.bad) {
    NSData *d = [[NSData alloc] initWithBytes:buf length:b.n];
    objc_setAssociatedObject(fn, &ssm_fn_key, d, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    [d release];
  }
}

/* A builder's pipeline: written once when every function it names has its bytes. */
static void ssm_note(unsigned kind, const void *info, uint32_t info_len, const void *vd, uint32_t vd_len, id f0, id f1) {
  id fns[2] = {f0, f1};
  const uint8_t *fb[SSM_MAX_SLOTS] = {0};
  uint32_t fl[SSM_MAX_SLOTS] = {0};
  uint8_t pay[8192], rec[8192 + SSM_RECORD_HEAD];
  struct ssm_buf b = {pay, 0, sizeof pay, 0};
  const char *owner = getenv("BCD_GAME_FOLDER");
  long recorded = 0;
  uint64_t h;
  size_t n;
  int broke = 0;
  for (unsigned i = 0; i < ssm_slots_for(kind) && i < 2; i++) {
    NSData *d;
    if (!fns[i]) continue;
    if (!(d = objc_getAssociatedObject(fns[i], &ssm_fn_key))) {
      atomic_fetch_add_explicit(&ssm_unrecorded, 1, memory_order_relaxed);
      return;
    }
    fb[i] = d.bytes;
    fl[i] = (uint32_t)d.length;
  }
  ssm_payload(&b, kind, info, info_len, vd, vd_len, fb, fl);
  if (b.bad) { atomic_fetch_add_explicit(&ssm_unrecorded, 1, memory_order_relaxed); return; }
  n = ssm_record(rec, pay, (uint32_t)b.n, &h);
  os_unfair_lock_lock(&ssm_lock);
  if (atomic_load_explicit(&ssm_on, memory_order_relaxed) == 1 && ssm_fd >= 0 && owner && !strcmp(owner, ssm_owner) &&
      ssm_set_add(&ssm_seen, h) == 1) {
    if (write(ssm_fd, rec, n) == (ssize_t)n) recorded = atomic_fetch_add_explicit(&ssm_recorded, 1, memory_order_relaxed) + 1;
    else { atomic_store_explicit(&ssm_on, 0, memory_order_relaxed); broke = 1; }
  }
  os_unfair_lock_unlock(&ssm_lock);
  if (broke) fprintf(stderr, "[pso-manifest] a write failed (%s); not recording for the rest of the session\n", strerror(errno));
  if (recorded && recorded % 500 == 0)
    fprintf(stderr, "[pso-manifest] %ld pipelines recorded this session, %ld without their functions' bytes; %ld metallibs kept, "
                    "%ld over the cap\n", recorded, atomic_load_explicit(&ssm_unrecorded, memory_order_relaxed),
            atomic_load_explicit(&ssm_libs_kept, memory_order_relaxed), atomic_load_explicit(&ssm_libs_over, memory_order_relaxed));
}

static void ssm_note_compute(const struct WMTComputePipelineInfo *info) {
  struct WMTComputePipelineInfo c;
  if (!info || ssm_rebuilding || atomic_load_explicit(&ssm_on, memory_order_acquire) != 1) return;
  c = *info;
  c.compute_function = 0;
  c.binary_archives_for_lookup.ptr = NULL;
  c.binary_archive_for_serialization = 0;
  c.num_binary_archives_for_lookup = 0;
  c.fail_on_binary_archive_miss = 0;
  ssm_note(SSM_COMPUTE, &c, (uint32_t)sizeof c, NULL, 0, (id)info->compute_function, nil);
}

static void ssm_note_render(const struct WMTRenderPipelineInfo *info, const struct WMTVertexDescriptorInfo *vd) {
  struct WMTRenderPipelineInfo c;
  if (!info || ssm_rebuilding || atomic_load_explicit(&ssm_on, memory_order_acquire) != 1) return;
  c = *info;
  c.vertex_function = 0;
  c.fragment_function = 0;
  c.binary_archives_for_lookup.ptr = NULL;
  c.binary_archive_for_serialization = 0;
  c.num_binary_archives_for_lookup = 0;
  c.fail_on_binary_archive_miss = 0;
  ssm_note(vd ? SSM_RENDER_VD : SSM_RENDER, &c, (uint32_t)sizeof c, vd, vd ? (uint32_t)sizeof *vd : 0,
           (id)info->vertex_function, (id)info->fragment_function);
}

/* The rebuild's capture point in each builder: the finished descriptor, before any archive is looked at. */
static int ssm_capture(id descriptor) {
  if (!ssm_capture_to) return 0;
  *ssm_capture_to = [descriptor retain];
  return 1;
}

'''

REBUILD = r'''
/* Silverspot (2026-12-07): pipeline manifest rebuild (roadmap S6; tools/patch-winemetal-pso-manifest.py). Called by the app's
 * Prepare (SilverspotPipelineRebuild.swift) while no game runs: every pipeline in <folder>/manifest.ssm is built again from its
 * recorded info with the builders above (captured before they look in any archive), looked up in the folder's chunks this Metal
 * can read (one found there is skipped), and otherwise compiled into a new archive, one per worker thread (several threads on one
 * serializer have crashed Metal's compiler), saved as the folder's next chunk every MADEIRA_ARCH_CHUNK pipelines. Chunks this
 * Metal cannot read (another iOS or GPU) are deleted first, as the archive's own load does; MADEIRA_PSO_ARCHIVE_MB still caps the
 * folder. Returns the pipelines compiled, or -1 (no manifest), -2 (written by another winemetal layout), -3 (no Metal device),
 * -5 (remote mode). status->cancel stops it between pipelines; what was saved stays. */
struct ssm_rebuild {
  const char *dir;
  struct silverspot_pso_status *st;
  id<MTLDevice> dev;
  NSArray *chunks;
  const uint8_t **pl;
  uint32_t *len;
  long count;
  _Atomic long next;
  os_unfair_lock lock;
  NSMutableDictionary *libs;
  NSMutableArray *saved;
  unsigned next_chunk, new_chunks;
  int same;
  unsigned long long bytes, cap;
  _Atomic int full;
};

static id<MTLLibrary> ssm_rebuild_library(struct ssm_rebuild *r, uint64_t lid) {
  NSNumber *key = [NSNumber numberWithUnsignedLongLong:lid];
  char path[1200];
  NSData *data;
  id found;
  id<MTLLibrary> lib = nil;
  os_unfair_lock_lock(&r->lock);
  found = [[r->libs objectForKey:key] retain];
  os_unfair_lock_unlock(&r->lock);
  if (found) {
    if (found == (id)[NSNull null]) { [found release]; return nil; }
    return found;
  }
  snprintf(path, sizeof path, "%s/lib/%016llx.metallib", r->dir, (unsigned long long)lid);
  data = [NSData dataWithContentsOfFile:[NSString stringWithUTF8String:path] options:NSDataReadingMappedIfSafe error:nil];
  if (data.length && ssm_library_id(data.bytes, data.length) == lid) {
    dispatch_data_t dd = dispatch_data_create(data.bytes, data.length, NULL, DISPATCH_DATA_DESTRUCTOR_DEFAULT);
    NSError *e = nil;
    if (dd) {
      lib = [r->dev newLibraryWithData:dd error:&e];
      dispatch_release(dd);
    }
  }
  os_unfair_lock_lock(&r->lock);
  [r->libs setObject:lib ? (id)lib : (id)[NSNull null] forKey:key];
  os_unfair_lock_unlock(&r->lock);
  return lib;
}

static id<MTLFunction> ssm_rebuild_function(struct ssm_rebuild *r, const uint8_t *p, uint32_t n) {
  struct ssm_func f;
  id<MTLLibrary> lib;
  id<MTLFunction> fn = nil;
  NSString *name;
  if (!ssm_func_parse(p, n, &f) || !(lib = ssm_rebuild_library(r, f.library))) return nil;
  name = [[NSString alloc] initWithUTF8String:f.name];
  if (!f.nconst) {
    fn = [lib newFunctionWithName:name];
  } else {
    MTLFunctionConstantValues *v = [[MTLFunctionConstantValues alloc] init];
    NSError *e = nil;
    int good = 1;
    for (unsigned i = 0; i < f.nconst; i++) {
      uint16_t type, index;
      const uint8_t *value;
      uint32_t vl;
      ssm_const_at(&f, i, &type, &index, &value, &vl);
      if (vl != wmt_const_size(type)) { good = 0; break; }
      [v setConstantValue:value type:(MTLDataType)type atIndex:index];
    }
    if (good) fn = [lib newFunctionWithName:name constantValues:v error:&e];
    [v release];
  }
  [name release];
  [lib release];
  return fn;
}

/* 1 compiled into arch, 2 found in a saved chunk, 0 failed, -1 skipped (its metallib or function is missing). */
static int ssm_rebuild_one(struct ssm_rebuild *r, const uint8_t *pl, uint32_t len, id<MTLBinaryArchive> arch) {
  struct ssm_pipeline p;
  id<MTLFunction> f[2] = {nil, nil};
  id d = nil, pso = nil;
  NSError *e = nil;
  int out = -1;
  if (!ssm_payload_parse(pl, len, &p) || p.kind == SSM_MESH) return -1;
  for (unsigned i = 0; i < p.slots && i < 2; i++)
    if (p.func[i] && !(f[i] = ssm_rebuild_function(r, p.func[i], p.func_len[i]))) goto done;
  out = 0;
  ssm_rebuilding = 1;
  ssm_capture_to = &d;
  if (p.kind == SSM_COMPUTE && p.info_len == sizeof(struct WMTComputePipelineInfo)) {
    struct WMTComputePipelineInfo info;
    struct unixcall_mtldevice_newcomputepso a;
    memcpy(&info, p.info, sizeof info);
    info.compute_function = (obj_handle_t)f[0];
    memset(&a, 0, sizeof a);
    a.device = (obj_handle_t)r->dev;
    a.info.ptr = &info;
    _MTLDevice_newComputePipelineState(&a);
    pso = (id)a.ret_pso;
  } else if ((p.kind == SSM_RENDER || p.kind == SSM_RENDER_VD) && p.info_len == sizeof(struct WMTRenderPipelineInfo)) {
    struct WMTRenderPipelineInfo info;
    memcpy(&info, p.info, sizeof info);
    info.vertex_function = (obj_handle_t)f[0];
    info.fragment_function = (obj_handle_t)f[1];
    if (p.kind == SSM_RENDER) {
      struct unixcall_mtldevice_newrenderpso a;
      memset(&a, 0, sizeof a);
      a.device = (obj_handle_t)r->dev;
      a.info.ptr = &info;
      _MTLDevice_newRenderPipelineState(&a);
      pso = (id)a.ret_pso;
    } else if (p.vd_len == sizeof(struct WMTVertexDescriptorInfo)) {
      struct WMTVertexDescriptorInfo vd;
      struct unixcall_mtldevice_newrenderpso_vd a;
      memcpy(&vd, p.vd, sizeof vd);
      memset(&a, 0, sizeof a);
      a.device = (obj_handle_t)r->dev;
      a.info.ptr = &info;
      a.vd.ptr = &vd;
      _MTLDevice_newRenderPipelineStateVD(&a);
      pso = (id)a.ret_pso;
    }
  }
  ssm_capture_to = NULL;
  ssm_rebuilding = 0;
  [pso release];   /* a builder that returned before the capture point */
  pso = nil;
  if (!d) goto done;
  if (r->chunks.count) {   /* already in a chunk this Metal reads: nothing to compile */
    if (p.kind == SSM_COMPUTE) {
      MTLComputePipelineDescriptor *cd = d;
      cd.binaryArchives = r->chunks;
      pso = [r->dev newComputePipelineStateWithDescriptor:cd options:MTLPipelineOptionFailOnBinaryArchiveMiss reflection:nil error:&e];
      cd.binaryArchives = nil;
    } else {
      MTLRenderPipelineDescriptor *rd = d;
      rd.binaryArchives = r->chunks;
      pso = [r->dev newRenderPipelineStateWithDescriptor:rd options:MTLPipelineOptionFailOnBinaryArchiveMiss reflection:nil error:&e];
      rd.binaryArchives = nil;
    }
    if (pso) { [pso release]; out = 2; goto done; }
    e = nil;
  }
  if (p.kind == SSM_COMPUTE) out = [arch addComputePipelineFunctionsWithDescriptor:(MTLComputePipelineDescriptor *)d error:&e] ? 1 : 0;
  else out = [arch addRenderPipelineFunctionsWithDescriptor:(MTLRenderPipelineDescriptor *)d error:&e] ? 1 : 0;
done:
  [d release];
  [f[0] release];
  [f[1] release];
  return out;
}

static unsigned ssm_rebuild_chunk_number(struct ssm_rebuild *r) {
  __block unsigned k;
  if (r->same && madeira_arch_q) {   /* this run's pipeline archive uses the folder: share its numbering */
    dispatch_sync(madeira_arch_q, ^{ k = madeira_arch_next++; });
    return k;
  }
  os_unfair_lock_lock(&r->lock);
  k = r->next_chunk++;
  os_unfair_lock_unlock(&r->lock);
  return k;
}

static void ssm_rebuild_save(struct ssm_rebuild *r, id<MTLBinaryArchive> arch, unsigned n) {
  char tmp[1200], path[1200];
  NSError *e = nil;
  struct stat st;
  unsigned k;
  if (!arch || !n) return;
  k = ssm_rebuild_chunk_number(r);
  snprintf(tmp, sizeof tmp, "%s/chunk-%u.tmp", r->dir, k);
  snprintf(path, sizeof path, "%s/chunk-%u.metalar", r->dir, k);
  if (![arch serializeToURL:[NSURL fileURLWithPath:[NSString stringWithUTF8String:tmp]] error:&e] || e || rename(tmp, path)) {
    unlink(tmp);
    fprintf(stderr, "[pso-manifest] chunk %u NOT saved (%u pipelines): %s\n", k, n,
            e ? [[e localizedDescription] UTF8String] : "rename failed");
    return;
  }
  os_unfair_lock_lock(&r->lock);
  if (!stat(path, &st)) r->bytes += (unsigned long long)st.st_size;
  if (r->bytes >= r->cap) atomic_store_explicit(&r->full, 1, memory_order_relaxed);
  [r->saved addObject:[NSString stringWithUTF8String:path]];
  r->new_chunks++;
  os_unfair_lock_unlock(&r->lock);
}

static void ssm_rebuild_worker(struct ssm_rebuild *r) {
  id<MTLBinaryArchive> arch = nil;
  unsigned n = 0;
  for (;;) {
    long i;
    if (__atomic_load_n(&r->st->cancel, __ATOMIC_RELAXED) || atomic_load_explicit(&r->full, memory_order_relaxed)) break;
    i = atomic_fetch_add_explicit(&r->next, 1, memory_order_relaxed);
    if (i >= r->count) break;
    @autoreleasepool {
      int got = 0;
      if (!arch) {
        MTLBinaryArchiveDescriptor *desc = [[MTLBinaryArchiveDescriptor alloc] init];
        NSError *e = nil;
        arch = [r->dev newBinaryArchiveWithDescriptor:desc error:&e];
        [desc release];
      }
      if (arch) got = ssm_rebuild_one(r, r->pl[i], r->len[i], arch);
      if (got == 1) { __atomic_fetch_add(&r->st->built, 1, __ATOMIC_RELAXED); n++; }
      else if (got == 2) __atomic_fetch_add(&r->st->found, 1, __ATOMIC_RELAXED);
      else if (got == 0) __atomic_fetch_add(&r->st->failed, 1, __ATOMIC_RELAXED);
      else __atomic_fetch_add(&r->st->skipped, 1, __ATOMIC_RELAXED);
      __atomic_fetch_add(&r->st->done, 1, __ATOMIC_RELAXED);
      if (n >= MADEIRA_ARCH_CHUNK) {
        ssm_rebuild_save(r, arch, n);
        [arch release];
        arch = nil;
        n = 0;
      }
    }
  }
  if (arch) {
    @autoreleasepool { ssm_rebuild_save(r, arch, n); }
    [arch release];
  }
}

/* The folder's chunks this Metal reads; the others are deleted unless this run's pipeline archive holds the folder. */
static NSMutableArray *ssm_rebuild_chunks(struct ssm_rebuild *r, unsigned *dropped) {
  NSMutableArray *list = [[NSMutableArray alloc] init];
  struct dirent *e;
  DIR *d = opendir(r->dir);
  if (!d) return list;
  while ((e = readdir(d))) {
    char path[1200];
    unsigned k;
    int used = 0;
    struct stat st;
    if (sscanf(e->d_name, "chunk-%u%n", &k, &used) != 1 || !used || strcmp(e->d_name + used, ".metalar")) continue;
    if (k >= r->next_chunk) r->next_chunk = k + 1;
    snprintf(path, sizeof path, "%s/%s", r->dir, e->d_name);
    @autoreleasepool {
      MTLBinaryArchiveDescriptor *desc = [[MTLBinaryArchiveDescriptor alloc] init];
      NSError *err = nil;
      id<MTLBinaryArchive> a;
      desc.url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:path]];
      a = [r->dev newBinaryArchiveWithDescriptor:desc error:&err];
      [desc release];
      if (a && !err) {
        [list addObject:a];
        if (!stat(path, &st)) r->bytes += (unsigned long long)st.st_size;
      } else if (!r->same) {
        unlink(path);
        (*dropped)++;
      }
      [a release];
    }
  }
  closedir(d);
  return list;
}

int silverspot_pso_rebuild(const char *dir, struct silverspot_pso_status *st) {
  struct ssm_rebuild r;
  char path[1100];
  struct stat sb;
  uint8_t *buf = NULL;
  ssize_t got;
  unsigned workers, dropped = 0;
  long room = 0;
  uint64_t t0 = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
  const char *env = getenv("MADEIRA_PSO_ARCHIVE_MB");
  int fd;
  if (!dir || !*dir || !st || strlen(dir) > 1000) return -1;
  if (wmtr_enabled()) return -5;
  snprintf(path, sizeof path, "%s/manifest.ssm", dir);
  if ((fd = open(path, O_RDONLY | O_CLOEXEC)) < 0) return -1;
  if (fstat(fd, &sb) || sb.st_size <= (off_t)SSM_HEADER_BYTES || sb.st_size > (64ll << 20) || !(buf = malloc((size_t)sb.st_size))) {
    close(fd);
    return -1;
  }
  got = pread(fd, buf, (size_t)sb.st_size, 0);
  close(fd);
  if (got != (ssize_t)sb.st_size || !ssm_header_ok(buf, (size_t)got, ssm_layout_now())) { free(buf); return -2; }
  memset(&r, 0, sizeof r);
  r.dir = dir;
  r.st = st;
  {
    size_t off = SSM_HEADER_BYTES, next;
    const uint8_t *pl;
    uint32_t len;
    while ((next = ssm_next(buf, (size_t)got, off, &pl, &len, NULL))) {
      if (r.count == room) {
        long grow = room ? room * 2 : 1024;
        const uint8_t **a = realloc(r.pl, (size_t)grow * sizeof *a);
        uint32_t *b;
        if (a) r.pl = a;
        b = a ? realloc(r.len, (size_t)grow * sizeof *b) : NULL;
        if (!a || !b) break;
        r.len = b;
        room = grow;
      }
      r.pl[r.count] = pl;
      r.len[r.count++] = len;
      off = next;
    }
  }
  st->total = r.count;
  st->done = st->built = st->found = st->failed = st->skipped = 0;
  if (!r.count || !(r.dev = MTLCreateSystemDefaultDevice())) {
    free(r.pl); free(r.len); free(buf);
    return r.count ? -3 : 0;
  }
  r.same = atomic_load_explicit(&madeira_arch_named, memory_order_acquire) == 2 && !strcmp(madeira_arch_dir, dir);
  r.cap = (env && atoi(env) > 0 ? (unsigned long long)atoi(env) : 1024ull) << 20;
  r.libs = [[NSMutableDictionary alloc] init];
  r.saved = [[NSMutableArray alloc] init];
  r.chunks = ssm_rebuild_chunks(&r, &dropped);
  if (r.bytes >= r.cap) atomic_store_explicit(&r.full, 1, memory_order_relaxed);
  workers = st->workers < 1 ? 1 : st->workers > 4 ? 4 : (unsigned)st->workers;
  {
    dispatch_group_t g = dispatch_group_create();
    dispatch_queue_t q = dispatch_get_global_queue(QOS_CLASS_UTILITY, 0);
    struct ssm_rebuild *rp = &r;
    for (unsigned w = 0; w < workers; w++)
      dispatch_group_async(g, q, ^{ ssm_rebuild_worker(rp); });
    dispatch_group_wait(g, DISPATCH_TIME_FOREVER);
    dispatch_release(g);
  }
  if (r.same && r.saved.count) {   /* this run's pipeline archive is loaded from the folder: it gets the new chunks too */
    NSMutableArray *add = [[NSMutableArray alloc] init];
    for (NSString *p in r.saved) {
      NSError *e = nil;
      id<MTLBinaryArchive> a = madeira_arch_open_file([p fileSystemRepresentation], &e);
      if (a && !e) [add addObject:a];
      [a release];
    }
    os_unfair_lock_lock(&madeira_arch_lock);
    if (madeira_arch_list && add.count) {
      NSArray *old = madeira_arch_list;
      madeira_arch_list = [[old arrayByAddingObjectsFromArray:add] retain];
      [old release];
    }
    os_unfair_lock_unlock(&madeira_arch_lock);
    [add release];
  }
  fprintf(stderr, "[pso-manifest] rebuilt %s with %u thread(s): %lld pipelines in the manifest, %lld compiled into %u new "
                  "chunk(s), %lld already in the saved chunks, %lld failed, %lld skipped (their metallib or function is "
                  "missing)%s%s; %u unreadable chunk(s) deleted; %.1f s\n", dir, workers, (long long)st->total,
          (long long)st->built, r.new_chunks, (long long)st->found, (long long)st->failed, (long long)st->skipped,
          __atomic_load_n(&st->cancel, __ATOMIC_RELAXED) ? "; stopped" : "",
          atomic_load_explicit(&r.full, memory_order_relaxed) ? "; the folder is at MADEIRA_PSO_ARCHIVE_MB" : "", dropped,
          (double)(clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - t0) / 1e9);
  [r.chunks release];
  [r.libs release];
  [r.saved release];
  [r.dev release];
  free(r.pl);
  free(r.len);
  free(buf);
  return (int)st->built;
}

'''

PAIRS = r'''
/* Silverspot (2026-12-08): roadmap S4 (docs/silverspot/metal4-unspecialized.md). How many of a manifest's render pipelines
 * Metal 4 would compile once with their output state left open and specialize cheaply (ssm_pairs_count in the format above).
 * Read-only; the app's Prepare calls it after the rebuild when pso-pairs is not 0 (SilverspotPipelineRebuild.swift). The render
 * info's bytes that stay part of the pipeline then: everything but the colour attachments (formats, write masks, blending), the
 * depth and stencil formats (not part of a Metal 4 render pipeline), the function handles, the archive fields and padding.
 * Log tag: [pso-pairs]. */
struct silverspot_pso_pairs {
  int64_t render, pairs, compiles, other, bad;
};

static void ssm_pairs_keep(uint8_t *keep) {
  memset(keep, 0, sizeof(struct WMTRenderPipelineInfo));
#define SSM_KEEP(f) memset(keep + offsetof(struct WMTRenderPipelineInfo, f), 0xff, sizeof(((struct WMTRenderPipelineInfo *)0)->f))
  SSM_KEEP(alpha_to_coverage_enabled);
  SSM_KEEP(logic_operation_enabled);
  SSM_KEEP(logic_operation);
  SSM_KEEP(rasterization_enabled);
  SSM_KEEP(raster_sample_count);
  SSM_KEEP(immutable_vertex_buffers);
  SSM_KEEP(immutable_fragment_buffers);
  SSM_KEEP(input_primitive_topology);
  SSM_KEEP(tessellation_partition_mode);
  SSM_KEEP(max_tessellation_factor);
  SSM_KEEP(tessellation_output_winding_order);
  SSM_KEEP(tessellation_factor_step);
#undef SSM_KEEP
}

/* 0, or -1 no readable manifest, -2 a manifest of another winemetal layout, -4 out of memory. */
int silverspot_pso_count_pairs(const char *dir, struct silverspot_pso_pairs *out) {
  uint8_t keep[sizeof(struct WMTRenderPipelineInfo)];
  struct ssm_pairs s;
  char path[1100];
  struct stat sb;
  uint8_t *buf;
  ssize_t got;
  int fd, r;
  if (!dir || !*dir || !out || strlen(dir) > 1000) return -1;
  memset(out, 0, sizeof *out);
  snprintf(path, sizeof path, "%s/manifest.ssm", dir);
  if ((fd = open(path, O_RDONLY | O_CLOEXEC)) < 0) return -1;
  if (fstat(fd, &sb) || sb.st_size <= (off_t)SSM_HEADER_BYTES || sb.st_size > (64ll << 20) || !(buf = malloc((size_t)sb.st_size))) {
    close(fd);
    return -1;
  }
  got = pread(fd, buf, (size_t)sb.st_size, 0);
  close(fd);
  if (got != (ssize_t)sb.st_size || !ssm_header_ok(buf, (size_t)got, ssm_layout_now())) { free(buf); return -2; }
  ssm_pairs_keep(keep);
  r = ssm_pairs_count(buf, (size_t)got, keep, (uint32_t)sizeof keep, &s);
  free(buf);
  if (r < 0) return -4;
  out->render = s.render;
  out->pairs = s.pairs;
  out->compiles = s.compiles;
  out->other = s.other;
  out->bad = s.bad;
  fprintf(stderr, "[pso-pairs] %s: %ld render pipelines over %ld shader pairs; %ld to compile with the output state left open, "
                  "the other %ld (%ld.%ld %%) only specialized (S8 is worth building at 30 %%); %ld compute, %ld unreadable\n",
          dir, s.render, s.pairs, s.compiles, s.render - s.compiles, ssm_pairs_permille(&s) / 10, ssm_pairs_permille(&s) % 10, s.other,
          s.bad);
  return 0;
}

'''


LIB_ANCHOR = "static NTSTATUS\n_MTLDevice_newLibrary(void *obj) {\n"
HOOKS = [
    # (what, old, new, count)
    ("newLibraryWithData",
     "  params->ret_library = (obj_handle_t)[device newLibraryWithData:(dispatch_data_t)params->data error:&err];\n"
     "  params->ret_error = (obj_handle_t)err;\n",
     "  params->ret_library = (obj_handle_t)[device newLibraryWithData:(dispatch_data_t)params->data error:&err];\n"
     "  params->ret_error = (obj_handle_t)err;\n"
     "  ssm_note_library((id)params->ret_library, (dispatch_data_t)params->data);   /* Silverspot S6: pipeline manifest */\n", 1),
    ("newFunctionWithName",
     "  params->ret = (obj_handle_t)[library newFunctionWithName:name];\n  [name release];\n",
     "  params->ret = (obj_handle_t)[library newFunctionWithName:name];\n"
     "  ssm_note_function((id)params->ret, library, (const char *)params->arg, NULL, 0);   /* Silverspot S6 */\n"
     "  [name release];\n", 1),
    ("newFunctionWithName:constantValues:",
     "  params->ret = (obj_handle_t)[library newFunctionWithName:name constantValues:values error:&err];\n"
     "  params->ret_error = (obj_handle_t)err;\n",
     "  params->ret = (obj_handle_t)[library newFunctionWithName:name constantValues:values error:&err];\n"
     "  params->ret_error = (obj_handle_t)err;\n"
     "  ssm_note_function((id)params->ret, library, (const char *)params->name.ptr, constants, params->num_constants);   /* Silverspot S6 */\n", 1),
    ("the builders' capture point",
     "\n  if (info->num_binary_archives_for_lookup && info->binary_archives_for_lookup.ptr)\n    descriptor.binaryArchives = ",
     "\n  if (ssm_capture(descriptor)) { [descriptor release]; return STATUS_SUCCESS; }   /* Silverspot S6: the rebuild takes it */\n"
     "  if (info->num_binary_archives_for_lookup && info->binary_archives_for_lookup.ptr)\n    descriptor.binaryArchives = ", 3),
    ("madeira_arch_name (named already)",
     "    return !strcmp(madeira_arch_dir, dir);   /* named already: the same directory is fine */\n",
     "  {   /* named already: the same directory is fine */\n"
     "    int same = !strcmp(madeira_arch_dir, dir);\n"
     "    ssm_named(dir, same);   /* Silverspot S6 */\n"
     "    return same;\n"
     "  }\n", 1),
    ("madeira_arch_name (named now)",
     "  mkdir(madeira_arch_dir, 0755);\n  atomic_store_explicit(&madeira_arch_named, 2, memory_order_release);\n  return 1;\n",
     "  mkdir(madeira_arch_dir, 0755);\n  atomic_store_explicit(&madeira_arch_named, 2, memory_order_release);\n"
     "  ssm_named(dir, 1);   /* Silverspot S6 */\n  return 1;\n", 1),
]
# The note at each builder's start, after its remote branch: (function, the line after which it goes, the note).
NOTES = [
    ("_MTLDevice_newComputePipelineState(void *obj) {\n",
     "  MTLComputePipelineDescriptor *descriptor = [[MTLComputePipelineDescriptor alloc] init];\n",
     "  ssm_note_compute(info);   /* Silverspot S6: pipeline manifest */\n"),
    ("_MTLDevice_newRenderPipelineState(void *obj) {\n",
     "  MTLRenderPipelineDescriptor *descriptor = [[MTLRenderPipelineDescriptor alloc] init];\n",
     "  ssm_note_render(info, NULL);   /* Silverspot S6: pipeline manifest */\n"),
    ("_MTLDevice_newRenderPipelineStateVD(void *obj) {\n",
     "  MTLRenderPipelineDescriptor *descriptor = [[MTLRenderPipelineDescriptor alloc] init];\n",
     "  ssm_note_render(info, vdi);   /* Silverspot S6: pipeline manifest */\n"),
]
CTL_ANCHOR = "static NTSTATUS _madeira_ctl(void *args) {\n"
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


def main():
    if not SRC.is_file():
        sys.exit(f"patch-winemetal-pso-manifest: {SRC} not found (run from the repository root)")
    text = SRC.read_text()
    if MARK in text:
        print("patch-winemetal-pso-manifest: already applied")
        return
    # Silverspot (2026-12-10): an older DXMT, from before the pipeline archive (the base BCD's patch checks start from,
    # tests/host/dxmt_base.py), has no archive for a manifest to live next to: nothing to patch. A tree that has the archive and
    # moved still fails by anchor below.
    if "madeira_arch_" not in text:
        print("patch-winemetal-pso-manifest: this winemetal_unix.c has no pipeline archive (an older DXMT): nothing to patch")
        return
    if not HEADER.is_file():
        sys.exit(f"patch-winemetal-pso-manifest: {HEADER} missing")
    for need in ("#include <os/lock.h>", "wmt_remote_client.h", "static int madeira_arch_name(const char *dir) {",
                 "static id<MTLBinaryArchive> madeira_arch_open_file(", "#define MADEIRA_ARCH_CHUNK"):
        if need not in text:
            fail(f"{need!r} not found")
    if text.count(LIB_ANCHOR) != 1:
        fail("_MTLDevice_newLibrary not found once")
    if text.index("#include <os/lock.h>") > text.index(LIB_ANCHOR):
        fail("os/lock.h is included after _MTLDevice_newLibrary")
    if text.count(CTL_ANCHOR) != 1:
        fail("_madeira_ctl not found once")
    for what, old, new, count in HOOKS:
        if text.count(old) != count:
            fail(f"the anchor for {what} was found {text.count(old)} times, not {count}")
        text = text.replace(old, new)
    for fn, after, note in NOTES:
        sig = "static NTSTATUS\n" + fn
        if text.count(sig) != 1:
            fail(f"{fn.strip()} not found once")
        start = text.index(sig)
        end = text.index("\n}\n", start)
        at = text.find(after, start, end)
        if at < 0:
            fail(f"{after.strip()!r} not found in {fn.strip()}")
        if text.find("wmtr_enabled()", start, at) < 0:
            fail(f"{fn.strip()} has no remote branch before its descriptor (the note would run in remote mode)")
        at += len(after)
        text = text[:at] + note + text[at:]
    header = HEADER.read_text()
    body = header[header.index("#ifndef SILVERSPOT_PSO_MANIFEST_H"):]
    text = text.replace(LIB_ANCHOR, RECORDER.replace("@@HEADER@@", body) + LIB_ANCHOR, 1)
    at = before_ctl(text, CTL_ANCHOR)
    text = text.replace(at, REBUILD + PAIRS + at, 1)
    SRC.write_text(text)
    print("patch-winemetal-pso-manifest: pipeline manifest and rebuild patched in")


if __name__ == "__main__":
    main()
