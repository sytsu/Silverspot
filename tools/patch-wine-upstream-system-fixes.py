#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): forty-one upstream Wine fixes for networking, TLS and crypto, OLE automation and kernelbase.
"""Upstream Wine fixes (the code is upstream Wine's, LGPL-2.1-or-later like the files it goes into), hunk by hunk, verbatim; no switch.

The fifth batch, after tools/patch-wine-upstream-runtime-fixes.py: upstream commits since Wine 11.4 for winhttp, wininet, urlmon,
iphlpapi, dnsapi, crypt32, rsaenh, ncrypt, secur32 and msv1_0 (PE side only), sechost, ole32, oleaut32, shell32 and kernelbase that
carry no Wine-Bug line (docs/silverspot/wine-upstream.md). Launchers, store front ends, online games and anything that formats
VARIANTs (VB-style scripting, many old games' tools) use them. Each hunk was rebuilt against the tree as the four earlier batches leave
it; what it removes and adds is upstream's, line for line.

Where it reaches: the i386 farm only (32-bit games and launchers); the files are put back after it. The 64-bit DLLs are committed
binaries, and none of these is built by the extra-DLL step.

Taken (commit: what it fixes):
  020d0e36c4  winhttp: QueryDataAvailable reports no data for a response whose content length is zero
  35b1e7eb9a  schannel: DecryptMessage reports the right missing size for an incomplete TLS record
  8060d2d91d  kernelbase: GetModuleFileName terminates a truncated name as Windows does
  4781a7128e  iphlpapi: no out-of-bounds read when the machine has no network interface
  199ef80eb0+863ffbe877  oleaut32: VarImp with a NULL and a CY or DATE operand (one unit: the second rewrites the first's lines)
  cb3de0f05b  wininet: HTTP authorization does not leak its input buffer
  c031c7a265  kernelbase: OutputDebugStringW(NULL) does not crash
  ad7a877df2  shell32: no backslash added after the Documents folder's display path
  84f282bd2a  rsaenh: the provider type is reported for the container's personality
  73e1322a1c  msv1_0: NTLM AcceptLsaModeContext returns a token buffer
  3f4bff72fa  urlmon: URLDownloadToCacheFileA passes its length in characters, and the W function leaves room for the null
  349d6af5b5  crypt32: CryptRegisterOIDInfo accepts the larger CRYPT_OID_INFO with extra fields
  cfff3d00fb  crypt32: base64 output has no stray line separator
  df71145f22  winhttp: finished_reading cannot overflow its buffer
  0aabb19436  winhttp: URL escaping returns the right length for a null-terminated component
  a1cc1b9c98  winhttp: a failed allocation in add_domain is caught (cookies)
  cb47d15fc2  oleaut32: SafeArrayGetElement checks the right allocation
  777485c3f5  oleaut32: UI8/I8 to UI2 conversion uses the right types
  3e48860db4  oleaut32: VarSub between two UI1 values uses the right fields
  703ae78590  schannel: no leak on the error path of ensure_remote_cert
  c034186e97  schannel: no leak on the error path of get_key_container_path
  e240785fcb  secur32: the ANSI package info copies the comment with its own length
  eb4d67e498  sechost: ConvertStringSidToSid does not read past a string shorter than two characters
  f8b1ce3c42  oleaut32: VarFormatPercent compares the last character correctly
  01599743e2  ole32: DoDragDrop without OleInitialize returns CO_E_NOTINITIALIZED instead of an uninitialised value
  4220de1c29  oleaut32: VARIANT_FormatString uses the right size
  f8ca33aab8  oleaut32: FmtMediumTime gets the right buffer size
  68302741b2  dnsapi: DnsRecordCopyEx sets the copied record's data length correctly
  1b0c0e3b41  rsaenh: an HMAC with an unknown hash algorithm is refused instead of used
  f16ee9c3ea  ncrypt: NCRYPT_PROVIDER_HANDLE_PROPERTY cannot be set
  f6317153b1  oleaut32: VariantTimeToSystemTime does not round the last second of the last day past the maximum date
  bf9b5e567c  crypt32: no return from inside a __TRY block (Wine's __TRY needs its __ENDTRY to unregister the handler)
  244a31a814  kernelbase: SHRegGetUSValueW with NULL data or length, as on Windows
  70b5903fde  wininet: HttpSendRequestExA converts its buffers with the right sizes
  c1f55d60f3  wininet: the URL cache stores the sync time in its own field
  a5ea938598  winhttp: the response stream's Read accepts a NULL count
  d52e2c87ae  winhttp: a failed allocation in insert_header is caught
  087af9aff4  winhttp: BSTR out parameters are left alone on error
  99b764e094  winhttp: a redirect's URL is terminated correctly
  5df2ef62da  crypt32: a root certificate that fails to be added is skipped, not counted

Left out after a try on that tree: eef8e97dd3 (crypt32 chain), a48b1ff36b, fd4f05012d, 93ef2498b3, 6f5922a916, eff89ef29c and
d7f953859d (winhttp), the five iertutil URI fixes, f43cb2df17, 97fb9f9ad8 and f3770adbd1 (bcrypt), e9ab7a9d63 (crypt32 containers),
95b5a111cb, c9d2b5d34f and 770f0b9c7b (secur32), d6086ff34c (rsaenh) and 2020261203 (ncrypt): their context is not in the pin.
08bdb1dcdd allocates with VirtualAlloc what the pin's LsaFreeReturnBuffer frees with free(), and 558b407d2f relies on later LSA
changes, so both stay out. bf2a7ffd7a, f4a9724c89, df5c23cc34 and 1170e76ca5 change unix-side code. f7ddcd148f (a public header),
0c3635270b (GetUserNameW rewritten), f0021d7919, 00580f7d6b (behaviour changes), 46b4efbb47, c71e441de3 and 684e847754 (their rebuilt
hunks did not match upstream's line for line) and 62fdad0b6d (a trace) are not taken.

Idempotent: a hunk whose new text is in and old text out counts as already in. A commit whose hunk does not apply is left out with a
warning, and the others still go in. Usage: patch-wine-upstream-system-fixes.py WINE-ROOT"""
from pathlib import Path
import sys

