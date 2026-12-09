#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-08): seventeen upstream Wine bug fixes (Wine 11.5 to 11.23) into the pinned Wine 11.4, at build time
# (b68ea3b878 added 2026-12-09).
"""Upstream Wine bug fixes (the code is upstream Wine's, LGPL-2.1-or-later like the files it goes into), hunk by hunk, verbatim.

Where it reaches: the PE files (ntdll's loader and string code, kernelbase, kernel32, msvcrt, user32, dsound, d3dx9, xaudio2) are built
into the i386 farm, so 32-bit games get them; the 64-bit PE DLLs are committed binaries and stay as they are, except d3dx9_24 to _42 and
xaudio2_0 to _9, which the extra-DLL step builds from this tree for arm64ec. win32u's freetype.c (which
build/win32u-unix/freetype_ios.c includes) and server/sock.c are built for iOS from this tree, so every game gets those two.

Taken (commit: what it fixes):
  ebc31cfbee  dsound: each DirectSoundCreate gets its own device and primary buffer, as on Windows (games with two DirectSound objects)
  1aa4e4a8c3  ntdll: the loader sets a module's /GS security cookie when the cookie sits in a read-only section (it faulted)
  66a1d04995  win32u: a glyph outline's size when the clipped top is below the bottom (Wine-Bug 58314)
  b4186d5764  msvcrt: an i386 exception filter called from the C++ frame handler keeps EBX, ESI and EDI (Wine-Bug 59914)
  a811297907  msvcrt: fopen in binary mode writes and reads no byte-order mark, even with ccs= (Wine-Bug 60000)
  c5c79c0f6a  msvcrt: _aligned_offset_realloc may change the alignment and offset (Wine-Bug 59913)
  864ca426a3  server: a socket's earlier connect failure is cleared when it connects again (Wine-Bug 53574)
  9c62f14e69  kernelbase: CharPrevExA steps back from the pointer instead of walking from the start (Wine-Bugs 59926, 60069)
  6987ca475f  ntdll: RtlUpcaseUnicodeStringToOemString sizes the result with the OEM code page
  d015c25d4e  d3dx9: a mesh's normal data size check counts the face headers
  f6f8f0b79e  d3dx9: SetDeclaration does not write past the declaration buffer
  8a68c4fed7  d3dx9: make_pow2(0) is 1 instead of an undefined shift
  8ab37b5ee3  user32: CharToOemBuffW writes the right number of bytes and uses '_' for characters it cannot map
  415a275e38  kernel32: FileTimeToDosDateTime rounds up as Windows does (Wine-Bug 60655)
  7384c8babc  kernelbase: StrCmpN* and StrIsIntlEqual* stop at a terminating null (Wine-Bug 60241)
  673e09be71  ntdll: get_unix_full_path() skips a handle with no name (Wine-Bug 60781)
  b68ea3b878  xaudio2: a source voice that FAudio cannot create releases its own lock, not the engine's again (the voice stayed
              locked and the engine's lock went negative: a later hang)

Three more fixes go into BCD's own iOS copies of Wine files, which this tree does not build: a5d6a7b0bf (mmap_is_in_reserved_area,
build/ntdll-unix/virtual_ios.c), 93939c0659 (NtUnlockFile of an unlocked range, build/wineserver/fd_ios.c) and 2c6bc069d4 (display
and GPU registry paths compared without case, build/win32u-unix/sysparams_ios.c).

Idempotent: a hunk whose new text is in and old text out counts as already in. Any other hunk fails by commit and title, and then
nothing is written. Usage: patch-wine-upstream-fixes.py WINE-ROOT"""
from pathlib import Path
import sys

