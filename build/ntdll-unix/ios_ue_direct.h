/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* Silverspot (2026-12-20): env.MADEIRA_UE_DIRECT = 1, the part without Wine (process_ios.c: ue_direct_apply; tests/host/check-ue-direct-pool.py).
 *
 * An Unreal Engine game's Steam entry is often the engine's bootstrap, <Game>.exe at the top of the install folder (BootstrapPackagedGame).
 * It checks the Visual C++ runtime, runs Engine\Extras\Redist\en-us\vc_redist.*.exe when that check fails (here on every start), then
 * starts "<Game>\Binaries\Win64\<Game>-Win64-Shipping.exe" <Game> <its own arguments> and waits for it. The installer is a 32-bit program
 * that needs 4 GB windows; starting the Shipping program directly, as Epic's forums advise for the Steam Deck, skips both. */
#ifndef IOS_UE_DIRECT_H
#define IOS_UE_DIRECT_H

#include <stddef.h>
#include <string.h>

static WCHAR ue_direct_lower( WCHAR c ) { return c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c; }

/* The length of the game's name, the file name at the end of `path` before ".exe" (any case), with its start in *at; 0 when the name does
 * not end in .exe, is empty, or already ends in -Shipping (a Shipping program starts as asked). */
static size_t ue_direct_stem( const WCHAR *path, size_t len, size_t *at )
{
    static const char shipping[] = "-shipping";
    size_t start = len, n, i;

    while (start && path[start - 1] != '\\' && path[start - 1] != '/') start--;
    if (len - start <= 4) return 0;
    n = len - start - 4;
    if (path[len - 4] != '.' || ue_direct_lower( path[len - 3] ) != 'e' || ue_direct_lower( path[len - 2] ) != 'x' ||
        ue_direct_lower( path[len - 1] ) != 'e')
        return 0;
    if (n >= sizeof(shipping) - 1)
    {
        for (i = 0; i < sizeof(shipping) - 1; i++)
            if (ue_direct_lower( path[start + n - (sizeof(shipping) - 1) + i] ) != (WCHAR)shipping[i]) break;
        if (i == sizeof(shipping) - 1) return 0;
    }
    *at = start;
    return n;
}

static size_t ue_direct_put( WCHAR *out, size_t o, const char *s )
{
    while (*s) out[o++] = (WCHAR)(unsigned char)*s++;
    return o;
}

/* `path` (<folder>\<Game>.exe) as <folder>\<Game>\Binaries\Win64\<Game>-Win64-Shipping.exe in `out` (NUL-terminated); returns the length,
 * 0 when it is no such name or does not fit `cap` characters. */
static size_t ue_direct_path( const WCHAR *path, size_t len, WCHAR *out, size_t cap )
{
    size_t at, n = ue_direct_stem( path, len, &at ), o;

    if (!n || at + 2 * n + sizeof("\\Binaries\\Win64\\-Win64-Shipping.exe") > cap) return 0;
    memcpy( out, path, (at + n) * sizeof(WCHAR) );
    o = ue_direct_put( out, at + n, "\\Binaries\\Win64\\" );
    memcpy( out + o, path + at, n * sizeof(WCHAR) );
    o = ue_direct_put( out, o + n, "-Win64-Shipping.exe" );
    out[o] = 0;
    return o;
}

/* The command line the bootstrap would give: `"<new path>" <Game>` and whatever followed the first word of `line` (the program, quoted
 * or not). Returns its length, 0 when it does not fit `cap` characters (the caller then keeps the line as it is). */
static size_t ue_direct_cmdline( const WCHAR *line, size_t len, const WCHAR *new_path, size_t new_len, const WCHAR *stem, size_t stem_len,
                                 WCHAR *out, size_t cap )
{
    size_t rest = 0, o = 0;

    if (len && line[0] == '"')
    {
        for (rest = 1; rest < len && line[rest] != '"'; rest++) ;
        if (rest < len) rest++;
    }
    else
        while (rest < len && line[rest] != ' ' && line[rest] != '\t') rest++;
    if (new_len + stem_len + (len - rest) + 5 > cap) return 0;
    out[o++] = '"';
    memcpy( out + o, new_path, new_len * sizeof(WCHAR) );
    o += new_len;
    out[o++] = '"';
    out[o++] = ' ';
    memcpy( out + o, stem, stem_len * sizeof(WCHAR) );
    o += stem_len;
    if (rest < len && line[rest] != ' ' && line[rest] != '\t') out[o++] = ' ';
    memcpy( out + o, line + rest, (len - rest) * sizeof(WCHAR) );
    o += len - rest;
    out[o] = 0;
    return o;
}

#endif /* IOS_UE_DIRECT_H */
