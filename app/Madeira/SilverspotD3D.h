// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-01): the Vulkan backend's Direct3D, as Playport has it (DXVK and vkd3d-proton on KosmicKrisp;
// build/silverspot-vulkan-pe). Included by WineProcessBridge.m only; it runs once per session, after the farms and the Vulkan setup.
//
// A game's file (or bcd.cfg for every game):
//   d3d = dxvk      Direct3D 8 to 11 through DXVK: 64-bit d3d8, d3d9, d3d10core, d3d11 and dxgi, 32-bit d3d9, d3d10core, d3d11 and dxgi
//   d3d12 = vkd3d   Direct3D 12 through vkd3d-proton (d3d12, d3d12core) with DXVK's dxgi, as Proton pairs them
// Both draw through the session's Vulkan, so they need vulkan = kosmickrisp in the same file (MADEIRA_VULKAN_LIBRARY, set by
// bcd_vulkan_session_setup). Without it, or when this build has no such DLLs, DXMT's and Wine's stay and the log says why: the session
// is what it was before. The links are made like DXMT's opt-in sets: sysx64 always, system32 in an ARM64EC session, syswow64 for the
// 32-bit set (only when 32-bit programs have Vulkan too). The farm pass relinks those folders from the bundle every session, and a link
// of ours it does not cover is removed here first, so dropping the line restores the default at the next start.
//
// The memory DXVK reports: KosmicKrisp says 8 GiB, which a game sizes its textures by; Silverspot reports 3/8 of the phone's memory
// (at least 768 MB, at most 4 GB, in steps of 512 MB) through DXVK_CONFIG's dxgi.maxDeviceMemory and KosmicKrisp's PLAYPORT_VK_HEAP_MB
// and PLAYPORT_VK_BUDGET_MB (silverspot-kk 0036 and 0064), each only when nothing set it; DXVK's tiler mode is off (DXVK_CONFIG, as
// Playport starts it). Log tag: [WineProc] d3d=.

#import <Foundation/Foundation.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static void silverspot_d3d_lower(char *s) { for (; *s; s++) if (*s >= 'A' && *s <= 'Z') *s += 'a' - 'A'; }

static int silverspot_d3d_link(NSFileManager *fm, NSArray<NSString *> *dirs, NSString *from, NSArray<NSString *> *names)
{
    for (NSString *name in names)
        if (![fm fileExistsAtPath:[from stringByAppendingPathComponent:name]]) return 0;
    for (NSString *dir in dirs)
        for (NSString *name in names) {
            NSString *dst = [dir stringByAppendingPathComponent:name];
            [fm removeItemAtPath:dst error:nil];
            [fm createSymbolicLinkAtPath:dst withDestinationPath:[from stringByAppendingPathComponent:name] error:nil];
        }
    return 1;
}

