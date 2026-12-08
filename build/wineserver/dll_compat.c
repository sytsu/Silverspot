/*
 * Silverspot: ARM64EC builds of open-source libraries in place of a game's x64 copies (roadmap N2)
 *
 * SPDX-License-Identifier: LGPL-2.1-or-later
 * Silverspot (2026-12-06). Same licence as the wineserver it is linked into.
 *
 * create_mapping() (mapping_ios.c) asks madeira_dll_compat_fd() about every image section luajit_compat.c left alone. When the
 * session allows it (MADEIRA_DLL_COMPAT = 1, or a comma list of names) and the image is an x64 DLL whose export directory names a
 * library in $WINEDLLPATH/compat/arm64ec/manifest.txt (build/arm64ec-middleware/build.sh), it returns an fd of the ARM64EC build,
 * and the section is created from that file instead: the library then runs as native ARM64 code in the x64 game. The game's file on
 * disk is never touched. It does so only when the replacement covers the game's copy:
 *
 *   - the game's copy is a plain x64 DLL (PE32+, AMD64, not already ARM64EC or ARM64X);
 *   - it has a file version (VS_FIXEDFILEINFO), with the replacement's major version and no newer than it;
 *   - every name it exports, the replacement exports too, and it exports nothing by ordinal only.
 *
 * Every decision is logged once per library as [dll-compat]. Detection is by content (the export directory's own name), not by
 * file or program name.
 */

#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/types.h>
#include <unistd.h>

#define DC_MAX_ENTRIES   32
#define DC_MAX_NAMES     8192
#define DC_MAX_RSRC      (4u << 20)
#define DC_NAME_LEN      64

struct dc_pe
{
    unsigned char secs[96 * 40];
    unsigned int nsec;
    uint32_t dirs[16][2];   /* RVA, size */
};

struct dc_entry
{
    char name[DC_NAME_LEN];     /* the name a game's DLL exports under (its export directory's Name) */
    char file[DC_NAME_LEN];     /* the ARM64EC build in compat/arm64ec */
    uint16_t version[4];
    char **exports;             /* the replacement's export names, sorted; loaded on first use */
    unsigned int nexports;
    int loaded, logged;
};

static struct dc_entry dc_entries[DC_MAX_ENTRIES];
static unsigned int dc_count;
static int dc_manifest_read;
static char dc_dir[4096];

static int dc_read( int fd, void *buf, size_t len, off_t pos ) { return pread( fd, buf, len, pos ) == (ssize_t)len; }
static uint16_t dc_u16( const unsigned char *p ) { return p[0] | p[1] << 8; }
static uint32_t dc_u32( const unsigned char *p ) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

/* The headers of a PE32+ x64 image: section table and data directories. 0 when it is not one. */
static int dc_headers( int fd, struct dc_pe *pe )
{
    unsigned char mz[64], nt[24 + 240];
    uint32_t off;
    unsigned int i, ndirs;

    if (!dc_read( fd, mz, sizeof(mz), 0 ) || mz[0] != 'M' || mz[1] != 'Z') return 0;
    off = dc_u32( mz + 60 );
    if (!dc_read( fd, nt, sizeof(nt), off ) || memcmp( nt, "PE\0\0", 4 )) return 0;
    if (dc_u16( nt + 4 ) != 0x8664 || !(dc_u16( nt + 22 ) & 0x2000) || dc_u16( nt + 24 ) != 0x20b) return 0;   /* AMD64, a DLL, PE32+ */
    pe->nsec = dc_u16( nt + 6 );
    if (!pe->nsec || pe->nsec > 96) return 0;
    if (!dc_read( fd, pe->secs, pe->nsec * 40, off + 24 + dc_u16( nt + 20 ) )) return 0;
    ndirs = dc_u32( nt + 24 + 108 );
    for (i = 0; i < 16; i++)
    {
        pe->dirs[i][0] = i < ndirs ? dc_u32( nt + 24 + 112 + i * 8 ) : 0;
        pe->dirs[i][1] = i < ndirs ? dc_u32( nt + 24 + 116 + i * 8 ) : 0;
    }
    return 1;
}

