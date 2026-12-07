// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-07): runs the shader scavenger's glue on this host with a stand-in airconv
// (tests/host/check-silverspot-shader-scavenge.py). The check stages winemetal_unix.c as a stub holding only the patch's anchors,
// runs tools/patch-winemetal-shader-scavenge.py on it and compiles it with this file and glue_shim.h.
//   glue_test <folder> <database>[,<database>...] <metal version> <state file>
// The stand-in "converts" a program into the text "AIR <function name>" followed by the compile arguments it was given, so the
// check can read back from the databases which variant was made with which arguments.
#include "glue_shim.h"

#ifndef SSX_TEST_NO_LZMA
#include <lzma.h>
#endif
#include <zlib.h>

struct silverspot_shader_codecs;
struct silverspot_shader_status;
int silverspot_shader_scavenge(const char *folder, const char *databases, uint32_t metal_version, const char *state_path,
                               const struct silverspot_shader_codecs *codecs, struct silverspot_shader_status *st);

static int initialized, compiled;

int SM50Initialize(const void *p, size_t n, sm50_shader_t *out, struct MTL_SHADER_REFLECTION *refl, sm50_error_t *err) {
  if (n < 32 || memcmp(p, "DXBC", 4)) {
    *err = strdup("not DXBC");
    return 1;
  }
  memset(refl, 0, sizeof *refl);
  *out = malloc(1);
  initialized++;
  return 0;
}

void SM50Destroy(sm50_shader_t s) { free(s); }
void SM50FreeError(sm50_error_t e) { free(e); }

int SM50Compile(sm50_shader_t s, struct SM50_SHADER_COMPILATION_ARGUMENT_DATA *args, const char *name, sm50_bitcode_t *bc,
                sm50_error_t *err) {
  char buf[512];
  int n = snprintf(buf, sizeof buf, "AIR %s", name);
  (void)s;
  (void)err;
  for (struct SM50_SHADER_COMPILATION_ARGUMENT_DATA *a = args; a; a = (struct SM50_SHADER_COMPILATION_ARGUMENT_DATA *)a->next) {
    if (a->type == SM50_SHADER_COMMON) {
      n += snprintf(buf + n, sizeof buf - n, " common metal=%u", (unsigned)((struct SM50_SHADER_COMMON_DATA *)a)->metal_version);
    } else if (a->type == SM50_SHADER_PSO_PIXEL_SHADER) {
      struct SM50_SHADER_PSO_PIXEL_SHADER_DATA *d = (struct SM50_SHADER_PSO_PIXEL_SHADER_DATA *)a;
      n += snprintf(buf + n, sizeof buf - n, " ps mask=%x unorm=%x dual=%d nodepth=%d", d->sample_mask, d->unorm_output_reg_mask,
                    d->dual_source_blending, d->disable_depth_output);
    } else if (a->type == SM50_SHADER_GS_PASS_THROUGH) {
      struct SM50_SHADER_GS_PASS_THROUGH_DATA *d = (struct SM50_SHADER_GS_PASS_THROUGH_DATA *)a;
      n += snprintf(buf + n, sizeof buf - n, " gs data=%u rasterization-disabled=%d", d->DataEncoded, d->RasterizationDisabled);
    } else {
      n += snprintf(buf + n, sizeof buf - n, " type=%u", (unsigned)a->type);
    }
  }
  *bc = strdup(buf);
  compiled++;
  return 0;
}

void SM50GetCompiledBitcode(sm50_bitcode_t bc, struct SM50_COMPILED_BITCODE *out) {
  out->Data = bc;
  out->Size = strlen((const char *)bc);
}

void SM50DestroyBitcode(sm50_bitcode_t bc) { free(bc); }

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

/* The same layout as the glue's (and the app's bridging header). */
struct codecs { long (*zlib)(const uint8_t *, size_t, uint8_t *, size_t); long (*lzma)(const uint8_t *, size_t, uint8_t *, size_t); };
struct status {
  int64_t files_total, files_done, bytes_total, bytes_done;
  int64_t found, converted, cached, failed, skipped, other;
  int32_t cancel, workers;
};

int main(int argc, char **argv) {
  struct codecs c = {zlib_codec, lzma_codec};
  struct status st;
  char dbs[4096];
  int ret;
  if (argc != 5) {
    fprintf(stderr, "usage: glue_test folder db[,db...] metal state\n");
    return 2;
  }
  snprintf(dbs, sizeof dbs, "%s", argv[2]);
  for (char *p = dbs; *p; p++)
    if (*p == ',') *p = '\n';
  memset(&st, 0, sizeof st);
  st.workers = 3;
  ret = silverspot_shader_scavenge(argv[1], dbs, (uint32_t)atoi(argv[3]), argv[4], (const struct silverspot_shader_codecs *)&c,
                                   (struct silverspot_shader_status *)&st);
  printf("ret=%d files_total=%lld files_done=%lld bytes_total=%lld bytes_done=%lld found=%lld converted=%lld cached=%lld "
         "failed=%lld skipped=%lld other=%lld initialized=%d compiled=%d\n",
         ret, (long long)st.files_total, (long long)st.files_done, (long long)st.bytes_total, (long long)st.bytes_done,
         (long long)st.found, (long long)st.converted, (long long)st.cached, (long long)st.failed, (long long)st.skipped,
         (long long)st.other, initialized, compiled);
  return 0;
}