HUNKS = [
    ('ebc31cfbee', 'dlls/dsound/dsound.c',
     '    return DS_OK;\n}\n\nstatic ULONG DirectSoundDevice_AddRef(DirectSoundDevice * device)\n{\n    ULONG ref = InterlockedIncrement(&(device->ref));\n    TRACE("(%p) ref %ld\\n", device, ref);\n    return ref;\n}\n\nstatic ULONG DirectSoundDevice_Release(DirectSoundDevice * device)\n{\n    HRESULT hr;\n',
     '    return DS_OK;\n}\n\nstatic ULONG DirectSoundDevice_Release(DirectSoundDevice * device)\n{\n    HRESULT hr;\n'),
    ('ebc31cfbee', 'dlls/dsound/dsound.c',
     '\n    EnterCriticalSection(&DSOUND_renderers_lock);\n\n    LIST_FOR_EACH_ENTRY(device, &DSOUND_renderers, DirectSoundDevice, entry){\n        if(IsEqualGUID(&device->guid, &devGUID)){\n            IMMDevice_Release(mmdevice);\n            DirectSoundDevice_AddRef(device);\n            *ppDevice = device;\n            LeaveCriticalSection(&DSOUND_renderers_lock);\n            return DS_OK;\n        }\n    }\n\n    hr = DirectSoundDevice_Create(&device);\n    if(FAILED(hr)){\n        WARN("DirectSoundDevice_Create failed\\n");\n',
     '\n    EnterCriticalSection(&DSOUND_renderers_lock);\n\n    hr = DirectSoundDevice_Create(&device);\n    if(FAILED(hr)){\n        WARN("DirectSoundDevice_Create failed\\n");\n'),
    ('1aa4e4a8c3', 'dlls/ntdll/loader.c',
     'static void set_security_cookie( ULONG_PTR *cookie )\n{\n    static ULONG seed;\n\n    TRACE( "initializing security cookie %p\\n", cookie );\n\n    if (!seed) seed = NtGetTickCount() ^ GetCurrentProcessId();\n    for (;;)\n    {\n        if (*cookie == DEFAULT_SECURITY_COOKIE_16)\n            *cookie = RtlRandom( &seed ) >> 16; /* leave the high word clear */\n        else if (*cookie == DEFAULT_SECURITY_COOKIE_32)\n            *cookie = RtlRandom( &seed );\n#ifdef DEFAULT_SECURITY_COOKIE_64\n        else if (*cookie == DEFAULT_SECURITY_COOKIE_64)\n        {\n            *cookie = RtlRandom( &seed );\n            /* fill up, but keep the highest word clear */\n            *cookie ^= (ULONG_PTR)RtlRandom( &seed ) << 16;\n        }\n#endif\n        else\n            break;\n    }\n}\n\n\n',
     'static void set_security_cookie( ULONG_PTR *cookie )\n{\n    static ULONG seed;\n    ULONG_PTR new_cookie;\n    SIZE_T size;\n    void *addr;\n    ULONG old_prot;\n\n    TRACE( "initializing security cookie %p\\n", cookie );\n\n    if (!seed) seed = NtGetTickCount() ^ GetCurrentProcessId();\n    new_cookie = *cookie;\n    for (;;)\n    {\n        if (new_cookie == DEFAULT_SECURITY_COOKIE_16)\n            new_cookie = RtlRandom( &seed ) >> 16; /* leave the high word clear */\n        else if (new_cookie == DEFAULT_SECURITY_COOKIE_32)\n            new_cookie = RtlRandom( &seed );\n#ifdef DEFAULT_SECURITY_COOKIE_64\n        else if (new_cookie == DEFAULT_SECURITY_COOKIE_64)\n        {\n            new_cookie = RtlRandom( &seed );\n            /* fill up, but keep the highest word clear */\n            new_cookie ^= (ULONG_PTR)RtlRandom( &seed ) << 16;\n        }\n#endif\n        else\n            break;\n    }\n\n    if (new_cookie == *cookie) return;  /* already initialized */\n\n    addr = cookie;\n    size = sizeof(*cookie);\n    if (!NtProtectVirtualMemory( NtCurrentProcess(), &addr, &size, PAGE_READWRITE, &old_prot ))\n    {\n        *cookie = new_cookie;\n        NtProtectVirtualMemory( NtCurrentProcess(), &addr, &size, old_prot, &old_prot );\n    }\n}\n\n\n'),
    ('66a1d04995', 'dlls/win32u/freetype.c',
     '        TEXTMETRICW *ptm = &base_font->otm.otmTextMetrics;\n        INT top = min( metrics.horiBearingY, ptm->tmAscent << 6 );\n        INT bottom = max( metrics.horiBearingY - metrics.height, -(ptm->tmDescent << 6) );\n        metrics.horiBearingY = top;\n        metrics.height = top - bottom;\n\n',
     '        TEXTMETRICW *ptm = &base_font->otm.otmTextMetrics;\n        INT top = min( metrics.horiBearingY, ptm->tmAscent << 6 );\n        INT bottom = max( metrics.horiBearingY - metrics.height, -(ptm->tmDescent << 6) );\n\n        if (top < bottom)\n        {\n            INT t = top;\n            top = bottom;\n            bottom = t;\n        }\n\n        metrics.horiBearingY = top;\n        metrics.height = top - bottom;\n\n'),
    ('b4186d5764', 'dlls/msvcrt/except_i386.c',
     '\n__ASM_GLOBAL_FUNC( call_filter,\n                   "pushl %ebp\\n\\t"\n                   "pushl 12(%esp)\\n\\t"\n                   "movl 20(%esp), %ebp\\n\\t"\n                   "call *12(%esp)\\n\\t"\n                   "popl %ebp\\n\\t"\n                   "popl %ebp\\n\\t"\n                   "ret" );\n\n',
     '\n__ASM_GLOBAL_FUNC( call_filter,\n                   "pushl %ebp\\n\\t"\n                   "pushl %ebx\\n\\t"\n                   "pushl %esi\\n\\t"\n                   "pushl %edi\\n\\t"\n                   "pushl 24(%esp)\\n\\t"\n                   "movl 32(%esp), %ebp\\n\\t"\n                   "call *24(%esp)\\n\\t"\n                   "popl %ebp\\n\\t"\n                   "popl %edi\\n\\t"\n                   "popl %esi\\n\\t"\n                   "popl %ebx\\n\\t"\n                   "popl %ebp\\n\\t"\n                   "ret" );\n\n'),
    ('a811297907', 'dlls/msvcrt/file.c',
     '  sa.lpSecurityDescriptor = NULL;\n  sa.bInheritHandle       = !(oflags & _O_NOINHERIT);\n\n  if ((oflags & (_O_WTEXT | _O_U16TEXT | _O_U8TEXT))\n          && (creation==OPEN_ALWAYS || creation==OPEN_EXISTING)\n          && !(access&GENERIC_READ))\n  {\n',
     '  sa.lpSecurityDescriptor = NULL;\n  sa.bInheritHandle       = !(oflags & _O_NOINHERIT);\n\n  if (!(oflags & _O_BINARY) && (oflags & (_O_WTEXT | _O_U16TEXT | _O_U8TEXT))\n          && (creation==OPEN_ALWAYS || creation==OPEN_EXISTING)\n          && !(access&GENERIC_READ))\n  {\n'),
    ('a811297907', 'dlls/msvcrt/file.c',
     '    return *_errno();\n  }\n\n  if (oflags & (_O_WTEXT | _O_U16TEXT | _O_U8TEXT))\n  {\n      LARGE_INTEGER size = {{0}};\n\n',
     '    return *_errno();\n  }\n\n  if (!(oflags & _O_BINARY) && oflags & (_O_WTEXT | _O_U16TEXT | _O_U8TEXT))\n  {\n      LARGE_INTEGER size = {{0}};\n\n'),
    ('a811297907', 'dlls/msvcrt/file.c',
     '  if (*fd == -1)\n      return *_errno();\n\n  if (oflags & _O_WTEXT)\n      ioinfo_set_unicode(get_ioinfo_nolock(*fd), TRUE);\n\n  if (oflags & _O_U16TEXT)\n      ioinfo_set_textmode(get_ioinfo_nolock(*fd), TEXTMODE_UTF16LE);\n  else if (oflags & _O_U8TEXT)\n      ioinfo_set_textmode(get_ioinfo_nolock(*fd), TEXTMODE_UTF8);\n\n  TRACE(":fd (%d) handle (%p)\\n", *fd, hand);\n  return 0;\n',
     '  if (*fd == -1)\n      return *_errno();\n\n  if (!(oflags & _O_BINARY))\n  {\n      if (oflags & _O_WTEXT)\n          ioinfo_set_unicode(get_ioinfo_nolock(*fd), TRUE);\n\n      if (oflags & _O_U16TEXT)\n          ioinfo_set_textmode(get_ioinfo_nolock(*fd), TEXTMODE_UTF16LE);\n      else if (oflags & _O_U8TEXT)\n          ioinfo_set_textmode(get_ioinfo_nolock(*fd), TEXTMODE_UTF8);\n  }\n\n  TRACE(":fd (%d) handle (%p)\\n", *fd, hand);\n  return 0;\n'),
    ('c5c79c0f6a', 'dlls/msvcrt/heap.c',
     '#define UNLOCK_HEAP _unlock( _HEAP_LOCK )\n\n/* _aligned */\n#define SAVED_PTR(x) ((void *)((DWORD_PTR)((char *)x - sizeof(void *)) & \\\n                               ~(sizeof(void *) - 1)))\n#define ALIGN_PTR(ptr, alignment, offset) ((void *) \\\n    ((((DWORD_PTR)((char *)ptr + alignment + sizeof(void *) + offset)) & \\\n',
     '#define UNLOCK_HEAP _unlock( _HEAP_LOCK )\n\n/* _aligned */\n#define SAVED_PTR(x) ((void **)((DWORD_PTR)((char *)x - sizeof(void *)) & \\\n                               ~(sizeof(void *) - 1)))\n#define ALIGN_PTR(ptr, alignment, offset) ((void *) \\\n    ((((DWORD_PTR)((char *)ptr + alignment + sizeof(void *) + offset)) & \\\n'),
    ('c5c79c0f6a', 'dlls/msvcrt/heap.c',
     'void * CDECL _aligned_offset_realloc(void *memblock, size_t size,\n                                     size_t alignment, size_t offset)\n{\n    void * temp, **saved;\n    size_t old_padding, new_padding, old_size;\n    TRACE("(%p, %Iu, %Iu, %Iu)\\n", memblock, size, alignment, offset);\n\n    if (!memblock)\n',
     'void * CDECL _aligned_offset_realloc(void *memblock, size_t size,\n                                     size_t alignment, size_t offset)\n{\n    void *temp, *alloc_ptr;\n    size_t old_padding, new_padding, old_size;\n\n    TRACE("(%p, %Iu, %Iu, %Iu)\\n", memblock, size, alignment, offset);\n\n    if (!memblock)\n'),
    ('c5c79c0f6a', 'dlls/msvcrt/heap.c',
     "    if (alignment < sizeof(void *))\n        alignment = sizeof(void *);\n\n    /* make sure alignment and offset didn't change */\n    saved = SAVED_PTR(memblock);\n    if (memblock != ALIGN_PTR(*saved, alignment, offset))\n    {\n        *_errno() = EINVAL;\n        return NULL;\n    }\n\n    old_padding = (char *)memblock - (char *)*saved;\n\n    /* Get previous size of block */\n    old_size = _msize(*saved);\n    if (old_size == -1)\n    {\n        /* It seems this function was called with an invalid pointer. Bail out. */\n",
     '    if (alignment < sizeof(void *))\n        alignment = sizeof(void *);\n\n    alloc_ptr = *SAVED_PTR(memblock);\n    old_padding = (char *)memblock - (char *)alloc_ptr;\n\n    /* Get previous size of block */\n    old_size = _msize(alloc_ptr);\n    if (old_size == -1)\n    {\n        /* It seems this function was called with an invalid pointer. Bail out. */\n'),
    ('c5c79c0f6a', 'dlls/msvcrt/heap.c',
     '    }\n    old_size -= old_padding;\n\n    temp = realloc(*saved, size + alignment + sizeof(void *));\n\n    if (!temp)\n        return NULL;\n\n    /* adjust pointer for proper alignment and offset */\n    memblock = ALIGN_PTR(temp, alignment, offset);\n\n    /* Save the real allocation address below returned address */\n    /* so it can be found later to free. */\n    saved = SAVED_PTR(memblock);\n\n    new_padding = (char *)memblock - (char *)temp;\n\n/*\n   Memory layout of old block is as follows:\n   +-------+---------------------+-+--------------------------+-----------+\n   |  ...  | "old_padding" bytes | | ... "old_size" bytes ... |    ...    |\n   +-------+---------------------+-+--------------------------+-----------+\n           ^                     ^ ^\n           |                     | |\n        *saved               saved memblock\n\n   Memory layout of new block is as follows:\n   +-------+-----------------------------+-+----------------------+-------+\n   |  ...  |    "new_padding" bytes      | | ... "size" bytes ... |  ...  |\n   +-------+-----------------------------+-+----------------------+-------+\n           ^                             ^ ^\n           |                             | |\n          temp                       saved memblock\n\n   However, in the new block, actual data is still written as follows\n   (because it was copied by realloc):\n   +-------+---------------------+--------------------------------+-------+\n   |  ...  | "old_padding" bytes |   ... "old_size" bytes ...     |  ...  |\n   +-------+---------------------+--------------------------------+-------+\n           ^                             ^ ^\n           |                             | |\n          temp                       saved memblock\n\n   Therefore, min(old_size,size) bytes of actual data have to be moved\n   from the offset they were at in the old block (temp + old_padding),\n   to the offset they have to be in the new block (temp + new_padding == memblock).\n*/\n    if (new_padding != old_padding)\n        memmove((char *)memblock, (char *)temp + old_padding, (old_size < size) ? old_size : size);\n\n    *saved = temp;\n\n    return memblock;\n}\n\n',
     '    }\n    old_size -= old_padding;\n\n    /* Ensure data is preserved if padding block is shrinked */\n    if (alignment + sizeof(void *) < old_padding)\n    {\n        memmove(alloc_ptr, memblock, old_size);\n        old_padding = 0;\n    }\n\n    temp = realloc(alloc_ptr, size + alignment + sizeof(void *));\n    if (!temp)\n    {\n        if (!old_padding)\n        {\n            memmove(memblock, alloc_ptr, old_size);\n            *SAVED_PTR(memblock) = alloc_ptr;\n        }\n        return NULL;\n    }\n\n    /* adjust pointer for proper alignment and offset */\n    memblock = ALIGN_PTR(temp, alignment, offset);\n    new_padding = (char *)memblock - (char *)temp;\n    /* copy data to new location */\n    if (new_padding != old_padding)\n        memmove((char *)memblock, (char *)temp + old_padding, (old_size < size) ? old_size : size);\n\n    /* Save the real allocation address below returned address */\n    /* so it can be found later to free. */\n    *SAVED_PTR(memblock) = temp;\n    return memblock;\n}\n\n'),
    ('864ca426a3', 'server/sock.c',
     '            set_error( STATUS_INVALID_ADDRESS );\n            return;\n        }\n        if (unix_addr.addr.sa_family == AF_INET && !memcmp( &unix_addr.in.sin_addr, magic_loopback_addr, 4 ))\n            unix_addr.in.sin_addr.s_addr = htonl( INADDR_LOOPBACK );\n\n',
     '            set_error( STATUS_INVALID_ADDRESS );\n            return;\n        }\n        if (sock->state == SOCK_UNCONNECTED) /* clear events */\n        {\n            sock->pending_events &= ~AFD_POLL_CONNECT_ERR;\n            sock->reported_events &= ~AFD_POLL_CONNECT_ERR;\n        }\n        if (unix_addr.addr.sa_family == AF_INET && !memcmp( &unix_addr.in.sin_addr, magic_loopback_addr, 4 ))\n            unix_addr.in.sin_addr.s_addr = htonl( INADDR_LOOPBACK );\n\n'),
    ('9c62f14e69', 'dlls/kernelbase/string.c',
     '\nLPSTR WINAPI CharPrevExA(WORD codepage, const char *start, const char *ptr, DWORD flags)\n{\n    while (*start && (start < ptr))\n    {\n        LPCSTR next = CharNextExA(codepage, start, flags);\n        if (next >= ptr) break;\n        start = next;\n    }\n    return (LPSTR)start;\n}\n\nLPWSTR WINAPI CharPrevW(const WCHAR *start, const WCHAR *x)\n',
     '\nLPSTR WINAPI CharPrevExA(WORD codepage, const char *start, const char *ptr, DWORD flags)\n{\n    /* Assume that ptr is not the second byte of a DBCS pair and search backwards */\n    if (ptr <= start) return (char *)ptr;\n    if (ptr >= start + 2 && IsDBCSLeadByteEx(codepage, ptr[-2])) return (char *)(ptr - 2);\n    return (char *)(ptr - 1);\n}\n\nLPWSTR WINAPI CharPrevW(const WCHAR *start, const WCHAR *x)\n'),
    ('6987ca475f', 'dlls/ntdll/rtlstr.c',
     '                                                   BOOLEAN doalloc )\n{\n    NTSTATUS ret = STATUS_SUCCESS;\n    DWORD len = RtlUnicodeStringToAnsiSize( uni );\n\n    oem->Length = len - 1;\n    if (doalloc)\n',
     '                                                   BOOLEAN doalloc )\n{\n    NTSTATUS ret = STATUS_SUCCESS;\n    DWORD len = RtlUnicodeStringToOemSize( uni );\n\n    oem->Length = len - 1;\n    if (doalloc)\n'),
    ('d015c25d4e', 'dlls/d3dx9_36/mesh.c',
     '    mesh->num_normals = *(uint32_t *)data;\n    data += sizeof(uint32_t);\n    if (data_size < sizeof(uint32_t) * 2 + mesh->num_normals * sizeof(D3DXVECTOR3) +\n            num_face_indices * sizeof(uint32_t))\n    {\n        WARN("Truncated data (%Id bytes).\\n", data_size);\n        goto end;\n',
     '    mesh->num_normals = *(uint32_t *)data;\n    data += sizeof(uint32_t);\n    if (data_size < sizeof(uint32_t) * 2 + mesh->num_normals * sizeof(D3DXVECTOR3) +\n            mesh->num_poly_faces * sizeof(uint32_t) + num_face_indices * sizeof(uint32_t))\n    {\n        WARN("Truncated data (%Id bytes).\\n", data_size);\n        goto end;\n'),
    ('f6f8f0b79e', 'dlls/d3dx9_36/skin.c',
     '\n    if (!declaration)\n        return D3DERR_INVALIDCALL;\n    for (count = 0; declaration[count].Stream != 0xff; count++) {\n        if (declaration[count].Stream != 0) {\n            WARN("Invalid vertex element %u; contains non-zero stream %u\\n",\n                 count, declaration[count].Stream);\n',
     '\n    if (!declaration)\n        return D3DERR_INVALIDCALL;\n    for (count = 0; count < MAX_FVF_DECL_SIZE - 1 && declaration[count].Stream != 0xff; count++) {\n        if (declaration[count].Stream != 0) {\n            WARN("Invalid vertex element %u; contains non-zero stream %u\\n",\n                 count, declaration[count].Stream);\n'),
    ('f6f8f0b79e', 'dlls/d3dx9_36/skin.c',
     '        }\n    }\n    count++;\n\n    memcpy(skin->vertex_declaration, declaration, count * sizeof(*declaration));\n\n',
     '        }\n    }\n    count++;\n    if (count >= MAX_FVF_DECL_SIZE)\n    {\n        WARN("Declaration is too long, ignoring.\\n");\n        return D3D_OK;\n    }\n\n    memcpy(skin->vertex_declaration, declaration, count * sizeof(*declaration));\n\n'),
    ('8a68c4fed7', 'dlls/d3dx9_36/d3dx9_private.h',
     '{\n    DWORD index;\n\n    return BitScanReverse(&index, num - 1) ? 1u << (index + 1) : 1;\n}\n\nstruct d3dx_parameter;\n',
     '{\n    DWORD index;\n\n    return num && BitScanReverse(&index, num - 1) ? 1u << (index + 1) : 1;\n}\n\nstruct d3dx_parameter;\n'),
    ('8ab37b5ee3', 'dlls/user32/lstr.c',
     'BOOL WINAPI CharToOemBuffW( LPCWSTR s, LPSTR d, DWORD len )\n{\n    if (!s || !d) return FALSE;\n    WideCharToMultiByte( CP_OEMCP, 0, s, len, d, len, NULL, NULL );\n    return TRUE;\n}\n\n',
     'BOOL WINAPI CharToOemBuffW( LPCWSTR s, LPSTR d, DWORD len )\n{\n    if (!s || !d) return FALSE;\n    WideCharToMultiByte( CP_OEMCP, 0, s, len, d, len * 2, "_", NULL );\n    return TRUE;\n}\n\n'),
    ('415a275e38', 'dlls/kernel32/file.c',
     '\nWINE_DEFAULT_DEBUG_CHANNEL(file);\n\n/***********************************************************************\n *              create_file_OF\n *\n',
     '\nWINE_DEFAULT_DEBUG_CHANNEL(file);\n\n#define TICKSPERSEC        10000000\n#define TICKSPERMSEC       10000\n\n/***********************************************************************\n *              create_file_OF\n *\n'),
    ('415a275e38', 'dlls/kernel32/file.c',
     '    }\n    time.u.LowPart  = ft->dwLowDateTime;\n    time.u.HighPart = ft->dwHighDateTime;\n    RtlTimeToTimeFields( &time, &fields );\n    if (fields.Year < 1980)\n    {\n',
     '    }\n    time.u.LowPart  = ft->dwLowDateTime;\n    time.u.HighPart = ft->dwHighDateTime;\n\n    /* For non-zero msec round to next second. */\n    if ((time.QuadPart % TICKSPERSEC) / TICKSPERMSEC)\n        time.QuadPart += TICKSPERSEC;\n\n    /* For odd number of seconds round to next even. */\n    if ((time.QuadPart / TICKSPERSEC) % 2)\n        time.QuadPart += TICKSPERSEC;\n\n    RtlTimeToTimeFields( &time, &fields );\n    if (fields.Year < 1980)\n    {\n'),
    ('7384c8babc', 'dlls/kernelbase/string.c',
     '\nint WINAPI StrCmpNIA(const char *str, const char *cmp, int len)\n{\n    TRACE("%s, %s, %i\\n", wine_dbgstr_a(str), wine_dbgstr_a(cmp), len);\n    return CompareStringA(GetThreadLocale(), NORM_IGNORECASE, str, len, cmp, len) - CSTR_EQUAL;\n}\n\nWCHAR * WINAPI StrStrNIW(const WCHAR *str, const WCHAR *search, UINT max_len)\n',
     '\nint WINAPI StrCmpNIA(const char *str, const char *cmp, int len)\n{\n    int str_len, cmp_len;\n\n    TRACE("%s, %s, %i\\n", wine_dbgstr_a(str), wine_dbgstr_a(cmp), len);\n\n    if (!str || !cmp)\n    {\n        SetLastError(ERROR_INVALID_PARAMETER);\n        return -2;\n    }\n    if (!len) return 0;\n    str_len = strnlen(str, len - 1) + 1;\n    cmp_len = strnlen(cmp, len - 1) + 1;\n\n    return CompareStringA(GetThreadLocale(), NORM_IGNORECASE, str, str_len, cmp, cmp_len) - CSTR_EQUAL;\n}\n\nWCHAR * WINAPI StrStrNIW(const WCHAR *str, const WCHAR *search, UINT max_len)\n'),
    ('7384c8babc', 'dlls/kernelbase/string.c',
     'int WINAPI StrCmpNA(const char *str, const char *comp, int len)\n{\n    TRACE("%s, %s, %i\\n", wine_dbgstr_a(str), wine_dbgstr_a(comp), len);\n    return CompareStringA(GetThreadLocale(), 0, str, len, comp, len) - CSTR_EQUAL;\n}\n\nint WINAPI StrCmpNW(const WCHAR *str, const WCHAR *comp, int len)\n{\n    TRACE("%s, %s, %i\\n", wine_dbgstr_w(str), wine_dbgstr_w(comp), len);\n    return CompareStringW(GetThreadLocale(), 0, str, len, comp, len) - CSTR_EQUAL;\n}\n\nDWORD WINAPI StrCmpNCA(const char *str, const char *comp, int len)\n',
     'int WINAPI StrCmpNA(const char *str, const char *comp, int len)\n{\n    TRACE("%s, %s, %i\\n", wine_dbgstr_a(str), wine_dbgstr_a(comp), len);\n\n    if (!str || !comp || !len) return 0;\n    len = strnlen(str, len - 1) + 1;\n    len = strnlen(comp, len - 1) + 1;\n\n    return CompareStringA(GetThreadLocale(), 0, str, len, comp, len) - CSTR_EQUAL;\n}\n\nint WINAPI StrCmpNW(const WCHAR *str, const WCHAR *comp, int len)\n{\n    int str_len, comp_len;\n\n    TRACE("%s, %s, %i\\n", wine_dbgstr_w(str), wine_dbgstr_w(comp), len);\n\n    if (!str || !comp)\n    {\n        SetLastError(ERROR_INVALID_PARAMETER);\n        return -2;\n    }\n    if (!len) return 0;\n    str_len = wcsnlen(str, len - 1) + 1;\n    comp_len = wcsnlen(comp, len - 1) + 1;\n\n    return CompareStringW(GetThreadLocale(), 0, str, str_len, comp, comp_len) - CSTR_EQUAL;\n}\n\nDWORD WINAPI StrCmpNCA(const char *str, const char *comp, int len)\n'),
    ('7384c8babc', 'dlls/kernelbase/string.c',
     '\nint WINAPI StrCmpNIW(const WCHAR *str, const WCHAR *comp, int len)\n{\n    TRACE("%s, %s, %i\\n", wine_dbgstr_w(str), wine_dbgstr_w(comp), len);\n    return CompareStringW(GetThreadLocale(), NORM_IGNORECASE, str, len, comp, len) - CSTR_EQUAL;\n}\n\nint WINAPI StrCmpW(const WCHAR *str, const WCHAR *comp)\n',
     '\nint WINAPI StrCmpNIW(const WCHAR *str, const WCHAR *comp, int len)\n{\n    int str_len, comp_len;\n\n    TRACE("%s, %s, %i\\n", wine_dbgstr_w(str), wine_dbgstr_w(comp), len);\n\n    if (!str || !comp)\n    {\n        SetLastError(ERROR_INVALID_PARAMETER);\n        return -2;\n    }\n    if (!len) return 0;\n    str_len = wcsnlen(str, len - 1) + 1;\n    comp_len = wcsnlen(comp, len - 1) + 1;\n\n    return CompareStringW(GetThreadLocale(), NORM_IGNORECASE, str, str_len, comp, comp_len) - CSTR_EQUAL;\n}\n\nint WINAPI StrCmpW(const WCHAR *str, const WCHAR *comp)\n'),
    ('7384c8babc', 'dlls/kernelbase/string.c',
     '\nBOOL WINAPI StrIsIntlEqualA(BOOL case_sensitive, const char *str, const char *cmp, int len)\n{\n    DWORD flags;\n\n    TRACE("%d, %s, %s, %d\\n", case_sensitive, wine_dbgstr_a(str), wine_dbgstr_a(cmp), len);\n\n    /* FIXME: This flag is undocumented and unknown by our CompareString.\n     *        We need a define for it.\n     */\n',
     '\nBOOL WINAPI StrIsIntlEqualA(BOOL case_sensitive, const char *str, const char *cmp, int len)\n{\n    int str_len, cmp_len;\n    DWORD flags;\n\n    TRACE("%d, %s, %s, %d\\n", case_sensitive, wine_dbgstr_a(str), wine_dbgstr_a(cmp), len);\n\n    if (!str || !cmp)\n    {\n        SetLastError(ERROR_INVALID_PARAMETER);\n        return FALSE;\n    }\n    if (!len) return TRUE;\n    str_len = strnlen(str, len - 1) + 1;\n    cmp_len = strnlen(cmp, len - 1) + 1;\n\n    /* FIXME: This flag is undocumented and unknown by our CompareString.\n     *        We need a define for it.\n     */\n'),
    ('7384c8babc', 'dlls/kernelbase/string.c',
     '    if (!case_sensitive)\n        flags |= NORM_IGNORECASE;\n\n    return (CompareStringA(GetThreadLocale(), flags, str, len, cmp, len) == CSTR_EQUAL);\n}\n\nBOOL WINAPI StrIsIntlEqualW(BOOL case_sensitive, const WCHAR *str, const WCHAR *cmp, int len)\n{\n    DWORD flags;\n\n    TRACE("%d, %s, %s, %d\\n", case_sensitive, debugstr_w(str), debugstr_w(cmp), len);\n\n    /* FIXME: This flag is undocumented and unknown by our CompareString.\n     *        We need a define for it.\n     */\n',
     '    if (!case_sensitive)\n        flags |= NORM_IGNORECASE;\n\n    return (CompareStringA(GetThreadLocale(), flags, str, str_len, cmp, cmp_len) == CSTR_EQUAL);\n}\n\nBOOL WINAPI StrIsIntlEqualW(BOOL case_sensitive, const WCHAR *str, const WCHAR *cmp, int len)\n{\n    int str_len, cmp_len;\n    DWORD flags;\n\n    TRACE("%d, %s, %s, %d\\n", case_sensitive, debugstr_w(str), debugstr_w(cmp), len);\n\n    if (!str || !cmp)\n    {\n        SetLastError(ERROR_INVALID_PARAMETER);\n        return FALSE;\n    }\n    if (!len) return TRUE;\n    str_len = wcsnlen(str, len - 1) + 1;\n    cmp_len = wcsnlen(cmp, len - 1) + 1;\n\n    /* FIXME: This flag is undocumented and unknown by our CompareString.\n     *        We need a define for it.\n     */\n'),
    ('7384c8babc', 'dlls/kernelbase/string.c',
     '    if (!case_sensitive)\n        flags |= NORM_IGNORECASE;\n\n    return (CompareStringW(GetThreadLocale(), flags, str, len, cmp, len) == CSTR_EQUAL);\n}\n\nchar * WINAPI StrCatBuffA(char *str, const char *cat, INT max_len)\n',
     '    if (!case_sensitive)\n        flags |= NORM_IGNORECASE;\n\n    return (CompareStringW(GetThreadLocale(), flags, str, str_len, cmp, cmp_len) == CSTR_EQUAL);\n}\n\nchar * WINAPI StrCatBuffA(char *str, const char *cat, INT max_len)\n'),
    ('673e09be71', 'dlls/ntdll/path.c',
     '        ULONG retsize, bufsize = sizeof(OBJECT_NAME_INFORMATION) + size + 4 * sizeof(WCHAR);\n        OBJECT_NAME_INFORMATION *info = RtlAllocateHeap( GetProcessHeap(), 0, bufsize );\n\n        if (!(status = NtQueryObject( handle, ObjectNameInformation, info, bufsize, &retsize )))\n        {\n            ULONG len = info->Name.Length;\n            WCHAR *name = info->Name.Buffer;\n',
     '        ULONG retsize, bufsize = sizeof(OBJECT_NAME_INFORMATION) + size + 4 * sizeof(WCHAR);\n        OBJECT_NAME_INFORMATION *info = RtlAllocateHeap( GetProcessHeap(), 0, bufsize );\n\n        if (!(status = NtQueryObject( handle, ObjectNameInformation, info, bufsize, &retsize )) &&\n            info->Name.Length)\n        {\n            ULONG len = info->Name.Length;\n            WCHAR *name = info->Name.Buffer;\n'),
    ('b68ea3b878', 'dlls/xaudio2_7/xaudio_dll.c',
     '            src->effect_chain);\n    free_voice_sends(faudio_sends);\n    if(FAILED(hr)){\n        LeaveCriticalSection(&This->lock);\n        free_effect_chain(src->effect_chain);\n        return hr;\n    }\n',
     '            src->effect_chain);\n    free_voice_sends(faudio_sends);\n    if(FAILED(hr)){\n        LeaveCriticalSection(&src->lock);\n        free_effect_chain(src->effect_chain);\n        return hr;\n    }\n'),
]
TITLES = {'b68ea3b878': 'xaudio2: Release the correct lock on failure in CreateSourceVoice().', 'ebc31cfbee': 'dsound: Create independent devices for each DirectSoundCreate call.', '1aa4e4a8c3': 'ntdll: Account for read-only cookie in loader.', '66a1d04995': 'win32u: Fixed incorrect glyph outline size.', 'b4186d5764': 'msvcrt: Save all registers when calling the exception filter on i386.', 'a811297907': "msvcrt: Don't append/read BOM in fopen binary mode.", 'c5c79c0f6a': 'msvcrt: Allow changing alignment and offset in _aligned_offset_realloc.', '864ca426a3': 'server: Clear connection failure events in IOCTL_AFD_WINE_CONNECT.', '9c62f14e69': 'kernelbase: Search backwards in CharPrevExA.', '6987ca475f': 'ntdll: Fix length computation in RtlUpcaseUnicodeStringToOemString.', 'd015c25d4e': 'd3dx9/mesh: Fix normal data size validation.', 'f6f8f0b79e': "d3dx9/mesh: Don't overflow vertex declaration buffer in SetDeclaration().", '8a68c4fed7': 'd3dx9: Handle 0 argument in make_pow2().', '8ab37b5ee3': 'user32: Correct the number of bytes that CharToOemBuffW writes.', '415a275e38': 'kernel32: Improve rounding behavior in FileTimeToDosDateTime().', '7384c8babc': "kernelbase: Don't go past null in StrCmpN* or StrIsIntlEqual*.", '673e09be71': "ntdll: Ignore files that don't have a name in get_unix_full_path()."}


def main():
    root = Path(sys.argv[1])
    texts, changed, already = {}, 0, 0
    for commit, path, old, new in HUNKS:
        t = texts.get(path)
        if t is None:
            t = (root / path).read_text()
        if t.count(old) == 1:
            t = t.replace(old, new)
            changed += 1
        elif new in t and old not in t:
            already += 1
        else:
            sys.exit(f"patch-wine-upstream-fixes: {commit} ({TITLES[commit]}) does not apply to {path} (anchor moved)")
        texts[path] = t
    for path, t in texts.items():   # written only when every hunk applied or was already in
        f = root / path
        if f.read_text() != t:
            f.write_text(t)
    if changed == 0:
        print("patch-wine-upstream-fixes: already applied")
    else:
        n = len(set(c for c, *_ in HUNKS))
        print(f"patch-wine-upstream-fixes: applied ({changed} hunks of {n} upstream fixes; {already} already in)")


if __name__ == "__main__":
    main()