static off_t dc_rva_to_off( const struct dc_pe *pe, uint32_t rva )
{
    unsigned int i;

    for (i = 0; i < pe->nsec; i++)
    {
        const unsigned char *s = pe->secs + i * 40;
        uint32_t va = dc_u32( s + 12 ), rawsize = dc_u32( s + 16 ), rawptr = dc_u32( s + 20 );
        if (rva >= va && rva - va < rawsize) return (off_t)rawptr + (rva - va);
    }
    return -1;
}

static int dc_read_rva( int fd, const struct dc_pe *pe, uint32_t rva, void *buf, size_t len )
{
    off_t off = dc_rva_to_off( pe, rva );
    return off != -1 && dc_read( fd, buf, len, off );
}

static int dc_read_string( int fd, const struct dc_pe *pe, uint32_t rva, char *buf, size_t len )
{
    off_t off = dc_rva_to_off( pe, rva );
    ssize_t got;

    if (off == -1 || (got = pread( fd, buf, len - 1, off )) <= 0) return 0;
    buf[got] = 0;
    return memchr( buf, 0, got ) != NULL;
}

/* ARM64EC and ARM64X images carry CHPE metadata in their load config: such a DLL is native already. */
static int dc_hybrid( int fd, const struct dc_pe *pe )
{
    unsigned char lc[0xd0];
    uint32_t size = pe->dirs[10][1];

    if (!pe->dirs[10][0] || size < sizeof(lc)) return 0;
    if (!dc_read_rva( fd, pe, pe->dirs[10][0], lc, sizeof(lc) )) return 0;
    if (dc_u32( lc ) < sizeof(lc)) return 0;
    return dc_u32( lc + 0xc8 ) || dc_u32( lc + 0xcc );
}

/* The export directory's name, its names (sorted, as the PE has them) and whether it exports anything by ordinal only. Returns the
 * number of names, -1 when there is no usable export directory. *names is malloc'ed (free with dc_free_names). */
static int dc_exports( int fd, const struct dc_pe *pe, char *dllname, size_t dllname_len, char ***names, int *ordinal_only )
{
    unsigned char ed[40];
    uint32_t nfuncs, nnames, i;
    uint32_t *name_rvas = NULL, *funcs = NULL;
    uint16_t *ords = NULL;
    unsigned char *named = NULL;
    char **out = NULL;
    int ret = -1;

    *names = NULL;
    *ordinal_only = 0;
    if (!pe->dirs[0][0] || !dc_read_rva( fd, pe, pe->dirs[0][0], ed, sizeof(ed) )) return -1;
    if (!dc_read_string( fd, pe, dc_u32( ed + 12 ), dllname, dllname_len )) return -1;
    nfuncs = dc_u32( ed + 20 );
    nnames = dc_u32( ed + 24 );
    if (nnames > DC_MAX_NAMES || nfuncs > DC_MAX_NAMES * 4) return -1;
    if (!(funcs = calloc( nfuncs + 1, 4 )) || !(name_rvas = calloc( nnames + 1, 4 )) || !(ords = calloc( nnames + 1, 2 )) ||
        !(named = calloc( nfuncs + 1, 1 )) || !(out = calloc( nnames + 1, sizeof(*out) )))
        goto done;
    if ((nfuncs && !dc_read_rva( fd, pe, dc_u32( ed + 28 ), funcs, nfuncs * 4 )) ||
        (nnames && (!dc_read_rva( fd, pe, dc_u32( ed + 32 ), name_rvas, nnames * 4 ) ||
                    !dc_read_rva( fd, pe, dc_u32( ed + 36 ), ords, nnames * 2 ))))
        goto done;
    for (i = 0; i < nnames; i++)
    {
        char buf[256];
        uint16_t ord = dc_u16( (unsigned char *)&ords[i] );
        if (ord < nfuncs) named[ord] = 1;
        if (!dc_read_string( fd, pe, dc_u32( (unsigned char *)&name_rvas[i] ), buf, sizeof(buf) ) || !(out[i] = strdup( buf ))) goto done;
    }
    for (i = 0; i < nfuncs; i++)
        if (dc_u32( (unsigned char *)&funcs[i] ) && !named[i]) *ordinal_only = 1;
    *names = out;
    out = NULL;
    ret = (int)nnames;
done:
    if (out)
    {
        for (i = 0; i < nnames; i++) free( out[i] );
        free( out );
    }
    free( funcs );
    free( name_rvas );
    free( ords );
    free( named );
    return ret;
}

