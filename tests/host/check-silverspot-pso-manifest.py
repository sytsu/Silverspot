#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-07): the pipeline manifest and its rebuild (roadmap S6; docs/silverspot/pipeline-manifest.md).
"""1. The manifest's format (build/silverspot-pso/SilverspotPsoManifest.h) under ASan and UBSan: records of every kind read back field
by field, a record cut or damaged anywhere ends the good part before it, 200000 changed payloads are read within their bytes, the
hash set and the index line.
2. tools/patch-winemetal-pso-manifest.py on a copy of winemetal_unix.c after the workflow's chain: every hook once (the library,
both function kinds, the three builders' notes after their remote branch, their capture points after the functions are set and
before any archive is looked at, the archive's naming both ways), the format pasted in unchanged, idempotent, and a refusal that
leaves the file alone when an anchor moved. With the iPhone SDK (macOS CI) the patched file compiles for iOS arm64.
3. The app: the bridging header's status struct matches the patch's, Prepare runs the pipeline stage before the game and its Stop
reaches the rebuild, the defaults line, the catalog entry, the Xcode project, and the workflow step's place in the chain.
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
ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        ok = False
        if detail:
            print("     " + str(detail)[:2000])
    return cond


def body(text, start):
    i = text.index(start)
    return text[i:text.index("\n}\n", i)]


# ---- 1. the format -----------------------------------------------------------------------------------------------------------
cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: no C compiler for the format test")
else:
    with tempfile.TemporaryDirectory() as tmp:
        exe = pathlib.Path(tmp) / "mt"
        flags = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        b = subprocess.run([cc, *flags, str(R / "tests/host/pso/manifest_test.c"), "-o", str(exe)], capture_output=True, text=True)
        if check("the format test builds with -Wall -Wextra -Werror and the sanitizers", b.returncode == 0, b.stderr):
            r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
            print("\n".join("     " + l for l in r.stdout.splitlines()))
            check("the format test passes under ASan and UBSan",
                  r.returncode == 0 and "FAIL" not in r.stdout and r.stdout.count("ok   ") >= 25, r.stderr[-2000:])

# ---- 2. the patch -------------------------------------------------------------------------------------------------------------
src = pathlib.Path(os.environ.get("DXMT_SRC_DIR", R / "dxmt")) / "src"
wf = (R / ".github/workflows/build-ipa.yml").read_text()
scripts = re.findall(r"python3 (tools/patch-(?:dxmt|airconv|winemetal)-[\w.-]+\.py)", wf)
mine = "tools/patch-winemetal-pso-manifest.py"
check("the workflow runs the patch once", scripts.count(mine) == 1)
if mine in scripts:
    at = scripts.index(mine)
    check("after the pipeline cache warm-up, native shader cache, empty fragment and GPU trace patches",
          all(s in scripts[:at] for s in ("tools/patch-winemetal-pso-warm.py", "tools/patch-winemetal-sc-native.py",
                                          "tools/patch-winemetal-null-fragment.py", "tools/patch-winemetal-gpu-trace.py")))
    check("before the pipeline count (its wrappers stay outermost)", "tools/patch-winemetal-pipeline-count.py" in scripts[at + 1:])

if not (src / "winemetal/unix/winemetal_unix.c").is_file():
    print(f"SKIP: no dxmt sources at {src}")
else:
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        shutil.copytree(src, t / "dxmt/src")
        (t / "build").mkdir()
        shutil.copy(R / "build/madeira_cfg.h", t / "build/madeira_cfg.h")
        shutil.copytree(R / "research/remote-metal", t / "research/remote-metal")
        problems = []
        for s in scripts[:scripts.index(mine)] if mine in scripts else []:
            if s.endswith("patch-dxmt-metal-atomics.py"):
                continue   # it patches the repository's own dxmt, and only a shader
            p = subprocess.run([sys.executable, str(R / s)], cwd=t, capture_output=True, text=True)
            if p.returncode:
                problems.append(f"{s}: {(p.stdout + p.stderr).strip()[:300]}")
        check("the workflow's chain before the patch applies on the copy", not problems, problems)
        f = t / REL
        before = f.read_text()
        first = subprocess.run([sys.executable, str(SCRIPT)], cwd=t, capture_output=True, text=True)
        after = f.read_text()
        second = subprocess.run([sys.executable, str(SCRIPT)], cwd=t, capture_output=True, text=True)
        check("the patch applies", first.returncode == 0 and "patched in" in first.stdout, first.stdout + first.stderr)
        check("a second run changes nothing and says so", second.returncode == 0 and "already applied" in second.stdout
              and f.read_text() == after)
        # Silverspot (2026-12-11): BCD's tests/host/check-render-pass-traffic.py compiles the cut from its late-store helper to
        # _madeira_ctl as plain C; the first whole IPA build stopped there with the rebuild's Objective-C in that cut.
        rp, ctl = "/* madeira-bcd: late render-pass store actions (tools/patch-winemetal-rp-store.py).\n", "static NTSTATUS _madeira_ctl(void *args) {\n"
        if rp in after:
            cut = after[after.index(rp):after.index(ctl)]
            check("nothing of Silverspot's stands between BCD's late-store helper and _madeira_ctl; the rebuild and the pair count are before it",
                  "Silverspot" not in cut and "ssm_" not in cut
                  and after.index("int silverspot_pso_rebuild(") < after.index("int silverspot_pso_count_pairs(") < after.index(rp))
        else:
            check("BCD's late-store helper is in the chain before this patch (tools/patch-winemetal-rp-store.py)", False)
        bare = before.replace(rp, "/* (no late-store helper) */\n")
        f.write_text(bare)
        third = subprocess.run([sys.executable, str(SCRIPT)], cwd=t, capture_output=True, text=True)
        alone = f.read_text()
        check("without that helper the rebuild goes right in front of _madeira_ctl, as before",
              third.returncode == 0 and "patched in" in third.stdout and alone.index("int silverspot_pso_count_pairs(") < alone.index(ctl)
              and "Silverspot" in alone[alone.index("/* (no late-store helper) */"):alone.index(ctl)])
        f.write_text(after)
        header = (R / "build/silverspot-pso/SilverspotPsoManifest.h").read_text()
        check("the format is pasted in unchanged, once", after.count(header[header.index("#ifndef SILVERSPOT_PSO_MANIFEST_H"):]) == 1)
        counts = {
            "ssm_note_library((id)params->ret_library, (dispatch_data_t)params->data);": 1,
            "ssm_note_function((id)params->ret, library, (const char *)params->arg, NULL, 0);": 1,
            "ssm_note_function((id)params->ret, library, (const char *)params->name.ptr, constants, params->num_constants);": 1,
            "ssm_note_compute(info);": 1,
            "ssm_note_render(info, NULL);": 1,
            "ssm_note_render(info, vdi);": 1,
            "if (ssm_capture(descriptor)) { [descriptor release]; return STATUS_SUCCESS; }": 3,
            "ssm_named(dir, same);": 1,
            "ssm_named(dir, 1);": 1,
            "int silverspot_pso_rebuild(const char *dir, struct silverspot_pso_status *st) {": 1,
        }
        for hook, n in counts.items():
            check(f"{hook[:70]}... is there {n} time(s)", after.count(hook) == n, after.count(hook))
        for fn, note in (("_MTLDevice_newComputePipelineState(void *obj) {", "ssm_note_compute(info);"),
                         ("_MTLDevice_newRenderPipelineState(void *obj) {", "ssm_note_render(info, NULL);"),
                         ("_MTLDevice_newRenderPipelineStateVD(void *obj) {", "ssm_note_render(info, vdi);")):
            b = body(after, "static NTSTATUS\n" + fn)
            cap = b.find("if (ssm_capture(descriptor))")
            last_fn = max(b.find("descriptor.computeFunction ="), b.find("descriptor.fragmentFunction ="))
            check(f"{fn.split('(')[0]}: the note comes after the remote branch, the capture after the functions and before the archives",
                  0 <= b.find("wmtr_enabled()") < b.find(note) and 0 <= last_fn < cap < b.find("madeira_arch_lookup(") and
                  cap < b.find("descriptor.binaryArchives = [NSArray"))
        mesh = body(after, "static NTSTATUS\n_MTLDevice_newMeshRenderPipelineState(void *obj) {")
        check("mesh pipelines are left alone (on iOS they never use an archive)", "ssm_" not in mesh)
        named = body(after, "static int madeira_arch_name(const char *dir) {")
        check("the archive's naming tells the recorder both ways and keeps its answers",
              "ssm_named(dir, same);" in named and "return same;" in named and named.index("ssm_named(dir, 1);") < named.rindex("return 1;"))
        rebuild = body(after, "int silverspot_pso_rebuild(const char *dir, struct silverspot_pso_status *st) {")
        check("the rebuild refuses remote mode and another layout, runs one archive per worker on utility threads",
              "if (wmtr_enabled()) return -5;" in rebuild and "return -2;" in rebuild and "QOS_CLASS_UTILITY" in rebuild
              and "dispatch_group_wait(g, DISPATCH_TIME_FOREVER);" in rebuild)
        one = body(after, "static int ssm_rebuild_one(")
        check("each pipeline is captured, looked up in the readable chunks first, then added to the worker's archive",
              one.index("ssm_capture_to = &d;") < one.index("MTLPipelineOptionFailOnBinaryArchiveMiss")
              < one.index("addRenderPipelineFunctionsWithDescriptor") and "ssm_capture_to = NULL;" in one)
        worker = body(after, "static void ssm_rebuild_worker(struct ssm_rebuild *r) {")
        check("a worker saves a chunk every MADEIRA_ARCH_CHUNK pipelines and stops on cancel or a full folder",
              "if (n >= MADEIRA_ARCH_CHUNK)" in worker and "r->st->cancel" in worker and "r->full" in worker)
        rec = body(after, "static void ssm_note(unsigned kind,")
        check("a pipeline is written only for the session that named the folder, once",
              "!strcmp(owner, ssm_owner)" in rec and "ssm_set_add(&ssm_seen, h) == 1" in rec)
        # a moved anchor: refused, the file left as it was
        moved = t / "moved"
        (moved / pathlib.Path(REL).parent).mkdir(parents=True)
        text = before.replace("\n  if (info->num_binary_archives_for_lookup && info->binary_archives_for_lookup.ptr)\n    descriptor.binaryArchives = ",
                              "\n  if (info->num_binary_archives_for_lookup)\n    descriptor.binaryArchives = ", 1)
        (moved / REL).write_text(text)
        r = subprocess.run([sys.executable, str(SCRIPT)], cwd=moved, capture_output=True, text=True)
        check("a moved anchor is refused by name and the file is left alone",
              r.returncode != 0 and "capture point" in r.stderr and (moved / REL).read_text() == text, r.stdout + r.stderr)
        # iOS compile (macOS CI)
        if shutil.which("xcrun") and (R / "dxmt/include").is_dir():
            sdk = subprocess.run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], capture_output=True, text=True).stdout.strip()
            d = R / "dxmt"
            c = subprocess.run(["xcrun", "-sdk", "iphoneos", "clang", "-arch", "arm64", "-isysroot", sdk, "-miphoneos-version-min=18.0",
                                "-fblocks", "-O2", "-x", "objective-c", "-fsyntax-only", f"-I{d}/include", f"-I{d}/libs",
                                f"-I{t}/dxmt/src/winemetal", f"-I{d}/src/airconv", str(f)], capture_output=True, text=True)
            check("the patched winemetal_unix.c compiles for iOS arm64", c.returncode == 0,
                  "\n".join(l for l in c.stderr.splitlines() if "error" in l))
            check("no compiler warning names the new code",
                  not any("ssm_" in l or "silverspot_pso" in l for l in c.stderr.splitlines() if "warning" in l),
                  "\n".join(l for l in c.stderr.splitlines() if "warning" in l and "ssm_" in l))
        else:
            print("SKIP: no iPhone SDK (xcrun) for the iOS compile")

# ---- 3. the app ---------------------------------------------------------------------------------------------------------------
patch = SCRIPT.read_text()
bridge = (R / "app/Madeira/Madeira-Bridging-Header.h").read_text()
st = "struct silverspot_pso_status {\n  int64_t total, done, built, found, failed, skipped;\n  int32_t cancel, workers;\n};"
check("the bridging header declares the rebuild with the patch's status struct",
      st in patch and "struct silverspot_pso_status { int64_t total, done, built, found, failed, skipped; int32_t cancel, workers; };" in bridge
      and "int silverspot_pso_rebuild(const char *dir, struct silverspot_pso_status *status);" in bridge)
prep = (R / "app/Madeira/SilverspotPrepare.swift").read_text()
i = prep.index("    func start(_ game: BCDGame, title: String) {")
start = prep[i:prep.index("\n    }\n", i)]
# With S7 merged, the warm run comes after the shader stage: start -> pipelines -> afterPipelines (shaders) -> warmRun.
j = prep.index("    private func afterPipelines(_ game: BCDGame, title: String) {")
after = prep[j:prep.index("\n    }\n", j)]
k = prep.index("    private func rebuildPipelines(")
rebuild = prep[k:prep.index("\n    private func ", k + 1)]
check("Prepare runs the pipeline stage before the game starts",
      "if rebuildPipelines(game, title: title) { return }" in start and start.rstrip().endswith("afterPipelines(game, title: title)")
      and after.rstrip().endswith("warmRun(game, title: title)") and "self.afterPipelines(game, title: title)" in rebuild
      and "warmRun" not in rebuild)
check("Stop during the stage reaches the rebuild",
      "if SilverspotPipelineRebuild.running {" in prep and "SilverspotPipelineRebuild.cancel()" in prep)
check("after an update a prepared game whose pipelines all came back needs no warm run",
      "SilverspotRewarm.isMarked(game.id), outcome.complete, Self.preparedAt(game.id) != nil" in prep and "SilverspotRewarm.warmed(game.id)" in prep)
reb = (R / "app/Madeira/SilverspotPipelineRebuild.swift").read_text()
check("the switch: 1 on, 0 off, otherwise fast-starts (the default) or experimental-speed",
      'case "1"?: return true' in reb and 'case "0"?: return false' in reb and "default: return SilverspotTranslationCache.cachesByDefault" in reb)
check("the rebuild runs off the main thread and hands back on it",
      "DispatchQueue.global(qos: .utility).async" in reb and "silverspot_pso_rebuild($0, st)" in reb and "DispatchQueue.main.async" in reb)
check("the index is read for the game's own folder", "folders(in: text, gameFolder: installed.windowsInstallPath)" in reb)
check("the defaults file gets the engine's lines",
      "out += SilverspotPipelineRebuild.linesAtStart()" in (R / "app/Madeira/SilverspotDefaults.swift").read_text())
check("the background task shows the stage",
      "func pipelineProgress(done: Int64, total: Int64)" in (R / "app/Madeira/SilverspotPrepareTask.swift").read_text())
cat = (R / "app/Madeira/ConfigCatalog.generated.swift").read_text()
check("the catalog lists pso-manifest", 'ConfigOption(key: "pso-manifest"' in cat)
pbx = (R / "app/Madeira.xcodeproj/project.pbxproj").read_text()
check("the Xcode project builds SilverspotPipelineRebuild.swift", pbx.count("SilverspotPipelineRebuild.swift") == 6)
check("the C names the app and the patch share are spelled alike",
      all(n in patch for n in ("BCD_GAME_FOLDER", "PipelineManifests.txt", "manifest.ssm"))
      and "PipelineManifests.txt" in reb and "manifest.ssm" in reb)

print("PASS" if ok else "FAILED")
sys.exit(0 if ok else 1)
