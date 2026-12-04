#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-04): DLSS Super Resolution on MetalFX (brief G1): the hooks, the two halves' shared layout, the NGX entry points,
# the build-time patch and the app's switch.
import pathlib, re, subprocess, sys, tempfile

R = pathlib.Path(__file__).resolve().parents[2]
fail = []
def need(cond, what):
    if not cond: fail.append(what)

c = (R / "madeira-d3d12/src/pe/madeira_d3d12.c").read_text()
need("    MC_TSCALE,      /* Silverspot" in c, "madeira_d3d12.c: MC_TSCALE in enum mad_ck")
need("} tscale;   /* Silverspot: MC_TSCALE */" in c, "madeira_d3d12.c: u.tscale in struct mad_cmd")
need("case MC_TSCALE: return c->u.tscale.color == r" in c, "madeira_d3d12.c: mad_cmd_names knows MC_TSCALE")
need("case MC_TSCALE: ss_exec_tscale(&e, c); break;" in c, "madeira_d3d12.c: the replay runs MC_TSCALE")
inc_exec = c.find('#include "silverspot_ngx_exec.inc"'); res = c.find("static void exec_resolve(struct mad_exec *e"); rep = c.find("case MC_TSCALE: ss_exec_tscale")
need(0 < res < inc_exec < rep, "madeira_d3d12.c: silverspot_ngx_exec.inc after exec_resolve and before the replay")
inc_export = c.find('#include "silverspot_ngx_export.inc"'); vt = c.find("#define g_list_vtbl (g_list_vtbl8.v7)")
need(0 < vt < inc_export, "madeira_d3d12.c: silverspot_ngx_export.inc after g_list_vtbl")
need(re.search(r"^\s+MadeiraD3D12TemporalScale\s*$", (R / "madeira-d3d12/src/pe/d3d12.def").read_text(), re.M), "d3d12.def exports MadeiraD3D12TemporalScale")

def fields(text, start):
    body = text[text.index(start):]
    body = body[body.index("{") + 1: body.index("};")]
    body = re.sub(r"/\*.*?\*/|//[^\n]*", "", body, flags=re.S)
    out = []
    for decl in body.split(";"):
        decl = decl.strip()
        if not decl: continue
        m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*(.*)", decl)
        typ, names = m.group(1), m.group(2)
        for n in names.split(","):
            n = n.strip()
            out.append((typ + ("*" if n.startswith("*") else ""), n.lstrip("* ")))
    return out
exp = (R / "madeira-d3d12/src/pe/silverspot_ngx_export.inc").read_text()
cpp = (R / "build/silverspot-nvngx/nvngx_d3d12.cpp").read_text()
a, b = fields(exp, "struct ss_tscale_desc {"), fields(cpp, "struct SsTemporalScaleDesc {")
need([t for t, _ in a] == [t for t, _ in b] and len(a) == 16, f"ss_tscale_desc and SsTemporalScaleDesc differ: {a} / {b}")

for name in ["Init", "Init_Ext", "Init_ProjectID", "Init_with_ProjectID", "Shutdown", "Shutdown1", "GetScratchBufferSize",
             "GetCapabilityParameters", "GetParameters", "AllocateParameters", "DestroyParameters", "GetFeatureRequirements",
             "CreateFeature", "EvaluateFeature", "ReleaseFeature"]:
    need(re.search(r"NVNGX_API NVNGX_RESULT\s+NVSDK_NGX_D3D12_" + name + r"\(", cpp), f"nvngx_d3d12.cpp: NVSDK_NGX_D3D12_{name}")
need('GetProcAddress(d3d12, "MadeiraD3D12TemporalScale")' in cpp, "nvngx_d3d12.cpp finds MadeiraD3D12TemporalScale by name")
need("NVNGX_DLSS_FLAG_MV_LOWRES" in cpp, "nvngx_d3d12.cpp refuses display-size motion vectors")

src = R / "dxmt/src/nvngx/nvngx.cpp"
if src.exists():
    with tempfile.TemporaryDirectory() as d:
        t = pathlib.Path(d) / "nvngx.cpp"; t.write_text(src.read_text())
        r = subprocess.run([sys.executable, str(R / "tools/patch-dxmt-nvngx.py"), str(t)], capture_output=True, text=True)
        need(r.returncode == 0, "tools/patch-dxmt-nvngx.py applies to dxmt/src/nvngx/nvngx.cpp: " + r.stdout + r.stderr)
        if r.returncode == 0:
            p = t.read_text()
            need("SILVERSPOT_DLSS_MAX_SCALE" in p and "IMPLEMENT_ME\n  return NVNGX_RESULT_FAIL;\n}\n\nNVNGX_API NVNGX_RESULT\nNVSDK_NGX_D3D11_ReleaseFeature" not in p,
                 "patched nvngx.cpp: scale clamp, no abort in GetScratchBufferSize")
else:
    print("check-silverspot-dlss: dxmt not checked out; patch not tried")

sw = (R / "app/Madeira/SilverspotDLSS.swift").read_text()
need('static let key = "dlss-metalfx"' in sw, "SilverspotDLSS key")
need('setenv("DXMT_ENABLE_NVEXT", "1", 1)' in sw and "SILVERSPOT_DLSS_MAX_SCALE" in sw, "SilverspotDLSS sets the NVIDIA switch and the scale")
need('GameProfile(windowsPath: path).set(key, "0")' in sw and "wine_crash_exit_status" in sw, "SilverspotDLSS turns itself off after a crash")
need('[("metalfx-upscale", "fit")]' in sw, "SilverspotDLSS falls back to MetalFX spatial")
need("out += SilverspotDLSS.linesAtStart()" in (R / "app/Madeira/SilverspotDefaults.swift").read_text(), "SilverspotDefaults calls SilverspotDLSS")
need("SilverspotDLSS.sessionEnded()" in (R / "app/Madeira/Library.swift").read_text(), "Library.finish calls SilverspotDLSS.sessionEnded")
need(re.search(r'ConfigOption\(key: "dlss-metalfx", .*kind: \.bool, defaultValue: "0"', (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()),
     "catalog: dlss-metalfx, bool, default 0")
wf = (R / ".github/workflows/build-ipa.yml").read_text()
need("run: bash tools/build-dxmt-nvngx.sh" in wf, "build-ipa.yml builds _nvngx.dll")
need("SilverspotDLSS.swift" in (R / "app/Madeira.xcodeproj/project.pbxproj").read_text(), "SilverspotDLSS.swift in the Xcode project")

if fail:
    print("check-silverspot-dlss: FAIL"); [print("  -", f) for f in fail]; sys.exit(1)
print("check-silverspot-dlss: ok")