static void dc_free_names( char **names, int n )
{
    int i;
    if (!names) return;
    for (i = 0; i < n; i++) free( names[i] );
    free( names );
}

/* VS_FIXEDFILEINFO's file version, found by its signature in the resource section (bounded). */
static int dc_version( int fd, const struct dc_pe *pe, uint16_t v[4] )
{
    static const unsigned char sig[4] = { 0xbd, 0x04, 0xef, 0xfe };
    uint32_t size = pe->dirs[2][1];
    unsigned char *buf, *at;
    int found = 0;

    if (!pe->dirs[2][0] || !size || size > DC_MAX_RSRC || !(buf = malloc( size ))) return 0;
    if (dc_read_rva( fd, pe, pe->dirs[2][0], buf, size ) && (at = memmem( buf, size, sig, 4 )) && at + 16 <= buf + size)
    {
        uint32_t ms = dc_u32( at + 8 ), ls = dc_u32( at + 12 );
        v[0] = ms >> 16; v[1] = ms & 0xffff; v[2] = ls >> 16; v[3] = ls & 0xffff;
        found = 1;
    }
    free( buf );
    return found;
}

static int dc_cmp_name( const void *a, const void *b ) { return strcmp( *(char *const *)a, *(char *const *)b ); }

static void dc_read_manifest( void )
{
    const char *bundle = getenv( "WINEDLLPATH" );
    char path[4096 + 32], line[512];
    FILE *f;

    dc_manifest_read = 1;
    if (!bundle || snprintf( dc_dir, sizeof(dc_dir), "%s/compat/arm64ec", bundle ) >= (int)sizeof(dc_dir)) return;
    snprintf( path, sizeof(path), "%s/manifest.txt", dc_dir );
    if (!(f = fopen( path, "r" )))
    {
        fprintf( stderr, "[dll-compat] no %s: nothing to map\n", path );
        return;
    }
    while (fgets( line, sizeof(line), f ) && dc_count < DC_MAX_ENTRIES)
    {
        struct dc_entry *e = &dc_entries[dc_count];
        char name[DC_NAME_LEN], file[DC_NAME_LEN];
        unsigned int a = 0, b = 0, c = 0, d = 0;
        if (line[0] == '#' || sscanf( line, "%63s %63s %u.%u.%u.%u", name, file, &a, &b, &c, &d ) < 3) continue;
        if (strchr( file, '/' ) || file[0] == '.') continue;
        memset( e, 0, sizeof(*e) );
        strcpy( e->name, name );
        strcpy( e->file, file );
        e->version[0] = a; e->version[1] = b; e->version[2] = c; e->version[3] = d;
        dc_count++;
    }
    fclose( f );
}

/* Is this library allowed in this session? MADEIRA_DLL_COMPAT = 1 (every one) or a comma list of names. */
static int dc_allowed( const char *name )
{
    const char *v = getenv( "MADEIRA_DLL_COMPAT" ), *p;
    size_t n = strlen( name );

    if (!v || !*v || !strcmp( v, "0" )) return 0;
    if (!strcmp( v, "1" )) return 1;
    for (p = v; *p; )
    {
        const char *end = strchr( p, ',' );
        size_t len = end ? (size_t)(end - p) : strlen( p );
        if (len == n && !strncasecmp( p, name, n )) return 1;
        if (!end) break;
        p = end + 1;
    }
    return 0;
}