static void silverspot_d3d_session_setup(NSFileManager *fm, NSString *prefix, NSString *bundlePath, BOOL use_arm64ec)
{
    NSString *win = [prefix stringByAppendingPathComponent:@"drive_c/windows"];
    NSString *root = [bundlePath stringByAppendingPathComponent:@"vulkan/silverspot"];
    NSArray<NSString *> *all = @[@"d3d8.dll", @"d3d9.dll", @"d3d10core.dll", @"d3d11.dll", @"dxgi.dll", @"d3d12.dll", @"d3d12core.dll"];
    char d3d[32] = "", d3d12[32] = "";

    /* A previous session's links the farm pass did not replace. */
    for (NSString *dir in @[@"system32", @"sysx64", @"syswow64"])
        for (NSString *name in all) {
            NSString *path = [[win stringByAppendingPathComponent:dir] stringByAppendingPathComponent:name];
            NSString *dest = [fm destinationOfSymbolicLinkAtPath:path error:nil];
            if (dest && [dest rangeOfString:@"/vulkan/silverspot/"].location != NSNotFound) [fm removeItemAtPath:path error:nil];
        }

    /* Named through variables: the Settings catalog (build/tools/gen-config-catalog.py) lists literal keys, and these rows are the
     * game page's (SilverspotBackend.swift), not the catalog's. */
    static const char *const d3dKey = "d3d", *const d3d12Key = "d3d12";
    madeira_cfg_get(d3dKey, d3d, sizeof(d3d));
    madeira_cfg_get(d3d12Key, d3d12, sizeof(d3d12));
    silverspot_d3d_lower(d3d);
    silverspot_d3d_lower(d3d12);
    const int dxvk = !strcmp(d3d, "dxvk"), vkd3d = !strcmp(d3d12, "vkd3d");
    if (d3d[0] && !dxvk && strcmp(d3d, "dxmt") && strcmp(d3d, "default"))
        dprintf(STDERR_FILENO, "[WineProc] d3d=%s is not dxvk or dxmt: DXMT stays\n", d3d);
    if (d3d12[0] && !vkd3d && strcmp(d3d12, "default"))
        dprintf(STDERR_FILENO, "[WineProc] d3d12=%s is not vkd3d: the default Direct3D 12 stays\n", d3d12);
    if (!dxvk && !vkd3d) return;

    const char *vk = getenv("MADEIRA_VULKAN_LIBRARY");
    if (!vk || !vk[0]) {
        dprintf(STDERR_FILENO, "[WineProc] d3d=%s d3d12=%s: this session has no Vulkan (the game's file needs vulkan = kosmickrisp): DXMT stays\n",
                d3d[0] ? d3d : "-", d3d12[0] ? d3d12 : "-");
        return;
    }
    if (!strstr(vk, "kosmickrisp"))
        dprintf(STDERR_FILENO, "[WineProc] d3d=%s d3d12=%s on %s: DXVK and vkd3d-proton are made for KosmicKrisp; MoltenVK lacks features they need\n",
                d3d[0] ? d3d : "-", d3d12[0] ? d3d12 : "-", vk);

    NSString *ec = [root stringByAppendingPathComponent:@"arm64ec-windows"];
    NSString *x86 = [root stringByAppendingPathComponent:@"i386-windows"];
    NSMutableArray<NSString *> *dirs64 = [NSMutableArray arrayWithObject:[win stringByAppendingPathComponent:@"sysx64"]];
    if (use_arm64ec) [dirs64 addObject:[win stringByAppendingPathComponent:@"system32"]];

    if (dxvk) {
        if (silverspot_d3d_link(fm, dirs64, ec, @[@"d3d8.dll", @"d3d9.dll", @"d3d10core.dll", @"d3d11.dll", @"dxgi.dll"]))
            dprintf(STDERR_FILENO, "[WineProc] d3d=dxvk: d3d8, d3d9, d3d10core, d3d11, dxgi -> DXVK (64-bit; %s)\n",
                    use_arm64ec ? "system32 + sysx64" : "sysx64 only");
        else
            dprintf(STDERR_FILENO, "[WineProc] d3d=dxvk but this build has no vulkan/silverspot/arm64ec-windows DXVK set: DXMT stays\n");
        NSString *wow = [win stringByAppendingPathComponent:@"syswow64"];
        NSString *vk32 = [fm destinationOfSymbolicLinkAtPath:[wow stringByAppendingPathComponent:@"winevulkan.dll"] error:nil];
        if (!vk32 || [vk32 rangeOfString:@"/vulkan/i386-windows/"].location == NSNotFound)
            dprintf(STDERR_FILENO, "[WineProc] d3d=dxvk: 32-bit programs have no Vulkan in this session: their Direct3D stays DXMT's and Wine's\n");
        else if (silverspot_d3d_link(fm, @[wow], x86, @[@"d3d9.dll", @"d3d10core.dll", @"d3d11.dll", @"dxgi.dll"]))
            dprintf(STDERR_FILENO, "[WineProc] d3d=dxvk: d3d9, d3d10core, d3d11, dxgi -> DXVK (32-bit; syswow64)\n");
        else
            dprintf(STDERR_FILENO, "[WineProc] d3d=dxvk but this build has no 32-bit DXVK set: 32-bit programs keep DXMT's and Wine's\n");
    }
    if (vkd3d) {
        if (silverspot_d3d_link(fm, dirs64, ec, @[@"d3d12.dll", @"d3d12core.dll", @"dxgi.dll"]))
            dprintf(STDERR_FILENO, "[WineProc] d3d12=vkd3d: d3d12, d3d12core -> vkd3d-proton, dxgi -> DXVK (64-bit; %s)\n",
                    use_arm64ec ? "system32 + sysx64" : "sysx64 only");
        else
            dprintf(STDERR_FILENO, "[WineProc] d3d12=vkd3d but this build has no vkd3d-proton set: the default Direct3D 12 stays\n");
    }

    unsigned long long mem = [NSProcessInfo processInfo].physicalMemory >> 20;
    unsigned long long mb = mem * 3 / 8 / 512 * 512;
    if (mb < 768) mb = 768;
    if (mb > 4096) mb = 4096;
    char v[32];
    snprintf(v, sizeof(v), "%llu", mb);
    if (!getenv("PLAYPORT_VK_HEAP_MB")) setenv("PLAYPORT_VK_HEAP_MB", v, 1);
    if (!getenv("PLAYPORT_VK_BUDGET_MB")) setenv("PLAYPORT_VK_BUDGET_MB", v, 1);
    if (!getenv("DXVK_CONFIG")) {
        /* dxvk.tilerMode off: on KosmicKrisp it recorded each render pass into a secondary command buffer the driver then copied
         * (Playport's decision 0066). */
        char cfg[96];
        snprintf(cfg, sizeof(cfg), "dxgi.maxDeviceMemory = %llu; dxvk.tilerMode = False", mb);
        setenv("DXVK_CONFIG", cfg, 1);
    }
    dprintf(STDERR_FILENO, "[WineProc] d3d=%s d3d12=%s: Vulkan memory reported as %llu MB of %llu\n", d3d[0] ? d3d : "-", d3d12[0] ? d3d12 : "-", mb, mem);
}