HUNKS = [
    ('020d0e36c4', 'dlls/winhttp/request.c',
     '{\n    DWORD ret = ERROR_SUCCESS, count = 0;\n\n    if (end_of_read_data( request )) goto done;\n\n    if (!(count = query_data_ready( request )))\n    {\n',
     '{\n    DWORD ret = ERROR_SUCCESS, count = 0;\n\n    if (!request->content_length || end_of_read_data( request )) goto done;\n\n    if (!(count = query_data_ready( request )))\n    {\n'),
    ('35b1e7eb9a', 'dlls/secur32/schannel.c',
     'static SECURITY_STATUS SEC_ENTRY schan_DecryptMessage(PCtxtHandle context_handle,\n        PSecBufferDesc message, ULONG message_seq_no, PULONG quality)\n{\n    SECURITY_STATUS status = SEC_E_OK;\n    struct schan_context *ctx;\n    struct recv_params params;\n    SecBuffer *buffer;\n    SIZE_T data_size;\n    char *data;\n    unsigned expected_size;\n    ULONG received = 0;\n    int idx;\n    unsigned char *buf_ptr;\n',
     'static SECURITY_STATUS SEC_ENTRY schan_DecryptMessage(PCtxtHandle context_handle,\n        PSecBufferDesc message, ULONG message_seq_no, PULONG quality)\n{\n    unsigned expected_size, remaining_size;\n    SECURITY_STATUS status = SEC_E_OK;\n    struct schan_context *ctx;\n    struct recv_params params;\n    SecBuffer *buffer;\n    SIZE_T data_size;\n    char *data;\n    ULONG received = 0;\n    int idx;\n    unsigned char *buf_ptr;\n'),
    ('35b1e7eb9a', 'dlls/secur32/schannel.c',
     '    {\n        TRACE("Expected %u bytes, but buffer only contains %lu bytes\\n", expected_size, buffer->cbBuffer);\n        buffer->BufferType = SECBUFFER_MISSING;\n        buffer->cbBuffer = expected_size - buffer->cbBuffer;\n\n        /* This is a bit weird, but windows does it too */\n        idx = schan_find_sec_buffer_idx(message, 0, SECBUFFER_EMPTY);\n        buffer = &message->pBuffers[idx];\n        buffer->BufferType = SECBUFFER_MISSING;\n        buffer->cbBuffer = expected_size - buffer->cbBuffer;\n\n        TRACE("Returning SEC_E_INCOMPLETE_MESSAGE\\n");\n        return SEC_E_INCOMPLETE_MESSAGE;\n',
     '    {\n        TRACE("Expected %u bytes, but buffer only contains %lu bytes\\n", expected_size, buffer->cbBuffer);\n        buffer->BufferType = SECBUFFER_MISSING;\n        buffer->cbBuffer = remaining_size = expected_size - buffer->cbBuffer;\n\n        /* This is a bit weird, but windows does it too */\n        idx = schan_find_sec_buffer_idx(message, 0, SECBUFFER_EMPTY);\n        buffer = &message->pBuffers[idx];\n        buffer->BufferType = SECBUFFER_MISSING;\n        buffer->cbBuffer = remaining_size;\n\n        TRACE("Returning SEC_E_INCOMPLETE_MESSAGE\\n");\n        return SEC_E_INCOMPLETE_MESSAGE;\n'),
    ('8060d2d91d', 'dlls/kernelbase/loader.c',
     '    name.Buffer = filename;\n    name.MaximumLength = min( size, UNICODE_STRING_MAX_CHARS ) * sizeof(WCHAR);\n    status = LdrGetDllFullName( module, &name );\n    if (!status || status == STATUS_BUFFER_TOO_SMALL) len = name.Length / sizeof(WCHAR);\n    SetLastError( RtlNtStatusToDosError( status ));\ndone:\n    TRACE( "%s\\n", debugstr_wn(filename, len) );\n',
     '    name.Buffer = filename;\n    name.MaximumLength = min( size, UNICODE_STRING_MAX_CHARS ) * sizeof(WCHAR);\n    status = LdrGetDllFullName( module, &name );\n    if (!status || status == STATUS_BUFFER_TOO_SMALL)\n    {\n        len = name.Length / sizeof(WCHAR);\n        /* LdrGetDllFullName calls RtlCopyUnicodeString which should terminate\n           if there\'s space, otherwise: */\n        if (status == STATUS_BUFFER_TOO_SMALL && size > 0)\n            filename[size - 1] = 0;\n    }\n    SetLastError( RtlNtStatusToDosError( status ));\ndone:\n    TRACE( "%s\\n", debugstr_wn(filename, len) );\n'),
    ('4781a7128e', 'dlls/iphlpapi/iphlpapi_main.c',
     '\nstatic DWORD adapters_addresses_alloc( ULONG family, ULONG flags, IP_ADAPTER_ADDRESSES **info, ULONG *count )\n{\n    IP_ADAPTER_ADDRESSES *aa;\n    NET_LUID *luids;\n    struct nsi_ndis_ifinfo_rw *rw;\n    struct nsi_ndis_ifinfo_dynamic *dyn;\n',
     '\nstatic DWORD adapters_addresses_alloc( ULONG family, ULONG flags, IP_ADAPTER_ADDRESSES **info, ULONG *count )\n{\n    IP_ADAPTER_ADDRESSES *aa = NULL;\n    NET_LUID *luids;\n    struct nsi_ndis_ifinfo_rw *rw;\n    struct nsi_ndis_ifinfo_dynamic *dyn;\n'),
    ('4781a7128e', 'dlls/iphlpapi/iphlpapi_main.c',
     '                                  (void **)&rw, sizeof(*rw), (void **)&dyn, sizeof(*dyn),\n                                  (void **)&stat, sizeof(*stat), count, 0 );\n    if (err) return err;\n\n    needed = *count * (sizeof(*aa) + ((CHARS_IN_GUID + 1) & ~1) + sizeof(stat->descr.String));\n    needed += *count * sizeof(rw->alias.String); /* GAA_FLAG_SKIP_FRIENDLY_NAME is ignored */\n',
     '                                  (void **)&rw, sizeof(*rw), (void **)&dyn, sizeof(*dyn),\n                                  (void **)&stat, sizeof(*stat), count, 0 );\n    if (err) return err;\n\n    if (!*count)\n    {\n        err = ERROR_NO_DATA;\n        goto err;\n    }\n\n    needed = *count * (sizeof(*aa) + ((CHARS_IN_GUID + 1) & ~1) + sizeof(stat->descr.String));\n    needed += *count * sizeof(rw->alias.String); /* GAA_FLAG_SKIP_FRIENDLY_NAME is ignored */\n'),
    ('199ef80eb0+863ffbe877', 'dlls/oleaut32/variant.c',
     '        case VT_BOOL:   if (V_BOOL(left) == VARIANT_TRUE) resvt = VT_NULL; break;\n        case VT_R4:     if (V_R4(left) == -1.0) resvt = VT_NULL; break;\n        case VT_R8:     if (V_R8(left) == -1.0) resvt = VT_NULL; break;\n        case VT_CY:     if (V_CY(left).int64 == -1) resvt = VT_NULL; break;\n        case VT_DECIMAL:\n            if (V_DECIMAL(left).Hi32 == 0xffffffff)\n                resvt = VT_NULL;\n',
     '        case VT_BOOL:   if (V_BOOL(left) == VARIANT_TRUE) resvt = VT_NULL; break;\n        case VT_R4:     if (V_R4(left) == -1.0) resvt = VT_NULL; break;\n        case VT_R8:     if (V_R8(left) == -1.0) resvt = VT_NULL; break;\n        case VT_DATE:   if (V_DATE(left) == -1.0) resvt = VT_NULL; break;\n        /* VT_CY stores values scaled by 10000, so -1 is -10000 in .int64. */\n        case VT_CY:     if (V_CY(left).int64 == -10000) resvt = VT_NULL; break;\n        case VT_DECIMAL:\n            if (V_DECIMAL(left).Hi32 == 0xffffffff)\n                resvt = VT_NULL;\n'),
    ('cb3de0f05b', 'dlls/wininet/http.c',
     '                                                in.pvBuffer ? &in_desc : NULL,\n                                                0, &pAuthInfo->ctx, &out_desc,\n                                                &pAuthInfo->attr, &pAuthInfo->exp);\n        if (sec_status == SEC_E_OK)\n        {\n            pAuthInfo->finished = TRUE;\n',
     '                                                in.pvBuffer ? &in_desc : NULL,\n                                                0, &pAuthInfo->ctx, &out_desc,\n                                                &pAuthInfo->attr, &pAuthInfo->exp);\n        free(in.pvBuffer);\n        if (sec_status == SEC_E_OK)\n        {\n            pAuthInfo->finished = TRUE;\n'),
    ('c031c7a265', 'dlls/kernelbase/debug.c',
     '    STRING strA;\n\n    WARN( "%s\\n", debugstr_w(str) );\n\n    RtlInitUnicodeString( &strW, str );\n    if (!RtlUnicodeStringToAnsiString( &strA, &strW, TRUE ))\n',
     '    STRING strA;\n\n    WARN( "%s\\n", debugstr_w(str) );\n    if (!str) return;\n\n    RtlInitUnicodeString( &strW, str );\n    if (!RtlUnicodeStringToAnsiString( &strA, &strW, TRUE ))\n'),
    ('ad7a877df2', 'dlls/shell32/shfldr_fs.c',
     '        if (IsEqualCLSID( This->pclsid, &CLSID_MyDocuments ))\n        {\n            if (!SHGetSpecialFolderPathW( 0, wszTemp, CSIDL_PERSONAL, FALSE )) return E_FAIL;\n            PathAddBackslashW( wszTemp );\n        }\n        else lstrcpyW( wszTemp, L"\\\\\\\\?\\\\unix\\\\" );\n    }\n',
     '        if (IsEqualCLSID( This->pclsid, &CLSID_MyDocuments ))\n        {\n            if (!SHGetSpecialFolderPathW( 0, wszTemp, CSIDL_PERSONAL, FALSE )) return E_FAIL;\n        }\n        else lstrcpyW( wszTemp, L"\\\\\\\\?\\\\unix\\\\" );\n    }\n'),
    ('84f282bd2a', 'dlls/rsaenh/rsaenh.c',
     '                              strlen(pKeyContainer->szProvName)+1);\n\n        case PP_PROVTYPE:\n            dwTemp = PROV_RSA_FULL;\n            return copy_param(pbData, pdwDataLen, (const BYTE*)&dwTemp, sizeof(dwTemp));\n\n        case PP_KEYSPEC:\n',
     '                              strlen(pKeyContainer->szProvName)+1);\n\n        case PP_PROVTYPE:\n            switch (pKeyContainer->dwPersonality) {\n            case RSAENH_PERSONALITY_SCHANNEL: dwTemp = PROV_RSA_SCHANNEL; break;\n            case RSAENH_PERSONALITY_AES:      dwTemp = PROV_RSA_AES; break;\n            default:                          dwTemp = PROV_RSA_FULL; break;\n            }\n            return copy_param(pbData, pdwDataLen, (const BYTE*)&dwTemp, sizeof(dwTemp));\n\n        case PP_KEYSPEC:\n'),
    ('73e1322a1c', 'dlls/msv1_0/main.c',
     '            goto done;\n        }\n        output->pBuffers[0].cbBuffer = bin_len;\n        output->pBuffers[0].BufferType = SECBUFFER_DATA;\n        memcpy( output->pBuffers[0].pvBuffer, bin, bin_len );\n\n        *new_ctx_handle = (LSA_SEC_HANDLE)ctx;\n',
     '            goto done;\n        }\n        output->pBuffers[0].cbBuffer = bin_len;\n        output->pBuffers[0].BufferType = SECBUFFER_TOKEN;\n        memcpy( output->pBuffers[0].pvBuffer, bin, bin_len );\n\n        *new_ctx_handle = (LSA_SEC_HANDLE)ctx;\n'),
    ('3f4bff72fa', 'dlls/urlmon/umon.c',
     '    if(szFileName)\n        file_name = malloc(dwBufLength * sizeof(WCHAR));\n\n    hres = URLDownloadToCacheFileW(lpUnkCaller, url, file_name, dwBufLength*sizeof(WCHAR),\n            dwReserved, pBSC);\n\n    if(SUCCEEDED(hres) && file_name)\n',
     '    if(szFileName)\n        file_name = malloc(dwBufLength * sizeof(WCHAR));\n\n    hres = URLDownloadToCacheFileW(lpUnkCaller, url, file_name, dwBufLength,\n            dwReserved, pBSC);\n\n    if(SUCCEEDED(hres) && file_name)\n'),
    ('3f4bff72fa', 'dlls/urlmon/umon.c',
     '                              header, sizeof(header), NULL, NULL))\n        return E_FAIL;\n\n    if (lstrlenW(cache_path) > dwBufLength)\n        return E_OUTOFMEMORY;\n\n    lstrcpyW(szFileName, cache_path);\n',
     '                              header, sizeof(header), NULL, NULL))\n        return E_FAIL;\n\n    if (lstrlenW(cache_path) + 1 > dwBufLength)\n        return E_OUTOFMEMORY;\n\n    lstrcpyW(szFileName, cache_path);\n'),
    ('349d6af5b5', 'dlls/crypt32/oid.c',
     '    char *key_name;\n    HKEY root = 0, key = 0;\n    DWORD err;\n\n    TRACE("(%p, %lx)\\n", info, flags );\n\n    if (!info || info->cbSize != sizeof(*info) || !info->pszOID)\n    {\n        SetLastError(E_INVALIDARG);\n        return FALSE;\n    }\n\n    if (!info->dwGroupId) return TRUE;\n',
     '    char *key_name;\n    HKEY root = 0, key = 0;\n    DWORD err;\n    CRYPT_OID_INFO info_copy = {0};\n\n    TRACE("(%p, %lx)\\n", info, flags );\n\n    if (!info || !info->pszOID)\n    {\n        SetLastError(E_INVALIDARG);\n        return FALSE;\n    }\n\n    if (info->cbSize != sizeof(*info)) {\n#ifdef CRYPT_OID_INFO_HAS_EXTRA_FIELDS\n        if (info->cbSize == sizeof(CRYPT_OID_INFO) - sizeof(LPWSTR) * 2) {\n            memcpy(&info_copy, info, sizeof(CRYPT_OID_INFO) - sizeof(LPWSTR) * 2);\n            info_copy.cbSize = sizeof(CRYPT_OID_INFO);\n            info = &info_copy;\n        }\n        else\n#endif\n        {\n            SetLastError(E_INVALIDARG);\n            return FALSE;\n        }\n    }\n\n    if (!info->dwGroupId) return TRUE;\n'),
    ('cfff3d00fb', 'dlls/crypt32/base64.c',
     '            ptr += stradd(ptr, end, chunk, 4);\n            break;\n    }\n    ptr += stradd(ptr, end, sep, strlen(sep));\n\n    return ptr - out_buf;\n}\n',
     '            ptr += stradd(ptr, end, chunk, 4);\n            break;\n    }\n    if (pad_bytes || i % 64)\n        ptr += stradd(ptr, end, sep, strlen(sep));\n\n    return ptr - out_buf;\n}\n'),
    ('cfff3d00fb', 'dlls/crypt32/base64.c',
     "            *ptr++ = '=';\n            break;\n    }\n    lstrcpyW(ptr, sep);\n\n    return ERROR_SUCCESS;\n}\n",
     "            *ptr++ = '=';\n            break;\n    }\n    if (pad_bytes || i % 64)\n        lstrcpyW(ptr, sep);\n\n    return ERROR_SUCCESS;\n}\n"),
    ('df71145f22', 'dlls/winhttp/request.c',
     '\nstatic void finished_reading( struct request *request )\n{\n    BOOL close = FALSE, close_request_headers;\n    WCHAR connection[20];\n    DWORD size = sizeof(connection);\n\n    if (!request->netconn) return;\n\n    if (request->netconn->socket == -1) close = TRUE;\n    else if (request->hdr.disable_flags & WINHTTP_DISABLE_KEEP_ALIVE) close = TRUE;\n    else if (!query_headers( request, WINHTTP_QUERY_CONNECTION, NULL, connection, &size, NULL ) ||\n             !query_headers( request, WINHTTP_QUERY_PROXY_CONNECTION, NULL, connection, &size, NULL ))\n    {\n        if (!wcsicmp( connection, L"close" )) close = TRUE;\n    }\n    else if (!wcscmp( request->version, L"HTTP/1.0" )) close = TRUE;\n\n    size = sizeof(connection);\n    close_request_headers =\n            (!query_headers( request, WINHTTP_QUERY_CONNECTION | WINHTTP_QUERY_FLAG_REQUEST_HEADERS, NULL, connection, &size, NULL )\n             || !query_headers( request, WINHTTP_QUERY_PROXY_CONNECTION | WINHTTP_QUERY_FLAG_REQUEST_HEADERS, NULL, connection, &size, NULL ))\n             && !wcsicmp( connection, L"close" );\n    if (close || close_request_headers)\n    {\n        if (close_request_headers) send_callback( &request->hdr, WINHTTP_CALLBACK_STATUS_CLOSING_CONNECTION, 0, 0 );\n        netconn_release( request->netconn );\n        if (close_request_headers) send_callback( &request->hdr, WINHTTP_CALLBACK_STATUS_CONNECTION_CLOSED, 0, 0 );\n    }\n    else\n        cache_connection( request->netconn );\n    request->netconn = NULL;\n}\n\n',
     '\nstatic void finished_reading( struct request *request )\n{\n    BOOL close = FALSE, close_request_headers = FALSE;\n    WCHAR connection[20];\n    DWORD size = sizeof(connection), size2 = size;\n\n    if (!request->netconn) return;\n\n    if (request->netconn->socket == -1) close = TRUE;\n    else if (request->hdr.disable_flags & WINHTTP_DISABLE_KEEP_ALIVE) close = TRUE;\n    else if (!query_headers( request, WINHTTP_QUERY_CONNECTION, NULL, connection, &size, NULL ) ||\n             !query_headers( request, WINHTTP_QUERY_PROXY_CONNECTION, NULL, connection, &size2, NULL ))\n    {\n        if (!wcsicmp( connection, L"close" )) close = TRUE;\n    }\n    else if (!wcscmp( request->version, L"HTTP/1.0" )) close = TRUE;\n\n    size = size2 = sizeof(connection);\n    if (!query_headers( request, WINHTTP_QUERY_CONNECTION | WINHTTP_QUERY_FLAG_REQUEST_HEADERS, NULL, connection, &size, NULL ) ||\n        !query_headers( request, WINHTTP_QUERY_PROXY_CONNECTION | WINHTTP_QUERY_FLAG_REQUEST_HEADERS, NULL, connection, &size2, NULL ))\n    {\n        if (!wcsicmp( connection, L"close" )) close_request_headers = TRUE;\n    }\n\n    if (close || close_request_headers)\n    {\n        if (close_request_headers) send_callback( &request->hdr, WINHTTP_CALLBACK_STATUS_CLOSING_CONNECTION, 0, 0 );\n        netconn_release( request->netconn );\n        if (close_request_headers) send_callback( &request->hdr, WINHTTP_CALLBACK_STATUS_CONNECTION_CLOSED, 0, 0 );\n    }\n    else cache_connection( request->netconn );\n    request->netconn = NULL;\n}\n\n'),
    ('0aabb19436', 'dlls/winhttp/url.c',
     '    return FALSE;\n}\n\nstatic DWORD get_comp_length( DWORD len, DWORD flags, WCHAR *comp )\n{\n    DWORD ret;\n    unsigned int i;\n\n    ret = len ? len : lstrlenW( comp );\n    if (!(flags & ICU_ESCAPE)) return ret;\n    for (i = 0; i < len; i++) if (need_escape( comp[i] )) ret += 2;\n    return ret;\n}\n',
     '    return FALSE;\n}\n\nstatic DWORD get_comp_length( DWORD len, DWORD flags, const WCHAR *comp )\n{\n    DWORD ret, i;\n\n    if (!len) len = wcslen( comp );\n    if (!(flags & ICU_ESCAPE)) return len;\n\n    ret = len;\n    for (i = 0; i < len; i++) if (need_escape( comp[i] )) ret += 2;\n    return ret;\n}\n'),
    ('a1cc1b9c98', 'dlls/winhttp/cookie.c',
     '    list_init( &domain->entry );\n    list_init( &domain->cookies );\n\n    domain->name = wcsdup( name );\n    list_add_tail( &session->cookie_cache, &domain->entry );\n\n    TRACE("%s\\n", debugstr_w(domain->name));\n',
     '    list_init( &domain->entry );\n    list_init( &domain->cookies );\n\n    if (!(domain->name = wcsdup( name )))\n    {\n        free( domain );\n        return NULL;\n    }\n    list_add_tail( &session->cookie_cache, &domain->entry );\n\n    TRACE("%s\\n", debugstr_w(domain->name));\n'),
    ('cb47d15fc2', 'dlls/oleaut32/safearray.c',
     '        if (*lpBstr)\n        {\n          *lpDest = SysAllocStringByteLen((char*)*lpBstr, SysStringByteLen(*lpBstr));\n          if (!*lpBstr)\n            hRet = E_OUTOFMEMORY;\n        }\n        else\n',
     '        if (*lpBstr)\n        {\n          *lpDest = SysAllocStringByteLen((char*)*lpBstr, SysStringByteLen(*lpBstr));\n          if (!*lpDest)\n            hRet = E_OUTOFMEMORY;\n        }\n        else\n'),
    ('777485c3f5', 'dlls/oleaut32/variant.c',
     '    case VT_I4:       return VarUI2FromI4(V_I4(ps), &V_UI2(pd));\n    case VT_UI1:      return VarUI2FromUI1(V_UI1(ps), &V_UI2(pd));\n    case VT_UI4:      return VarUI2FromUI4(V_UI4(ps), &V_UI2(pd));\n    case VT_I8:       return VarUI4FromI8(V_I8(ps), &V_UI4(pd));\n    case VT_UI8:      return VarUI4FromUI8(V_UI8(ps), &V_UI4(pd));\n    case VT_R4:       return VarUI2FromR4(V_R4(ps), &V_UI2(pd));\n    case VT_R8:       return VarUI2FromR8(V_R8(ps), &V_UI2(pd));\n    case VT_DATE:     return VarUI2FromDate(V_DATE(ps), &V_UI2(pd));\n',
     '    case VT_I4:       return VarUI2FromI4(V_I4(ps), &V_UI2(pd));\n    case VT_UI1:      return VarUI2FromUI1(V_UI1(ps), &V_UI2(pd));\n    case VT_UI4:      return VarUI2FromUI4(V_UI4(ps), &V_UI2(pd));\n    case VT_I8:       return VarUI2FromI8(V_I8(ps), &V_UI2(pd));\n    case VT_UI8:      return VarUI2FromUI8(V_UI8(ps), &V_UI2(pd));\n    case VT_R4:       return VarUI2FromR4(V_R4(ps), &V_UI2(pd));\n    case VT_R8:       return VarUI2FromR8(V_R8(ps), &V_UI2(pd));\n    case VT_DATE:     return VarUI2FromDate(V_DATE(ps), &V_UI2(pd));\n'),
    ('3e48860db4', 'dlls/oleaut32/variant.c',
     '    V_I2(result) = V_I2(&lv) - V_I2(&rv);\n    break;\n    case VT_UI1:\n    V_UI1(result) = V_UI2(&lv) - V_UI1(&rv);\n    break;\n    case VT_R8:\n    V_R8(result) = V_R8(&lv) - V_R8(&rv);\n',
     '    V_I2(result) = V_I2(&lv) - V_I2(&rv);\n    break;\n    case VT_UI1:\n    V_UI1(result) = V_UI1(&lv) - V_UI1(&rv);\n    break;\n    case VT_R8:\n    V_R8(result) = V_R8(&lv) - V_R8(&rv);\n'),
    ('703ae78590', 'dlls/secur32/schannel.c',
     '            if (!CertAddEncodedCertificateToStore(store, X509_ASN_ENCODING, blob, sizes[i],\n                    CERT_STORE_ADD_REPLACE_EXISTING, i ? NULL : &cert))\n            {\n                if (i) CertFreeCertificateContext(cert);\n                return GetLastError();\n            }\n            blob += sizes[i];\n        }\n',
     '            if (!CertAddEncodedCertificateToStore(store, X509_ASN_ENCODING, blob, sizes[i],\n                    CERT_STORE_ADD_REPLACE_EXISTING, i ? NULL : &cert))\n            {\n                status = GetLastError();\n                if (i) CertFreeCertificateContext(cert);\n                free(params.buffer);\n                CertCloseStore(store, 0);\n                return status;\n            }\n            blob += sizes[i];\n        }\n'),
    ('c034186e97', 'dlls/secur32/schannel.c',
     '        char *str;\n        if (!CryptGetProvParam(keyctx.hCryptProv, PP_CONTAINER, NULL, &size, 0)) return NULL;\n        if (!(str = malloc(size))) return NULL;\n        if (!CryptGetProvParam(keyctx.hCryptProv, PP_CONTAINER, (BYTE *)str, &size, 0)) return NULL;\n\n        len = MultiByteToWideChar(CP_ACP, 0, str, -1, NULL, 0);\n        if (!(ret = malloc(sizeof(L"Software\\\\Wine\\\\Crypto\\\\RSA\\\\") + len * sizeof(WCHAR))))\n',
     '        char *str;\n        if (!CryptGetProvParam(keyctx.hCryptProv, PP_CONTAINER, NULL, &size, 0)) return NULL;\n        if (!(str = malloc(size))) return NULL;\n        if (!CryptGetProvParam(keyctx.hCryptProv, PP_CONTAINER, (BYTE *)str, &size, 0))\n        {\n            free(str);\n            return NULL;\n        }\n\n        len = MultiByteToWideChar(CP_ACP, 0, str, -1, NULL, 0);\n        if (!(ret = malloc(sizeof(L"Software\\\\Wine\\\\Crypto\\\\RSA\\\\") + len * sizeof(WCHAR))))\n'),
    ('e240785fcb', 'dlls/secur32/thunks.c',
     '            if (infoW->Comment)\n            {\n                ret->Comment = nextString;\n                WideCharToMultiByte(CP_ACP, 0, infoW->Comment, -1, nextString, nameLen, NULL, NULL);\n            }\n            else\n                ret->Comment = NULL;\n',
     '            if (infoW->Comment)\n            {\n                ret->Comment = nextString;\n                WideCharToMultiByte(CP_ACP, 0, infoW->Comment, -1, nextString, commentLen, NULL, NULL);\n            }\n            else\n                ret->Comment = NULL;\n'),
    ('eb4d67e498', 'dlls/sechost/security.c',
     "    while (*string == ' ')\n        string++;\n\n    *size = get_sid_size( string, end );\n    if (!pisid) /* Simply compute the size */\n        return TRUE;\n",
     "    while (*string == ' ')\n        string++;\n\n    if (!string[0] || !string[1])\n    {\n        SetLastError( ERROR_INVALID_SID );\n        return FALSE;\n    }\n\n    *size = get_sid_size( string, end );\n    if (!pisid) /* Simply compute the size */\n        return TRUE;\n"),
    ('f8b1ce3c42', 'dlls/oleaut32/varformat.c',
     "      if (SUCCEEDED(hRet))\n      {\n        DWORD dwLen = lstrlenW(*pbstrOut);\n        BOOL bBracket = (*pbstrOut)[dwLen] == ')';\n\n        dwLen -= bBracket;\n        memcpy(buff, *pbstrOut, dwLen * sizeof(WCHAR));\n",
     "      if (SUCCEEDED(hRet))\n      {\n        DWORD dwLen = lstrlenW(*pbstrOut);\n        BOOL bBracket = (*pbstrOut)[dwLen - 1] == ')';\n\n        dwLen -= bBracket;\n        memcpy(buff, *pbstrOut, dwLen * sizeof(WCHAR));\n"),
    ('01599743e2', 'dlls/ole32/ole2.c',
     '  HCURSOR         cursor;\n\n  TRACE("%p, %p, %#lx, %p.\\n", pDataObject, pDropSource, dwOKEffect, pdwEffect);\n\n  if (!pDataObject || !pDropSource || !pdwEffect)\n      return E_INVALIDARG;\n',
     '  HCURSOR         cursor;\n\n  TRACE("%p, %p, %#lx, %p.\\n", pDataObject, pDropSource, dwOKEffect, pdwEffect);\n\n  if (!COM_CurrentInfo()->ole_inits)\n      return CO_E_NOTINITIALIZED;\n\n  if (!pDataObject || !pDropSource || !pdwEffect)\n      return E_INVALIDARG;\n'),
    ('4220de1c29', 'dlls/oleaut32/varformat.c',
     '  if ((strHeader->flags & (FMT_FLAG_LT|FMT_FLAG_GT)) == FMT_FLAG_GT)\n    bUpper = TRUE;\n  blanks_first = strHeader->copy_chars - lstrlenW(pSrc);\n  pToken = (const BYTE*)strHeader + sizeof(FMT_DATE_HEADER);\n\n  while (*pToken != FMT_GEN_END)\n  {\n',
     '  if ((strHeader->flags & (FMT_FLAG_LT|FMT_FLAG_GT)) == FMT_FLAG_GT)\n    bUpper = TRUE;\n  blanks_first = strHeader->copy_chars - lstrlenW(pSrc);\n  pToken = (const BYTE*)strHeader + sizeof(FMT_STRING_HEADER);\n\n  while (*pToken != FMT_GEN_END)\n  {\n'),
    ('f8ca33aab8', 'dlls/oleaut32/varformat.c',
     '\nstatic const BYTE fmtLongTime[0x0d] =\n{\n  0x0a,FMT_TYPE_DATE,sizeof(FMT_SHORT_HEADER),\n  0x0,0x0,0x0,0x0,0x0,\n  FMT_DATE_TIME_SYS,FMT_GEN_END\n};\n',
     '\nstatic const BYTE fmtLongTime[0x0d] =\n{\n  0x0d,FMT_TYPE_DATE,sizeof(FMT_SHORT_HEADER),\n  0x0,0x0,0x0,0x0,0x0,\n  FMT_DATE_TIME_SYS,FMT_GEN_END\n};\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '                goto error;\n            }\n        }\n        break;\n    }\n    case DNS_TYPE_MINFO:\n',
     '                goto error;\n            }\n        }\n        dst->wDataLength = sizeof(dst->Data.TXT);\n        break;\n    }\n    case DNS_TYPE_MINFO:\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '        }\n\n        dst->wDataLength = sizeof(dst->Data.MINFO);\n        if (out == DnsCharSetUnicode) dst->wDataLength +=\n            (wcslen( dst->Data.MINFO.pNameMailbox ) + 1) * sizeof(WCHAR) +\n            (wcslen( dst->Data.MINFO.pNameErrorsMailbox ) + 1) * sizeof(WCHAR);\n        break;\n    }\n    case DNS_TYPE_AFSDB:\n',
     '        }\n\n        dst->wDataLength = sizeof(dst->Data.MINFO);\n        break;\n    }\n    case DNS_TYPE_AFSDB:\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '        if (!dst->Data.MX.pNameExchange) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.MX);\n        if (out == DnsCharSetUnicode) dst->wDataLength +=\n            (wcslen( dst->Data.MX.pNameExchange ) + 1) * sizeof(WCHAR);\n        break;\n    }\n    case DNS_TYPE_NXT:\n',
     '        if (!dst->Data.MX.pNameExchange) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.MX);\n        break;\n    }\n    case DNS_TYPE_NXT:\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '        if (!dst->Data.NXT.pNameNext) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.NXT);\n        if (out == DnsCharSetUnicode) dst->wDataLength +=\n            (wcslen( dst->Data.NXT.pNameNext ) + 1) * sizeof(WCHAR);\n        break;\n    }\n    case DNS_TYPE_CNAME:\n',
     '        if (!dst->Data.NXT.pNameNext) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.NXT);\n        break;\n    }\n    case DNS_TYPE_CNAME:\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '        if (!dst->Data.PTR.pNameHost) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.PTR);\n        if (out == DnsCharSetUnicode) dst->wDataLength +=\n            (wcslen( dst->Data.PTR.pNameHost ) + 1) * sizeof(WCHAR);\n        break;\n    }\n    case DNS_TYPE_SIG:\n',
     '        if (!dst->Data.PTR.pNameHost) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.PTR);\n        break;\n    }\n    case DNS_TYPE_SIG:\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '        if (!dst->Data.SIG.pNameSigner) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.SIG);\n        if (out == DnsCharSetUnicode) dst->wDataLength +=\n            (wcslen( dst->Data.SIG.pNameSigner ) + 1) * sizeof(WCHAR);\n        break;\n    }\n    case DNS_TYPE_SOA:\n',
     '        if (!dst->Data.SIG.pNameSigner) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.SIG);\n        break;\n    }\n    case DNS_TYPE_SOA:\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '        }\n\n        dst->wDataLength = sizeof(dst->Data.SOA);\n        if (out == DnsCharSetUnicode) dst->wDataLength +=\n            (wcslen( dst->Data.SOA.pNamePrimaryServer ) + 1) * sizeof(WCHAR) +\n            (wcslen( dst->Data.SOA.pNameAdministrator ) + 1) * sizeof(WCHAR);\n        break;\n    }\n    case DNS_TYPE_SRV:\n',
     '        }\n\n        dst->wDataLength = sizeof(dst->Data.SOA);\n        break;\n    }\n    case DNS_TYPE_SRV:\n'),
    ('68302741b2', 'dlls/dnsapi/record.c',
     '        if (!dst->Data.SRV.pNameTarget) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.SRV);\n        if (out == DnsCharSetUnicode) dst->wDataLength +=\n            (wcslen( dst->Data.SRV.pNameTarget ) + 1) * sizeof(WCHAR);\n        break;\n    }\n    default:\n',
     '        if (!dst->Data.SRV.pNameTarget) goto error;\n\n        dst->wDataLength = sizeof(dst->Data.SRV);\n        break;\n    }\n    default:\n'),
    ('1b0c0e3b41', 'dlls/rsaenh/rsaenh.c',
     '{\n    CRYPTHASH *pCryptHash;\n    CRYPTKEY *pCryptKey;\n    DWORD i;\n\n    TRACE("(hProv=%08Ix, hHash=%08Ix, dwParam=%08lx, pbData=%p, dwFlags=%08lx)\\n",\n',
     '{\n    CRYPTHASH *pCryptHash;\n    CRYPTKEY *pCryptKey;\n    struct hash inner;\n    DWORD i;\n\n    TRACE("(hProv=%08Ix, hHash=%08Ix, dwParam=%08lx, pbData=%p, dwFlags=%08lx)\\n",\n'),
    ('1b0c0e3b41', 'dlls/rsaenh/rsaenh.c',
     '    \n    switch (dwParam) {\n        case HP_HMAC_INFO:\n            free_hmac_info(pCryptHash->pHMACInfo);\n            if (!copy_hmac_info(&pCryptHash->pHMACInfo, (PHMAC_INFO)pbData)) return FALSE;\n\n',
     '    \n    switch (dwParam) {\n        case HP_HMAC_INFO:\n            init_hash_impl(((const HMAC_INFO *)pbData)->HashAlgid, &inner);\n            if (!inner.desc)\n            {\n                SetLastError(NTE_BAD_ALGID);\n                return FALSE;\n            }\n\n            free_hmac_info(pCryptHash->pHMACInfo);\n            if (!copy_hmac_info(&pCryptHash->pHMACInfo, (PHMAC_INFO)pbData)) return FALSE;\n\n'),
    ('f16ee9c3ea', 'dlls/ncrypt/main.c',
     '    if (flags) FIXME("flags %#lx not supported\\n", flags);\n\n    if (!object) return NTE_INVALID_HANDLE;\n    return set_object_property(object, name, input, insize);\n}\n\n',
     '    if (flags) FIXME("flags %#lx not supported\\n", flags);\n\n    if (!object) return NTE_INVALID_HANDLE;\n    if (!wcscmp(name, NCRYPT_PROVIDER_HANDLE_PROPERTY)) return NTE_NOT_SUPPORTED;\n    return set_object_property(object, name, input, insize);\n}\n\n'),
    ('f6317153b1', 'dlls/oleaut32/variant.c',
     '  lpUdate->st.wSecond = timePart;\n  timePart -= lpUdate->st.wSecond;\n  lpUdate->st.wMilliseconds = 0;\n  if (timePart > 0.5)\n  {\n    /* Round the milliseconds, adjusting the time/date forward if needed */\n    if (lpUdate->st.wSecond < 59)\n',
     '  lpUdate->st.wSecond = timePart;\n  timePart -= lpUdate->st.wSecond;\n  lpUdate->st.wMilliseconds = 0;\n  if ((dateIn < DATE_MAX || lpUdate->st.wHour != 23 || lpUdate->st.wMinute != 59 ||\n              lpUdate->st.wSecond != 59) && timePart > 0.5)\n  {\n    /* Round the milliseconds, adjusting the time/date forward if needed */\n    if (lpUdate->st.wSecond < 59)\n'),
    ('bf9b5e567c', 'dlls/crypt32/encode.c',
     "\n        /* Check the year, if it's in the UTCTime range call that encode func */\n        if (!FileTimeToSystemTime(pvStructInfo, &sysTime))\n            return FALSE;\n        if (sysTime.wYear >= 1950 && sysTime.wYear <= 2050)\n            ret = CRYPT_AsnEncodeUtcTime(dwCertEncodingType, lpszStructType,\n             pvStructInfo, dwFlags, pEncodePara, pbEncoded, pcbEncoded);\n        else\n",
     "\n        /* Check the year, if it's in the UTCTime range call that encode func */\n        if (!FileTimeToSystemTime(pvStructInfo, &sysTime))\n            ret = FALSE;\n        else if (sysTime.wYear >= 1950 && sysTime.wYear <= 2050)\n            ret = CRYPT_AsnEncodeUtcTime(dwCertEncodingType, lpszStructType,\n             pvStructInfo, dwFlags, pEncodePara, pbEncoded, pcbEncoded);\n        else\n"),
    ('244a31a814', 'dlls/kernelbase/registry.c',
     '    HUSKEY myhuskey;\n    LONG ret;\n\n    if (!data || !data_len)\n        return ERROR_INVALID_FUNCTION; /* FIXME:wrong*/\n\n    TRACE("%s, %s, %ld\\n", debugstr_w(subkey), debugstr_w(value), *data_len);\n\n    ret = SHRegOpenUSKeyW(subkey, KEY_QUERY_VALUE, 0, &myhuskey, ignore_hkcu);\n    if (!ret)\n',
     '    HUSKEY myhuskey;\n    LONG ret;\n\n    TRACE("%s, %s, %p, %p, %p, %d %p, %ld\\n", debugstr_w(subkey), debugstr_w(value), type, data,\n           data_len, ignore_hkcu, default_data, default_data_len);\n\n    if (!data && !data_len && !type)\n        return ERROR_SUCCESS;\n\n    ret = SHRegOpenUSKeyW(subkey, KEY_QUERY_VALUE, 0, &myhuskey, ignore_hkcu);\n    if (!ret)\n'),
    ('70b5903fde', 'dlls/wininet/http.c',
     "\n    if (lpBuffersIn)\n    {\n        BuffersInW.dwStructSize = sizeof(LPINTERNET_BUFFERSW);\n        if (lpBuffersIn->lpcszHeader)\n        {\n            if (lpBuffersIn->dwHeadersLength == 0 && *lpBuffersIn->lpcszHeader != '\\0')\n",
     "\n    if (lpBuffersIn)\n    {\n        BuffersInW.dwStructSize = sizeof(INTERNET_BUFFERSW);\n        if (lpBuffersIn->lpcszHeader)\n        {\n            if (lpBuffersIn->dwHeadersLength == 0 && *lpBuffersIn->lpcszHeader != '\\0')\n"),
    ('c1f55d60f3', 'dlls/wininet/urlcache.c',
     '    if (field_control & CACHE_ENTRY_MODTIME_FC)\n        url_entry->modification_time = entry_info->LastModifiedTime;\n    if (field_control & CACHE_ENTRY_SYNCTIME_FC)\n        file_time_to_dos_date_time(&entry_info->LastAccessTime, &url_entry->sync_date, &url_entry->sync_time);\n\n    return ERROR_SUCCESS;\n}\n',
     '    if (field_control & CACHE_ENTRY_MODTIME_FC)\n        url_entry->modification_time = entry_info->LastModifiedTime;\n    if (field_control & CACHE_ENTRY_SYNCTIME_FC)\n        file_time_to_dos_date_time(&entry_info->LastSyncTime, &url_entry->sync_date, &url_entry->sync_time);\n\n    return ERROR_SUCCESS;\n}\n'),
    ('a5ea938598', 'dlls/winhttp/request.c',
     '\n    if (stream->pos.QuadPart >= stream->size.QuadPart)\n    {\n        *read = 0;\n        return S_FALSE;\n    }\n\n    size = min( stream->size.QuadPart - stream->pos.QuadPart, len );\n    memcpy( buf, stream->data + stream->pos.QuadPart, size );\n    stream->pos.QuadPart += size;\n    *read = size;\n\n    return S_OK;\n}\n',
     '\n    if (stream->pos.QuadPart >= stream->size.QuadPart)\n    {\n        if (read) *read = 0;\n        return S_FALSE;\n    }\n\n    size = min( stream->size.QuadPart - stream->pos.QuadPart, len );\n    memcpy( buf, stream->data + stream->pos.QuadPart, size );\n    stream->pos.QuadPart += size;\n    if (read) *read = size;\n\n    return S_OK;\n}\n'),
    ('d52e2c87ae', 'dlls/winhttp/request.c',
     '    if (!hdrs) return ERROR_OUTOFMEMORY;\n\n    request->headers = hdrs;\n    request->headers[count - 1].field = wcsdup( header->field );\n    request->headers[count - 1].value = wcsdup( header->value );\n    request->headers[count - 1].is_request = header->is_request;\n    request->num_headers = count;\n    return ERROR_SUCCESS;\n',
     '    if (!hdrs) return ERROR_OUTOFMEMORY;\n\n    request->headers = hdrs;\n    if (!(request->headers[count - 1].field = wcsdup( header->field ))) return ERROR_OUTOFMEMORY;\n    if (!(request->headers[count - 1].value = wcsdup( header->value )))\n    {\n        free( request->headers[count - 1].field );\n        return ERROR_OUTOFMEMORY;\n    }\n    request->headers[count - 1].is_request = header->is_request;\n    request->num_headers = count;\n    return ERROR_SUCCESS;\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '{\n    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    DWORD size, err = ERROR_SUCCESS;\n\n    TRACE("%p, %p\\n", request, header);\n\n',
     '{\n    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    DWORD size, err = ERROR_SUCCESS;\n    BSTR str;\n\n    TRACE("%p, %p\\n", request, header);\n\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '        err = GetLastError();\n        if (err != ERROR_INSUFFICIENT_BUFFER) goto done;\n    }\n    if (!(*value = SysAllocStringLen( NULL, size / sizeof(WCHAR) )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    err = ERROR_SUCCESS;\n    if (!WinHttpQueryHeaders( request->hrequest, WINHTTP_QUERY_CUSTOM, header, *value, &size, NULL ))\n    {\n        err = GetLastError();\n        SysFreeString( *value );\n    }\ndone:\n    LeaveCriticalSection( &request->cs );\n',
     '        err = GetLastError();\n        if (err != ERROR_INSUFFICIENT_BUFFER) goto done;\n    }\n    if (!(str = SysAllocStringLen( NULL, size / sizeof(WCHAR) )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    err = ERROR_SUCCESS;\n    if (WinHttpQueryHeaders( request->hrequest, WINHTTP_QUERY_CUSTOM, header, str, &size, NULL )) *value = str;\n    else\n    {\n        err = GetLastError();\n        SysFreeString( str );\n    }\ndone:\n    LeaveCriticalSection( &request->cs );\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '{\n    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    DWORD size, err = ERROR_SUCCESS;\n\n    TRACE("%p, %p\\n", request, headers);\n\n',
     '{\n    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    DWORD size, err = ERROR_SUCCESS;\n    BSTR str;\n\n    TRACE("%p, %p\\n", request, headers);\n\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '        err = GetLastError();\n        if (err != ERROR_INSUFFICIENT_BUFFER) goto done;\n    }\n    if (!(*headers = SysAllocStringLen( NULL, size / sizeof(WCHAR) )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    err = ERROR_SUCCESS;\n    if (!WinHttpQueryHeaders( request->hrequest, WINHTTP_QUERY_RAW_HEADERS_CRLF, NULL, *headers, &size, NULL ))\n    {\n        err = GetLastError();\n        SysFreeString( *headers );\n    }\ndone:\n    LeaveCriticalSection( &request->cs );\n',
     '        err = GetLastError();\n        if (err != ERROR_INSUFFICIENT_BUFFER) goto done;\n    }\n    if (!(str = SysAllocStringLen( NULL, size / sizeof(WCHAR) )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    err = ERROR_SUCCESS;\n    if (WinHttpQueryHeaders( request->hrequest, WINHTTP_QUERY_RAW_HEADERS_CRLF, NULL, str, &size, NULL )) *headers = str;\n    else\n    {\n        err = GetLastError();\n        SysFreeString( str );\n    }\ndone:\n    LeaveCriticalSection( &request->cs );\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '{\n    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    DWORD err = ERROR_SUCCESS, len = 0, index = 0;\n\n    TRACE("%p, %p\\n", request, status);\n\n',
     '{\n    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    DWORD err = ERROR_SUCCESS, len = 0, index = 0;\n    BSTR str;\n\n    TRACE("%p, %p\\n", request, status);\n\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '        err = GetLastError();\n        if (err != ERROR_INSUFFICIENT_BUFFER) goto done;\n    }\n    if (!(*status = SysAllocStringLen( NULL, len / sizeof(WCHAR) )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    index = 0;\n    err = ERROR_SUCCESS;\n    if (!WinHttpQueryHeaders( request->hrequest, WINHTTP_QUERY_STATUS_TEXT, NULL, *status, &len, &index ))\n    {\n        err = GetLastError();\n        SysFreeString( *status );\n    }\ndone:\n    LeaveCriticalSection( &request->cs );\n',
     '        err = GetLastError();\n        if (err != ERROR_INSUFFICIENT_BUFFER) goto done;\n    }\n    if (!(str = SysAllocStringLen( NULL, len / sizeof(WCHAR) )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    index = 0;\n    err = ERROR_SUCCESS;\n    if (WinHttpQueryHeaders( request->hrequest, WINHTTP_QUERY_STATUS_TEXT, NULL, str, &len, &index )) *status = str;\n    else\n    {\n        err = GetLastError();\n        SysFreeString( str );\n    }\ndone:\n    LeaveCriticalSection( &request->cs );\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    UINT codepage;\n    DWORD err = ERROR_SUCCESS;\n    int len;\n\n    TRACE("%p, %p\\n", request, body);\n',
     '    struct winhttp_request *request = impl_from_IWinHttpRequest( iface );\n    UINT codepage;\n    DWORD err = ERROR_SUCCESS;\n    BSTR str;\n    int len;\n\n    TRACE("%p, %p\\n", request, body);\n'),
    ('087af9aff4', 'dlls/winhttp/request.c',
     '    }\n    if ((err = request_get_codepage( request, &codepage ))) goto done;\n    len = MultiByteToWideChar( codepage, 0, request->buffer, request->offset, NULL, 0 );\n    if (!(*body = SysAllocStringLen( NULL, len )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    MultiByteToWideChar( codepage, 0, request->buffer, request->offset, *body, len );\n    (*body)[len] = 0;\n\ndone:\n    LeaveCriticalSection( &request->cs );\n',
     '    }\n    if ((err = request_get_codepage( request, &codepage ))) goto done;\n    len = MultiByteToWideChar( codepage, 0, request->buffer, request->offset, NULL, 0 );\n    if (!(str = SysAllocStringLen( NULL, len )))\n    {\n        err = ERROR_OUTOFMEMORY;\n        goto done;\n    }\n    MultiByteToWideChar( codepage, 0, request->buffer, request->offset, str, len );\n    str[len] = 0;\n    *body = str;\n\ndone:\n    LeaveCriticalSection( &request->cs );\n'),
    ('99b764e094', 'dlls/winhttp/request.c',
     '            lstrcpyW( path, request->path );\n            lstrcatW( path, L"/" );\n            memcpy( path + lstrlenW(path), location, len_loc * sizeof(WCHAR) );\n            path[len_loc] = 0;\n        }\n        free( request->path );\n        request->path = path;\n',
     '            lstrcpyW( path, request->path );\n            lstrcatW( path, L"/" );\n            memcpy( path + lstrlenW(path), location, len_loc * sizeof(WCHAR) );\n            path[len] = 0;\n        }\n        free( request->path );\n        request->path = path;\n'),
    ('5df2ef62da', 'dlls/crypt32/rootstore.c',
     '            continue;\n        }\n\n        CertAddEncodedCertificateToStore( cached, X509_ASN_ENCODING, params.buffer, needed, CERT_STORE_ADD_ALWAYS, &cert );\n        is_new = 1;\n        if (!CertSetCertificateContextProperty( cert, CERT_FIRST_USER_PROP_ID, 0, &exists_blob ))\n            ERR("Failed to set property.\\n");\n',
     '            continue;\n        }\n\n        if (!CertAddEncodedCertificateToStore( cached, X509_ASN_ENCODING, params.buffer, needed, CERT_STORE_ADD_ALWAYS, &cert ))\n        {\n            WARN( "adding root cert failed: %08lx\\n", GetLastError() );\n            continue;\n        }\n        is_new = 1;\n        if (!CertSetCertificateContextProperty( cert, CERT_FIRST_USER_PROP_ID, 0, &exists_blob ))\n            ERR("Failed to set property.\\n");\n'),
]
TITLES = {'020d0e36c4': "winhttp: Don't report data available for certain response statuses, even if there is data.", '35b1e7eb9a': 'secur32/schannel: Fix returned required buffer size for incomplete messages in DecryptMessage().', '8060d2d91d': 'kernelbase: Fix string termination of GetModuleFileName.', '4781a7128e': 'iphlpapi: Avoid out-of-bounds read if no network interfaces are present.', '199ef80eb0+863ffbe877': 'oleaut32: Fix VT_CY Null handling in VarImp. / oleaut32: Fix VT_DATE Null handling in VarImp.', 'cb3de0f05b': 'wininet: Fix a memory leak in HTTP_DoAuthorization.', 'c031c7a265': 'kernelbase: Add null check for str in OutputDebugStringW.', 'ad7a877df2': "shell32: Don't add backslash after CSIDL_PERSONAL.", '84f282bd2a': 'rsaenh: Fix reporting of "Cryptographic Service Provider".', '73e1322a1c': 'msv1_0: Fix buffer type returned by ntlm_SpAcceptLsaModeContext.', '3f4bff72fa': 'urlmon: Fix URLDownloadToCacheFile buffer handling.', '349d6af5b5': 'crypt32: Fix CryptRegisterOIDInfo size validation for CRYPT_OID_INFO_HAS_EXTRA_FIELDS compatibility.', 'cfff3d00fb': 'crypt32: Avoid adding spurious line separator in encodeBase64[A/W]().', 'df71145f22': 'winhttp: Fix potential buffer overflow in finished_reading().', '0aabb19436': 'winhttp: Fix return length for ICU_ESCAPE with null-terminated string in get_comp_length().', 'a1cc1b9c98': 'winhttp: Check for allocation failure in add_domain().', 'cb47d15fc2': 'oleaut32: Fix allocation failure check in SafeArrayGetElement().', '777485c3f5': 'oleaut32: Use correct types for UI8/I8 -> UI2 conversion.', '3e48860db4': 'oleaut32: Use correct fields in VarSub() between UI1 values.', '703ae78590': 'secur32: Fix memory leak on error in ensure_remote_cert().', 'c034186e97': 'secur32: Fix a memory leak on error in get_key_container_path().', 'e240785fcb': 'secur32: Pass correct comment length in _copyPackageInfoFlatWToA().', 'eb4d67e498': 'sechost: Avoid buffer-overlow with too short strings in ConvertStringSidToSid.', 'f8b1ce3c42': 'oleaut32: Correctly compare the last character in VarFormatPercent.', '01599743e2': 'ole32: Fix DoDragDrop uninitialized error code.', '4220de1c29': 'oleaut32: Use the correct sizeof value in VARIANT_FormatString.', 'f8ca33aab8': 'oleaut32: Assign the correct size in FmtMediumTime.', '68302741b2': 'dnsapi: Fix record data length in DnsRecordCopyEx().', '1b0c0e3b41': 'rsaenh: Check the HMAC hash algorithm in CPSetHashParam().', 'f16ee9c3ea': "ncrypt: Don't allow setting NCRYPT_PROVIDER_HANDLE_PROPERTY property in NCryptSetProperty.", 'f6317153b1': "oleaut32: Don't overflow maximum date value in VariantTimeToSystemTime when handling milliseconds.", 'bf9b5e567c': "crypt32: Don't return from within a __TRY block.", '244a31a814': 'kernelbase: Improve support for null parameters in SHRegGetUSValueW.', '70b5903fde': 'wininet: Correct sizeof usage in HttpSendRequestExA.', 'c1f55d60f3': 'wininet: Store sync time in correct field.', 'a5ea938598': "winhttp: Allow 'read' to be NULL in stream_Read().", 'd52e2c87ae': 'winhttp: Check for allocation failure in insert_header().', '087af9aff4': "winhttp: Don't touch BSTR out parameters on error.", '99b764e094': 'winhttp: Fix string termination in handle_redirect().', '5df2ef62da': 'crypt32: Check CertAddEncodedCertificateToStore() return value in sync_trusted_roots_from_known_locations().'}


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: patch-wine-upstream-system-fixes.py WINE-ROOT")
    root = Path(sys.argv[1])
    order = []
    for commit, *_ in HUNKS:
        if commit not in order:
            order.append(commit)
    texts, changed, already, left_out = {}, 0, 0, []
    for commit in order:
        trial, c, a, bad = {}, 0, 0, None
        for _, path, old, new in (h for h in HUNKS if h[0] == commit):
            t = trial.get(path)
            if t is None:
                t = texts.get(path)
            if t is None:
                f = root / path
                if not f.is_file():
                    bad = path
                    break
                t = f.read_text()
            if t.count(old) == 1:
                t = t.replace(old, new)
                c += 1
            elif new in t and old not in t:
                a += 1
            else:
                bad = path
                break
            trial[path] = t
        if bad is None:
            texts.update(trial)
            changed += c
            already += a
        else:
            left_out.append(commit)
            print(f"::warning::patch-wine-upstream-system-fixes: {commit} ({TITLES[commit]}) does not apply to {bad} (anchor moved); left out")
    for path, t in texts.items():   # a file is written once, with the commits that applied
        f = root / path
        if f.read_text() != t:
            f.write_text(t)
    taken = sum(len(u.split("+")) for u in order if u not in left_out)   # a unit "a+b" is two or more upstream commits applied together
    if changed == 0 and not left_out:
        print("patch-wine-upstream-system-fixes: already applied")
    else:
        print(f"patch-wine-upstream-system-fixes: applied ({changed} hunks of {taken} upstream fixes; {already} already in; {len(left_out)} left out)")


if __name__ == "__main__":
    main()