static int dc_load_replacement( struct dc_entry *e )
{
    char path[4096 + DC_NAME_LEN + 2], dllname[DC_NAME_LEN];
    struct dc_pe pe;
    int fd, n, ordinal_only;

    if (e->loaded) return e->exports != NULL;
    e->loaded = 1;
    snprintf( path, sizeof(path), "%s/%s", dc_dir, e->file );
    if ((fd = open( path, O_RDONLY | O_CLOEXEC )) == -1) return 0;
    if (dc_headers( fd, &pe ) && dc_hybrid( fd, &pe ) && (n = dc_exports( fd, &pe, dllname, sizeof(dllname), &e->exports, &ordinal_only )) >= 0)
    {
        e->nexports = n;
        qsort( e->exports, n, sizeof(*e->exports), dc_cmp_name );
    }
    else fprintf( stderr, "[dll-compat] %s is not an ARM64EC DLL with exports: %s is never mapped\n", path, e->name );
    close( fd );
    return e->exports != NULL;
}

static int dc_vcmp( const uint16_t a[4], const uint16_t b[4] )
{
    int i;
    for (i = 0; i < 4; i++) if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
    return 0;
}

int madeira_dll_compat_fd( int unix_fd, off_t file_size )
{
    struct dc_pe pe;
    struct dc_entry *e = NULL;
    char dllname[DC_NAME_LEN], path[4096 + DC_NAME_LEN + 2], why[160];
    char **names = NULL;
    uint16_t v[4];
    unsigned int i;
    int n = -1, ordinal_only = 0, fd = -1;

    (void)file_size;
    if (!getenv( "MADEIRA_DLL_COMPAT" )) return -1;   /* the common case: one getenv per image */
    if (!dc_headers( unix_fd, &pe ) || dc_hybrid( unix_fd, &pe )) return -1;
    if (!dc_manifest_read) dc_read_manifest();
    if (!dc_count) return -1;
    if ((n = dc_exports( unix_fd, &pe, dllname, sizeof(dllname), &names, &ordinal_only )) < 0) return -1;
    for (i = 0; i < dc_count && !e; i++)
        if (!strcasecmp( dc_entries[i].name, dllname )) e = &dc_entries[i];
    if (!e || !dc_allowed( e->name )) goto done;

    why[0] = 0;
    if (ordinal_only) snprintf( why, sizeof(why), "it exports by ordinal only" );
    else if (!dc_version( unix_fd, &pe, v )) snprintf( why, sizeof(why), "it has no file version" );
    else if (v[0] != e->version[0] || dc_vcmp( v, e->version ) > 0)
        snprintf( why, sizeof(why), "it is version %u.%u.%u.%u; the build here is %u.%u.%u.%u", v[0], v[1], v[2], v[3],
                  e->version[0], e->version[1], e->version[2], e->version[3] );
    else if (!dc_load_replacement( e )) snprintf( why, sizeof(why), "the build here is missing or unreadable" );
    else
    {
        int k;
        for (k = 0; k < n && !why[0]; k++)
            if (!bsearch( &names[k], e->exports, e->nexports, sizeof(*e->exports), dc_cmp_name ))
                snprintf( why, sizeof(why), "the build here lacks its export %.80s", names[k] );
    }
    if (why[0])
    {
        if (!e->logged++) fprintf( stderr, "[dll-compat] %s left as the game's x64 copy: %s\n", dllname, why );
        goto done;
    }
    snprintf( path, sizeof(path), "%s/%s", dc_dir, e->file );
    if ((fd = open( path, O_RDONLY | O_CLOEXEC )) == -1)
    {
        if (!e->logged++) fprintf( stderr, "[dll-compat] %s: cannot open %s\n", dllname, path );
        goto done;
    }
    if (!e->logged++)
        fprintf( stderr, "[dll-compat] %s %u.%u.%u.%u mapped as ARM64EC %s %u.%u.%u.%u (%d exports covered)\n", dllname, v[0], v[1], v[2], v[3],
                 e->file, e->version[0], e->version[1], e->version[2], e->version[3], n );
done:
    dc_free_names( names, n );
    return fd;
}
