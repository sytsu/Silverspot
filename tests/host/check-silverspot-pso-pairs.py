#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): roadmap S4, the shared-shader count (docs/silverspot/metal4-unspecialized.md).
"""1. ssm_pairs_count (build/silverspot-pso/SilverspotPsoManifest.h) under ASan and UBSan (tests/host/pso/pairs_test.c): one shader
pair in several output states is one compile, kept state and vertex descriptors are not left open, constants are part of a
function, compute and other-size records are counted apart, a damaged record ends the count, any bytes stay in bounds.
2. tools/patch-winemetal-pso-manifest.py on a copy of winemetal_unix.c: silverspot_pso_count_pairs is there once, after the
rebuild and before _madeira_ctl, read-only (no write, unlink or Metal call). Its C, cut out of the patched file, is compiled here
against the real winemetal.h and run on a manifest of real WMTRenderPipelineInfo records: colour formats, write masks, blending and
depth/stencil formats are left open, the sample count is not, the function handles never count.
3. The app: the bridging header matches the patch's struct, Prepare logs the count after the rebuild, the switch reads pso-pairs,
the gate is 30 %, the catalog lists it, the workflow runs this check.
SKIP for part 2 without the dxmt sources or a C compiler."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

R = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = R / "tools/patch-winemetal-pso-manifest.py"
REL = "dxmt/src/winemetal/unix/winemetal_unix.c"
FN = "int silverspot_pso_count_pairs(const char *dir, struct silverspot_pso_pairs *out) {"
STRUCT = "struct silverspot_pso_pairs {\n  int64_t render, pairs, compiles, other, bad;\n};"
ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        ok = False
        if detail:
            print("     " + str(detail)[:2000])
    return cond


cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
FLAGS = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]

# ---- 1. the count ---------------------------------------------------------------------------------------------------------------
if not cc:
    print("SKIP: no C compiler")
else:
    with tempfile.TemporaryDirectory() as tmp:
        exe = pathlib.Path(tmp) / "pairs"
        b = subprocess.run([cc, *FLAGS, "-Wshadow", str(R / "tests/host/pso/pairs_test.c"), "-o", str(exe)], capture_output=True, text=True)
        if check("the count's test builds with -Wall -Wextra -Wshadow -Werror and the sanitizers", b.returncode == 0, b.stderr):
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
            print("\n".join("     " + l for l in r.stdout.splitlines()))
            check("the count's test passes under ASan and UBSan",
                  r.returncode == 0 and "FAIL" not in r.stdout and r.stdout.count("ok   ") >= 12, r.stderr[-2000:])

header = (R / "build/silverspot-pso/SilverspotPsoManifest.h").read_text()
s4 = header[header.index("roadmap S4"):header.index("the index of manifests")]
check("the count only reads (no allocation but its two sets, no write)", "malloc" not in s4 and "write(" not in s4
      and s4.count("ssm_set_add(") == 2 and s4.count("ssm_set_free(") == 2)

# ---- 2. the patch -------------------------------------------------------------------------------------------------------------
DRIVER = r'''
#define DXMT_NATIVE 1
#define _DARWIN_C_SOURCE 1
#define _GNU_SOURCE 1
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
#include "winemetal.h"
#include "SilverspotPsoManifest.h"
#ifndef O_CLOEXEC
#define O_CLOEXEC 0
#endif
static uint32_t ssm_layout_now(void) {
  return ssm_layout((uint32_t)sizeof(struct WMTComputePipelineInfo), (uint32_t)sizeof(struct WMTRenderPipelineInfo),
                    (uint32_t)sizeof(struct WMTVertexDescriptorInfo), (uint32_t)sizeof(struct WMTMeshRenderPipelineInfo));
}
@@PAIRS@@
static size_t put(uint8_t *file, size_t n, const struct WMTRenderPipelineInfo *info, const char *vs) {
  uint8_t f0[256], f1[256], pay[2048];
  const uint8_t *fb[3] = {f0, f1, NULL};
  uint32_t fl[3] = {0, 0, 0};
  struct ssm_buf a = {f0, 0, sizeof f0, 0}, c = {f1, 0, sizeof f1, 0}, b = {pay, 0, sizeof pay, 0};
  ssm_func_begin(&a, 11, vs, 0);
  ssm_func_begin(&c, 12, "ps_main", 0);
  fl[0] = (uint32_t)a.n;
  fl[1] = (uint32_t)c.n;
  ssm_payload(&b, SSM_RENDER, info, (uint32_t)sizeof *info, NULL, 0, fb, fl);
  return n + ssm_record(file + n, pay, (uint32_t)b.n, NULL);
}
int main(int argc, char **argv) {
  static uint8_t file[65536];
  struct WMTRenderPipelineInfo base, v;
  struct silverspot_pso_pairs o;
  char path[1100];
  size_t n;
  FILE *f;
  int r;
  if (argc < 2) return 2;
  memset(&base, 0, sizeof base);
  base.colors[0].pixel_format = WMTPixelFormatRGBA8Unorm;
  base.colors[0].write_mask = 15;
  base.depth_pixel_format = WMTPixelFormatDepth32Float;
  base.rasterization_enabled = 1;
  base.raster_sample_count = 1;
  ssm_header(file, ssm_layout_now());
  n = SSM_HEADER_BYTES;
  n = put(file, n, &base, "vs_main");
  v = base; v.colors[0].pixel_format = WMTPixelFormatBGRA8Unorm; n = put(file, n, &v, "vs_main");
  v = base; v.colors[0].write_mask = 0; v.colors[1].pixel_format = WMTPixelFormatRGBA16Float; n = put(file, n, &v, "vs_main");
  v = base; v.colors[0].blending_enabled = 1; v.colors[0].src_rgb_blend_factor = WMTBlendFactorSourceAlpha; n = put(file, n, &v, "vs_main");
  v = base; v.depth_pixel_format = WMTPixelFormatDepth16Unorm; v.stencil_pixel_format = WMTPixelFormatStencil8; n = put(file, n, &v, "vs_main");
  v = base; v.vertex_function = 99; v.fragment_function = 98; v.padding[0] = 7; n = put(file, n, &v, "vs_main");
  v = base; v.raster_sample_count = 4; n = put(file, n, &v, "vs_main");
  v = base; v.input_primitive_topology = WMTPrimitiveTopologyClassLine; n = put(file, n, &v, "vs_main");
  n = put(file, n, &base, "vs_other");
  snprintf(path, sizeof path, "%s/manifest.ssm", argv[1]);
  if (!(f = fopen(path, "wb")) || fwrite(file, 1, n, f) != n) return 3;
  fclose(f);
  r = silverspot_pso_count_pairs(argv[1], &o);
  printf("result %d %lld %lld %lld %lld %lld\n", r, (long long)o.render, (long long)o.pairs, (long long)o.compiles,
         (long long)o.other, (long long)o.bad);
  file[8] ^= 1;   /* another layout */
  if (!(f = fopen(path, "wb")) || fwrite(file, 1, n, f) != n) return 3;
  fclose(f);
  printf("layout %d\n", silverspot_pso_count_pairs(argv[1], &o));
  printf("missing %d\n", silverspot_pso_count_pairs("/nonexistent-silverspot", &o));
  return 0;
}
'''

src = pathlib.Path(os.environ.get("DXMT_SRC_DIR", R / "dxmt")) / "src"
patch = SCRIPT.read_text()
if not (src / "winemetal/unix/winemetal_unix.c").is_file():
    print(f"SKIP: no dxmt sources at {src}")
else:
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        f = t / REL
        # The patch's anchors come from the workflow's chain: apply the patches before it on a copy, as the S6 check does.
        wf = (R / ".github/workflows/build-ipa.yml").read_text()
        shutil.copytree(src, t / "dxmt/src")
        (t / "build").mkdir()
        shutil.copy(R / "build/madeira_cfg.h", t / "build/madeira_cfg.h")
        shutil.copytree(R / "research/remote-metal", t / "research/remote-metal")
        before = re.findall(r"python3 (tools/patch-(?:dxmt|airconv|winemetal)-[\w.-]+\.py)", wf)
        before = before[:before.index("tools/patch-winemetal-pso-manifest.py")] if "tools/patch-winemetal-pso-manifest.py" in before else []
        problems = []
        for s in before:
            if s.endswith("patch-dxmt-metal-atomics.py"):
                continue
            p = subprocess.run([sys.executable, str(R / s)], cwd=t, capture_output=True, text=True)
            if p.returncode:
                problems.append(f"{s}: {(p.stdout + p.stderr).strip()[:300]}")
        check("the workflow's chain before the manifest patch applies on the copy", not problems, problems)
        p = subprocess.run([sys.executable, str(SCRIPT)], cwd=t, capture_output=True, text=True)
        after = f.read_text()
        check("the manifest patch applies", p.returncode == 0, p.stdout + p.stderr)
        check("silverspot_pso_count_pairs is there once, after the rebuild, before _madeira_ctl",
              after.count(FN) == 1 and after.index("int silverspot_pso_rebuild(") < after.index(FN)
              < after.index("static NTSTATUS _madeira_ctl(void *args) {"))
        i = after.index("/* Silverspot (2026-12-08): roadmap S4")
        block = after[i:after.index("\n}\n", after.index(FN)) + 3]
        body = block[block.index(FN):]
        check("it only reads the manifest (no write, unlink, Metal or remote call)",
              all(w not in block for w in ("write(", "unlink(", "MTL", "wmtr_", "ftruncate", "O_WRONLY", "O_RDWR"))
              and "O_RDONLY" in body)
        check("it refuses another layout and a missing manifest", "return -2;" in body and "return -1;" in body
              and "ssm_header_ok(buf, (size_t)got, ssm_layout_now())" in body)
        keep = re.findall(r"SSM_KEEP\((\w+)\);", block)
        left_open = {"colors", "depth_pixel_format", "stencil_pixel_format", "vertex_function", "fragment_function",
                     "binary_archive_for_serialization", "binary_archives_for_lookup", "num_binary_archives_for_lookup",
                     "fail_on_binary_archive_miss", "padding"}
        h = (src / "winemetal/winemetal.h").read_text()
        m = re.search(r"struct WMTRenderPipelineInfo \{\n(.*?)\n\};", h, re.S)
        fields = re.findall(r"(\w+)(?:\[\d+\])?;", m.group(1)) if m else []
        check("every field of WMTRenderPipelineInfo is either kept or named as left open (a new field must be decided)",
              fields and set(fields) == set(keep) | left_open and not set(keep) & left_open,
              f"unplaced: {sorted(set(fields) - set(keep) - left_open)}; both: {sorted(set(keep) & left_open)}")
        if cc:
            d = t / "drv"
            d.mkdir()
            (d / "drv.c").write_text(DRIVER.replace("@@PAIRS@@", block))
            b = subprocess.run([cc, *FLAGS, "-Wno-unused-function", f"-I{src / 'winemetal'}", f"-I{R / 'build/silverspot-pso'}",
                                str(d / "drv.c"), "-o", str(d / "drv")], capture_output=True, text=True)
            if check("its C compiles against the real winemetal.h with -Werror and the sanitizers", b.returncode == 0, b.stderr[-3000:]):
                (t / "m").mkdir()
                r = subprocess.run([str(d / "drv"), str(t / "m")], capture_output=True, text=True, timeout=60)
                out = r.stdout
                check("a manifest of real records: 9 render pipelines, 2 shader pairs, 4 to compile",
                      r.returncode == 0 and "result 0 9 2 4 0 0" in out, out + r.stderr[-1500:])
                check("the [pso-pairs] line names the share and the gate", "[pso-pairs]" in r.stderr and "55.5 %" in r.stderr
                      and "30 %" in r.stderr, r.stderr[-800:])
                check("another layout is refused (-2), a missing manifest too (-1)", "layout -2" in out and "missing -1" in out, out)
        else:
            print("SKIP: no C compiler for the patch's count")

# ---- 3. the app ---------------------------------------------------------------------------------------------------------------
bridge = (R / "app/Madeira/Madeira-Bridging-Header.h").read_text()
check("the bridging header declares the count with the patch's struct",
      STRUCT in patch and "struct silverspot_pso_pairs { int64_t render, pairs, compiles, other, bad; };" in bridge
      and "int silverspot_pso_count_pairs(const char *dir, struct silverspot_pso_pairs *out);" in bridge)
reb = (R / "app/Madeira/SilverspotPipelineRebuild.swift").read_text()
check("the switch: pso-pairs = 0 turns it off, anything else counts", 'MadeiraConfig.get("pso-pairs") != "0"' in reb)
check("the rebuild's worker counts each folder after it, unless stopped",
      "if countsPairs, st.pointee.cancel == 0, let found = Pairs.count(dir)" in reb
      and reb.index("silverspot_pso_rebuild($0, st)") < reb.index("Pairs.count(dir)"))
check("the gate is 30 % over at least 200 render pipelines",
      "static let goPermille: Int64 = 300" in reb and "static let enough: Int64 = 200" in reb
      and "render > 0 ? (render - compiles) * 1000 / render : 0" in reb)
prep = (R / "app/Madeira/SilverspotPrepare.swift").read_text()
check("Prepare logs the count after the rebuild's summary",
      'if let pairs = outcome.pairs { self.log("\\(title): shared shaders (roadmap S4): " + pairs.summary) }' in prep
      and prep.index(': pipelines: " + outcome.summary') < prep.index("shared shaders (roadmap S4)"))
cat = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check("the catalog lists pso-pairs", 'ConfigOption(key: "pso-pairs"' in cat)
check("the workflow runs this check", re.search(r"^\s*(?:run: )?python3 tests/host/check-silverspot-pso-pairs\.py\s*$",
                                                (R / ".github/workflows/build-ipa.yml").read_text(), re.M) is not None)
doc = (R / "docs/silverspot/metal4-unspecialized.md").read_text()
check("the doc says what is built and what waits for a device", "pso-pairs" in doc and "S8" in doc and "Honest limits" in doc)

print("PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
