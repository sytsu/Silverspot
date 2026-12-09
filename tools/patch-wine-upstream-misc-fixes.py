#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Silverspot (2026-12-09): twenty-four upstream Wine fixes for media, devices, time zones, LDAP, .NET's loader and the thread pool.
"""Upstream Wine fixes (the code is upstream Wine's, LGPL-2.1-or-later like the files it goes into), hunk by hunk, verbatim; no switch.

The eighth batch, after tools/patch-wine-upstream-graphics-fixes.py: upstream commits from Wine 11.5 to 12.0-rc1 without a Wine-Bug
line for Media Foundation (mfplat, mfreadwrite, the audio renderer), DirectShow's video window, spatial audio, winmm's MIDI streams,
AVI files, device properties and notifications (cfgmgr32), time zones (kernelbase), wintrust, mscoree, dbgeng, LDAP and ntdll's thread
pool (docs/silverspot/wine-upstream.md). Cutscene players, .NET launchers and controller hot-plug use them. An idle thread-pool
worker now waits 60 seconds before it exits instead of 5, close to Windows' 67 (upstream: Denuvo crashed Dead Cells when a worker
exited at the wrong moment); a program with bursts of pool work also creates fewer threads, which costs more under the emulator. Each hunk was rebuilt against
the tree as the workflow leaves it at this step (BCD's own Wine patches included: tools/patch-wine-mfplat-d3d9-discard-copy.py and
tools/patch-wine-wintrust-diag.py change two of these files first); every commit applied there without fuzz, and what it removes and
adds is upstream's.

Where it reaches: the i386 farm gets all of it. avifil32's file is put back after the extra-DLL step, so its arm64ec avifil32 gets it
too; the rest are put back after the farm (the other 64-bit DLLs are committed binaries).

Taken (commit: upstream subject):
  e237972495  mmdevapi: Do not query for format support in spatial audio.
  d93ccd7221  mf: Check provided presentation clock has a time source.
  3501d052ce  cfgmgr32: Fix querying unnamed properties.
  a0236b658e  cfgmgr32: Catch invalid handles in CM_Unregister_Notification.
  328a20b8a2  mfplat: Do not require CONTENT_DOES_NOT_HAVE_TO_MATCH_EXTENSION_OR_MIME_TYPE if no extension is present.
  9a26041b38  mfreadwrite: Do not return NEED_MORE_INPUT from source_reader_push_transform_samples().
  2974626684  wintrust: Add parameter check in WTHelperGetProvCertFromChain.
  97227defd0  dbgeng: Fix GetModuleParameters() used with start module index.
  d18c3f4d79  wldap32: Free memory on error in create_page_control().
  c6b04cebc0  wldap32: Fix buffer overflow in escape_filter_element().
  ab46fffadd  wldap32: Avoid double free in ldap_search_init_pageW().
  7025063aa2  wldap32: Fix a memory leak in WLDAP32_ldap_unbind_s().
  19f5f55984  wldap32: Don't try to free a static buffer in ldap_get_paged_count().
  5ff02cf188  mfplat: Return E_INVALIDARG for zero height in MFCalculateImageSize().
  4edd8205ad  quartz: Check whether the pin is connected in IBasicVideo::get_VideoWidth() and get_VideoHeight().
  0e7224e852  winmm: Use wine_midi_stream_free() to free MIDI stream.
  55ac249ed7  avifil32: Correctly compare fcc type in IAVIFile::Load.
  f436af4047  mfplat/buffer: Do not leave uninitialized buffer on d3d9 LockRect() failure.
  bfb465e290  mfplat/buffer: Do not leave uninitialized buffer on DXGI surface mapping failure.
  4bd7fd80be  mscoree: Check for NULL This in DllGetClassObject().
  37279f3648  kernelbase: Clamp year to dynamic range boundaries in GetTimeZoneInformationForYear().
  277cfd53fe  mfreadwrite: Do not respond with ENDOFSTREAM if transforms are present when handling MEEndOfStream.
  c37cb58e4c  ntdll: Increase the threadpool worker timeout to 60 seconds.
  b8ed8fc7f4  ntdll: Use appropriate status code on allocation failure in TpAllocIoCompletion().

Left out: 2c6cef02a5 (dbgeng) changes a public header; da00e5f5cc (ntdll's vectored handlers) is in already as BCD's
tools/patch-wine-veh-next-handler.py; the opengl32 changes (BCD patches the same code), winegstreamer's and ntdll's unix side, traces
and refactors.

Idempotent: a hunk whose new text is in and old text out counts as already in. A commit whose hunk does not apply is left out with a
warning, and the others still go in. Usage: patch-wine-upstream-misc-fixes.py WINE-ROOT"""
from pathlib import Path
import sys

HUNKS = [
    ('e237972495', 'dlls/mmdevapi/spatialaudio.c',
     'HRESULT SpatialAudioClient_Create(IMMDevice *mmdev, ISpatialAudioClient **out)\n{\n    SpatialAudioImpl *obj;\n    IAudioClient *aclient;\n    WAVEFORMATEX *closest;\n    HRESULT hr;\n\n    obj = calloc(1, sizeof(*obj));\n\n',
     'HRESULT SpatialAudioClient_Create(IMMDevice *mmdev, ISpatialAudioClient **out)\n{\n    SpatialAudioImpl *obj;\n\n    obj = calloc(1, sizeof(*obj));\n\n'),
    ('e237972495', 'dlls/mmdevapi/spatialaudio.c',
     '    obj->object_fmtex.Format.nAvgBytesPerSec = obj->object_fmtex.Format.nSamplesPerSec * obj->object_fmtex.Format.nBlockAlign;\n    obj->object_fmtex.Format.cbSize = 0;\n\n    hr = IMMDevice_Activate(mmdev, &IID_IAudioClient,\n            CLSCTX_INPROC_SERVER, NULL, (void**)&aclient);\n    if(FAILED(hr)){\n        WARN("Activate failed: %08lx\\n", hr);\n        free(obj);\n        return hr;\n    }\n\n    hr = IAudioClient_IsFormatSupported(aclient, AUDCLNT_SHAREMODE_SHARED, &obj->object_fmtex.Format, &closest);\n\n    IAudioClient_Release(aclient);\n\n    if(hr == S_FALSE){\n        if(sizeof(WAVEFORMATEX) + closest->cbSize > sizeof(obj->object_fmtex)){\n            ERR("Returned format too large: %s\\n", debugstr_fmtex(closest));\n            CoTaskMemFree(closest);\n            free(obj);\n            return AUDCLNT_E_UNSUPPORTED_FORMAT;\n        }else if(!((closest->wFormatTag == WAVE_FORMAT_IEEE_FLOAT ||\n                    (closest->wFormatTag == WAVE_FORMAT_EXTENSIBLE &&\n                     IsEqualGUID(&((WAVEFORMATEXTENSIBLE *)closest)->SubFormat,\n                         &KSDATAFORMAT_SUBTYPE_IEEE_FLOAT))) &&\n                    closest->wBitsPerSample == 32)){\n            ERR("Returned format not 32-bit float: %s\\n", debugstr_fmtex(closest));\n            CoTaskMemFree(closest);\n            free(obj);\n            return AUDCLNT_E_UNSUPPORTED_FORMAT;\n        }\n        WARN("The audio stack doesn\'t support 48kHz 32bit float. Using the closest match. Audio may be glitchy. %s\\n", debugstr_fmtex(closest));\n        memcpy(&obj->object_fmtex,\n               closest,\n               sizeof(WAVEFORMATEX) + closest->cbSize);\n        CoTaskMemFree(closest);\n    } else if(hr != S_OK){\n        WARN("Checking supported formats failed: %08lx\\n", hr);\n        free(obj);\n        return hr;\n    }\n\n    obj->mmdev = mmdev;\n    IMMDevice_AddRef(mmdev);\n\n',
     '    obj->object_fmtex.Format.nAvgBytesPerSec = obj->object_fmtex.Format.nSamplesPerSec * obj->object_fmtex.Format.nBlockAlign;\n    obj->object_fmtex.Format.cbSize = 0;\n\n    obj->mmdev = mmdev;\n    IMMDevice_AddRef(mmdev);\n\n'),
    ('d93ccd7221', 'dlls/mf/sar.c',
     'static HRESULT WINAPI audio_renderer_sink_SetPresentationClock(IMFMediaSink *iface, IMFPresentationClock *clock)\n{\n    struct audio_renderer *renderer = impl_from_IMFMediaSink(iface);\n    HRESULT hr = S_OK;\n\n    TRACE("%p, %p.\\n", iface, clock);\n',
     'static HRESULT WINAPI audio_renderer_sink_SetPresentationClock(IMFMediaSink *iface, IMFPresentationClock *clock)\n{\n    struct audio_renderer *renderer = impl_from_IMFMediaSink(iface);\n    IMFPresentationTimeSource *time_source = NULL;\n    HRESULT hr = S_OK;\n\n    TRACE("%p, %p.\\n", iface, clock);\n'),
    ('d93ccd7221', 'dlls/mf/sar.c',
     '\n    if (renderer->flags & SAR_SHUT_DOWN)\n        hr = MF_E_SHUTDOWN;\n    else\n        audio_renderer_set_presentation_clock(renderer, clock);\n\n    LeaveCriticalSection(&renderer->cs);\n\n',
     '\n    if (renderer->flags & SAR_SHUT_DOWN)\n        hr = MF_E_SHUTDOWN;\n    else if (!clock || SUCCEEDED(hr = IMFPresentationClock_GetTimeSource(clock, &time_source)))\n    {\n        if (time_source)\n            IMFPresentationTimeSource_Release(time_source);\n        audio_renderer_set_presentation_clock(renderer, clock);\n    }\n\n    LeaveCriticalSection(&renderer->cs);\n\n'),
    ('3501d052ce', 'dlls/cfgmgr32/cfgmgr32.c',
     '    WCHAR path[MAX_PATH];\n    ULONG reg_type;\n    LSTATUS err;\n\n    err = RegQueryValueExW( root, propkey_string( &prop->key, prefix, path, ARRAY_SIZE(path) ),\n                            NULL, &reg_type, prop->buffer, prop->size );\n    if (type == DEVPROP_TYPE_EMPTY) type = reg_type & 0xffff;\n\n    if (!err && !prop->buffer) err = ERROR_MORE_DATA;\n    if ((!err || err == ERROR_MORE_DATA) && prop->type) *prop->type = type;\n',
     '    WCHAR path[MAX_PATH];\n    ULONG reg_type;\n    LSTATUS err;\n    HKEY hkey;\n\n    if (!(err = open_key( root, propkey_string( &prop->key, prefix, path, ARRAY_SIZE(path) ), KEY_QUERY_VALUE, TRUE, &hkey )))\n    {\n        err = RegQueryValueExW( hkey, NULL, NULL, &reg_type, prop->buffer, prop->size );\n        if (type == DEVPROP_TYPE_EMPTY) type = reg_type & 0xffff;\n        RegCloseKey( hkey );\n    }\n\n    if (!err && !prop->buffer) err = ERROR_MORE_DATA;\n    if ((!err || err == ERROR_MORE_DATA) && prop->type) *prop->type = type;\n'),
    ('a0236b658e', 'dlls/cfgmgr32/notification.c',
     ' */\n\n#include "cfgmgr32_private.h"\n\nWINE_DEFAULT_DEBUG_CHANNEL(setupapi);\n\n',
     ' */\n\n#include "cfgmgr32_private.h"\n#include "wine/exception.h"\n\nWINE_DEFAULT_DEBUG_CHANNEL(setupapi);\n\n'),
    ('a0236b658e', 'dlls/cfgmgr32/notification.c',
     '    }\n}\n\nstruct cm_notify_context\n{\n    HDEVNOTIFY notify;\n    void *user_data;\n    PCM_NOTIFY_CALLBACK callback;\n',
     '    }\n}\n\n#define CM_NOTIFY_CONTEXT_MAGIC 0xbeef4dad\n\nstruct cm_notify_context\n{\n    DWORD magic;\n    HDEVNOTIFY notify;\n    void *user_data;\n    PCM_NOTIFY_CALLBACK callback;\n'),
    ('a0236b658e', 'dlls/cfgmgr32/notification.c',
     '\n    if (!(ctx = calloc( 1, sizeof(*ctx) ))) return CR_OUT_OF_MEMORY;\n\n    ctx->user_data = user_data;\n    ctx->callback = callback;\n    if (!(ctx->notify = I_ScRegisterDeviceNotification( ctx, &notify_filter.header, devnotify_callback )))\n',
     '\n    if (!(ctx = calloc( 1, sizeof(*ctx) ))) return CR_OUT_OF_MEMORY;\n\n    ctx->magic = CM_NOTIFY_CONTEXT_MAGIC;\n    ctx->user_data = user_data;\n    ctx->callback = callback;\n    if (!(ctx->notify = I_ScRegisterDeviceNotification( ctx, &notify_filter.header, devnotify_callback )))\n'),
    ('a0236b658e', 'dlls/cfgmgr32/notification.c',
     'CONFIGRET WINAPI CM_Unregister_Notification( HCMNOTIFICATION notify )\n{\n    struct cm_notify_context *ctx = notify;\n\n    TRACE( "(%p)\\n", notify );\n\n    if (!notify) return CR_INVALID_DATA;\n\n    I_ScUnregisterDeviceNotification( ctx->notify );\n    free( ctx );\n\n    return CR_SUCCESS;\n}\n',
     'CONFIGRET WINAPI CM_Unregister_Notification( HCMNOTIFICATION notify )\n{\n    struct cm_notify_context *ctx = notify;\n    CONFIGRET ret = CR_SUCCESS;\n\n    TRACE( "(%p)\\n", notify );\n\n    if (!notify) return CR_INVALID_DATA;\n\n    __TRY\n    {\n        if (ctx->magic == CM_NOTIFY_CONTEXT_MAGIC)\n        {\n            I_ScUnregisterDeviceNotification( ctx->notify );\n            free( ctx );\n        }\n        else\n            ret = CR_INVALID_DATA;\n    }\n    __EXCEPT_PAGE_FAULT\n    {\n        ret = CR_FAILURE;\n    }\n    __ENDTRY\n\n    return ret;\n}\n'),
    ('328a20b8a2', 'dlls/mfplat/main.c',
     '    if (SUCCEEDED(hr))\n        return hr;\n\n    if (!(flags & MF_RESOLUTION_CONTENT_DOES_NOT_HAVE_TO_MATCH_EXTENSION_OR_MIME_TYPE))\n        return MF_E_UNSUPPORTED_BYTESTREAM_TYPE;\n\n    if (FAILED(hr = resolver_get_bytestream_url_hint(stream, &url_ext)))\n',
     '    if (SUCCEEDED(hr))\n        return hr;\n\n    if (url_ext && !(flags & MF_RESOLUTION_CONTENT_DOES_NOT_HAVE_TO_MATCH_EXTENSION_OR_MIME_TYPE))\n        return MF_E_UNSUPPORTED_BYTESTREAM_TYPE;\n\n    if (FAILED(hr = resolver_get_bytestream_url_hint(stream, &url_ext)))\n'),
    ('9a26041b38', 'dlls/mfreadwrite/reader.c',
     '                && hr != MF_E_TRANSFORM_NEED_MORE_INPUT)\n            return hr;\n        if (SUCCEEDED(hr = IMFTransform_ProcessInput(entry->transform, 0, sample, 0)))\n            return source_reader_pull_transform_samples(reader, stream, entry);\n    }\n    while (hr == MF_E_NOTACCEPTING);\n\n',
     '                && hr != MF_E_TRANSFORM_NEED_MORE_INPUT)\n            return hr;\n        if (SUCCEEDED(hr = IMFTransform_ProcessInput(entry->transform, 0, sample, 0)))\n        {\n            hr = source_reader_pull_transform_samples(reader, stream, entry);\n            return hr == MF_E_TRANSFORM_NEED_MORE_INPUT ? S_OK : hr;\n        }\n    }\n    while (hr == MF_E_NOTACCEPTING);\n\n'),
    ('9a26041b38', 'dlls/mfreadwrite/reader.c',
     '    entry = LIST_ENTRY(ptr, struct transform_entry, entry);\n\n    /* It\'s assumed that decoder has 1 input and 1 output, both id\'s are 0. */\n    if (SUCCEEDED(hr = source_reader_push_transform_samples(reader, stream, entry, sample))\n            || hr == MF_E_TRANSFORM_NEED_MORE_INPUT)\n        hr = stream->requests ? source_reader_request_sample(reader, stream) : S_OK;\n    else\n        WARN("Transform failed to process output, hr %#lx.\\n", hr);\n',
     '    entry = LIST_ENTRY(ptr, struct transform_entry, entry);\n\n    /* It\'s assumed that decoder has 1 input and 1 output, both id\'s are 0. */\n    if (SUCCEEDED(hr = source_reader_push_transform_samples(reader, stream, entry, sample)))\n        hr = stream->requests ? source_reader_request_sample(reader, stream) : S_OK;\n    else\n        WARN("Transform failed to process output, hr %#lx.\\n", hr);\n'),
    ('2974626684', 'dlls/wintrust/wintrust_main.c',
     '\n    TRACE("(%p %ld)\\n", pSgnr, idxCert);\n\n    if (idxCert >= pSgnr->csCertChain || !pSgnr->pasCertChain)\n        return NULL;\n    cert = &pSgnr->pasCertChain[idxCert];\n    TRACE("returning %p\\n", cert);\n',
     '\n    TRACE("(%p %ld)\\n", pSgnr, idxCert);\n\n    if (!pSgnr || idxCert >= pSgnr->csCertChain || !pSgnr->pasCertChain)\n        return NULL;\n    cert = &pSgnr->pasCertChain[idxCert];\n    TRACE("returning %p\\n", cert);\n'),
    ('97227defd0', 'dlls/dbgeng/dbgeng.c',
     '    struct debug_client *debug_client = impl_from_IDebugSymbols3(iface);\n    const struct module_info *info;\n    struct target_process *target;\n    unsigned int i;\n\n    TRACE("%p, %lu, %p, %lu, %p.\\n", iface, count, bases, start, params);\n',
     '    struct debug_client *debug_client = impl_from_IDebugSymbols3(iface);\n    const struct module_info *info;\n    struct target_process *target;\n    HRESULT hr = S_OK;\n    unsigned int i;\n\n    TRACE("%p, %lu, %p, %lu, %p.\\n", iface, count, bases, start, params);\n'),
    ('97227defd0', 'dlls/dbgeng/dbgeng.c',
     '    }\n    else\n    {\n        for (i = start; i < start + count; ++i)\n        {\n            if (!(info = debug_target_get_module_info(target, i)))\n                return E_INVALIDARG;\n            params[i] = info->params;\n        }\n    }\n\n    return S_OK;\n}\n\nstatic HRESULT STDMETHODCALLTYPE debugsymbols_GetSymbolModule(IDebugSymbols3 *iface, const char *symbol, ULONG64 *base)\n',
     '    }\n    else\n    {\n        for (i = 0; i < count; ++i)\n        {\n            if ((info = debug_target_get_module_info(target, i + start)))\n            {\n                params[i] = info->params;\n            }\n            else\n            {\n                memset(&params[i], 0, sizeof(*params));\n                params[i].Base = DEBUG_INVALID_OFFSET;\n                hr = E_INVALIDARG;\n            }\n        }\n    }\n\n    return hr;\n}\n\nstatic HRESULT STDMETHODCALLTYPE debugsymbols_GetSymbolModule(IDebugSymbols3 *iface, const char *symbol, ULONG64 *base)\n'),
    ('d18c3f4d79', 'dlls/wldap32/page.c',
     '        vec[0] = cookie;\n    else\n        vec[0] = &null_cookieW;\n    len = WLDAP32_ber_printf( ber, (char *)"{iV}", pagesize, vec );\n\n    ret = WLDAP32_ber_flatten( ber, &berval );\n    WLDAP32_ber_free( ber, 1 );\n\n    if (len == WLDAP32_LBER_ERROR) return WLDAP32_LDAP_ENCODING_ERROR;\n    if (ret == -1) return WLDAP32_LDAP_NO_MEMORY;\n\n    /* copy the berval so it can be properly freed by the caller */\n    if (!(val = malloc( berval->bv_len ))) return WLDAP32_LDAP_NO_MEMORY;\n\n    len = berval->bv_len;\n    memcpy( val, berval->bv_val, len );\n',
     '        vec[0] = cookie;\n    else\n        vec[0] = &null_cookieW;\n    if ((len = WLDAP32_ber_printf( ber, (char *)"{iV}", pagesize, vec )) == WLDAP32_LBER_ERROR)\n        return WLDAP32_LDAP_ENCODING_ERROR;\n\n    ret = WLDAP32_ber_flatten( ber, &berval );\n    WLDAP32_ber_free( ber, 1 );\n    if (ret == -1) return WLDAP32_LDAP_NO_MEMORY;\n\n    /* copy the berval so it can be properly freed by the caller */\n    if (!(val = malloc( berval->bv_len )))\n    {\n        WLDAP32_ber_bvfree( berval );\n        return WLDAP32_LDAP_NO_MEMORY;\n    }\n\n    len = berval->bv_len;\n    memcpy( val, berval->bv_val, len );\n'),
    ('c6b04cebc0', 'dlls/wldap32/misc.c',
     '        else\n            d += sprintf( d, fmt, (unsigned char)src[i] );\n    }\n    *++d = 0;\n}\n\n/***********************************************************************\n',
     '        else\n            d += sprintf( d, fmt, (unsigned char)src[i] );\n    }\n    *d = 0;\n}\n\n/***********************************************************************\n'),
    ('ab46fffadd', 'dlls/wldap32/page.c',
     '    search->serverctrls[0] = NULL; /* reserve 0 for page control */\n    for (i = 0; i < len; i++)\n    {\n        if (!(search->serverctrls[i + 1] = controldupW( serverctrls[i] )))\n        {\n            for (; i > 0; i--) controlfreeW( search->serverctrls[i] );\n            goto fail;\n        }\n    }\n    search->serverctrls[len + 1] = NULL;\n\n    if (clientctrls && !(search->clientctrls = controlarraydupW( clientctrls )))\n    {\n        for (i = 0; i < len; i++) controlfreeW( search->serverctrls[i] );\n        goto fail;\n    }\n\n    search->scope           = scope;\n    search->attrsonly       = attrsonly;\n',
     '    search->serverctrls[0] = NULL; /* reserve 0 for page control */\n    for (i = 0; i < len; i++)\n    {\n        if (!(search->serverctrls[i + 1] = controldupW( serverctrls[i] ))) goto fail;\n    }\n    search->serverctrls[len + 1] = NULL;\n\n    if (clientctrls && !(search->clientctrls = controlarraydupW( clientctrls ))) goto fail;\n\n    search->scope           = scope;\n    search->attrsonly       = attrsonly;\n'),
    ('7025063aa2', 'dlls/wldap32/bind.c',
     '\n    if (SERVER_CTRLS(ld)) ldap_value_free_len( SERVER_CTRLS(ld) );\n\n    free( ld );\n    return ret;\n}\n',
     '\n    if (SERVER_CTRLS(ld)) ldap_value_free_len( SERVER_CTRLS(ld) );\n\n    free( ld->ld_host );\n    free( ld );\n    return ret;\n}\n'),
    ('19f5f55984', 'dlls/wldap32/page.c',
     '        return WLDAP32_LDAP_SUCCESS;\n    }\n\n    free( search->cookie );\n    search->cookie = NULL;\n\n    ret = ldap_parse_page_controlW( ld, server_ctrls, count, &search->cookie );\n',
     '        return WLDAP32_LDAP_SUCCESS;\n    }\n\n    if (search->cookie != &null_cookieW) free( search->cookie );\n    search->cookie = NULL;\n\n    ret = ldap_parse_page_controlW( ld, server_ctrls, count, &search->cookie );\n'),
    ('19f5f55984', 'dlls/wldap32/page.c',
     '    while (*ctrls) controlfreeW( *ctrls++ );\n    free( search->serverctrls );\n    controlarrayfreeW( search->clientctrls );\n    if (search->cookie && search->cookie != &null_cookieW) free( search->cookie );\n    free( search );\n\n    return WLDAP32_LDAP_SUCCESS;\n',
     '    while (*ctrls) controlfreeW( *ctrls++ );\n    free( search->serverctrls );\n    controlarrayfreeW( search->clientctrls );\n    if (search->cookie != &null_cookieW) free( search->cookie );\n    free( search );\n\n    return WLDAP32_LDAP_SUCCESS;\n'),
    ('5ff02cf188', 'dlls/mfplat/mediatype.c',
     '\n    TRACE("%s, %u, %u, %p.\\n", debugstr_mf_guid(subtype), width, height, size);\n\n    if (!(format = mf_get_video_format(subtype)))\n    {\n        *size = 0;\n',
     '\n    TRACE("%s, %u, %u, %p.\\n", debugstr_mf_guid(subtype), width, height, size);\n\n    if (!height)\n        return E_INVALIDARG;\n\n    if (!(format = mf_get_video_format(subtype)))\n    {\n        *size = 0;\n'),
    ('4edd8205ad', 'dlls/quartz/window.c',
     '\n    if (!width)\n        return E_POINTER;\n\n    *width = get_bitmap_header(window)->biWidth;\n\n',
     '\n    if (!width)\n        return E_POINTER;\n    if (!window->pPin->peer)\n        return VFW_E_NOT_CONNECTED;\n\n    *width = get_bitmap_header(window)->biWidth;\n\n'),
    ('4edd8205ad', 'dlls/quartz/window.c',
     '\n    if (!height)\n        return E_POINTER;\n\n    *height = abs(get_bitmap_header(window)->biHeight);\n\n',
     '\n    if (!height)\n        return E_POINTER;\n    if (!window->pPin->peer)\n        return VFW_E_NOT_CONNECTED;\n\n    *height = abs(get_bitmap_header(window)->biHeight);\n\n'),
    ('0e7224e852', 'dlls/winmm/winmm.c',
     '    mosm.wDeviceID  = *lpuDeviceID;\n    lpwm = MIDI_OutAlloc(&hMidiOut, &dwCallback, &dwInstance, &fdwOpen, 1, &mosm);\n    if (!lpwm) {\n\tfree(lpMidiStrm);\n\treturn MMSYSERR_NOMEM;\n    }\n    lpMidiStrm->hDevice = hMidiOut;\n',
     '    mosm.wDeviceID  = *lpuDeviceID;\n    lpwm = MIDI_OutAlloc(&hMidiOut, &dwCallback, &dwInstance, &fdwOpen, 1, &mosm);\n    if (!lpwm) {\n\twine_midi_stream_free(lpMidiStrm);\n\treturn MMSYSERR_NOMEM;\n    }\n    lpMidiStrm->hDevice = hMidiOut;\n'),
    ('0e7224e852', 'dlls/winmm/winmm.c',
     '    ret = MMDRV_Open(&lpwm->mld, MODM_OPEN, (DWORD_PTR)&lpwm->mod, CALLBACK_NULL);\n    if (ret != MMSYSERR_NOERROR) {\n\tMMDRV_Free(hMidiOut, &lpwm->mld);\n\tfree(lpMidiStrm);\n\treturn ret;\n    }\n\n',
     '    ret = MMDRV_Open(&lpwm->mld, MODM_OPEN, (DWORD_PTR)&lpwm->mod, CALLBACK_NULL);\n    if (ret != MMSYSERR_NOERROR) {\n\tMMDRV_Free(hMidiOut, &lpwm->mld);\n\twine_midi_stream_free(lpMidiStrm);\n\treturn ret;\n    }\n\n'),
    ('55ac249ed7', 'dlls/avifil32/avifile.c',
     '\t    /* get count of this streamtype up to this stream */\n\t    count = 0;\n\t    for (n = nStream; 0 <= n; n--) {\n\t      if (This->ppStreams[n]->sInfo.fccHandler == streamHdr.fccType)\n\t\tcount++;\n\t    }\n\n',
     '\t    /* get count of this streamtype up to this stream */\n\t    count = 0;\n\t    for (n = nStream; 0 <= n; n--) {\n\t      if (This->ppStreams[n]->sInfo.fccType == streamHdr.fccType)\n\t\tcount++;\n\t    }\n\n'),
    ('f436af4047', 'dlls/mfplat/buffer.c',
     '                copy_image(buffer, buffer->_2d.linear_buffer, buffer->_2d.width, rect.pBits, rect.Pitch,\n                        buffer->_2d.width, buffer->_2d.height);\n                IDirect3DSurface9_UnlockRect(buffer->d3d9_surface.surface);\n            }\n        }\n    }\n',
     '                copy_image(buffer, buffer->_2d.linear_buffer, buffer->_2d.width, rect.pBits, rect.Pitch,\n                        buffer->_2d.width, buffer->_2d.height);\n                IDirect3DSurface9_UnlockRect(buffer->d3d9_surface.surface);\n            }\n            else\n            {\n                free(buffer->_2d.linear_buffer);\n                buffer->_2d.linear_buffer = NULL;\n            }\n        }\n    }\n'),
    ('bfb465e290', 'dlls/mfplat/buffer.c',
     '            {\n                copy_image(buffer, buffer->_2d.linear_buffer, buffer->_2d.width, buffer->dxgi_surface.map_desc.pData,\n                        buffer->dxgi_surface.map_desc.RowPitch, buffer->_2d.width, buffer->_2d.height);\n            }\n        }\n    }\n',
     '            {\n                copy_image(buffer, buffer->_2d.linear_buffer, buffer->_2d.width, buffer->dxgi_surface.map_desc.pData,\n                        buffer->dxgi_surface.map_desc.RowPitch, buffer->_2d.width, buffer->_2d.height);\n            }\n            else\n            {\n                free(buffer->_2d.linear_buffer);\n                buffer->_2d.linear_buffer = NULL;\n            }\n        }\n    }\n'),
    ('4bd7fd80be', 'dlls/mscoree/mscoree_main.c',
     '        return E_INVALIDARG;\n\n    This = malloc(sizeof(mscorecf));\n\n    This->IClassFactory_iface.lpVtbl = &mscorecf_vtbl;\n    This->pfnCreateInstance = create_monodata;\n',
     '        return E_INVALIDARG;\n\n    This = malloc(sizeof(mscorecf));\n    if (!This)\n        return E_OUTOFMEMORY;\n\n    This->IClassFactory_iface.lpVtbl = &mscorecf_vtbl;\n    This->pfnCreateInstance = create_monodata;\n'),
    ('37279f3648', 'dlls/kernelbase/locale.c',
     '        !RegOpenKeyExW( key, L"Dynamic DST", 0, KEY_ALL_ACCESS, &dst_key ))\n    {\n        WCHAR yearW[16];\n        swprintf( yearW, ARRAY_SIZE(yearW), L"%u", year );\n        count = sizeof(data);\n        ret = RegQueryValueExW( dst_key, yearW, NULL, NULL, (BYTE *)&data, &count );\n',
     '        !RegOpenKeyExW( key, L"Dynamic DST", 0, KEY_ALL_ACCESS, &dst_key ))\n    {\n        WCHAR yearW[16];\n        DWORD edge_year;\n\n        count = sizeof(edge_year);\n        if ((!RegQueryValueExW( dst_key, L"LastEntry", NULL, NULL, (BYTE *)&edge_year, &count ) && year > edge_year)\n            || (!RegQueryValueExW( dst_key, L"FirstEntry", NULL, NULL, (BYTE *)&edge_year, &count ) && year < edge_year))\n            year = edge_year;\n        swprintf( yearW, ARRAY_SIZE(yearW), L"%u", year );\n        count = sizeof(data);\n        ret = RegQueryValueExW( dst_key, yearW, NULL, NULL, (BYTE *)&data, &count );\n'),
    ('277cfd53fe', 'dlls/mfreadwrite/reader.c',
     '                    stream->state = STREAM_STATE_EOS;\n                    stream->flags &= ~STREAM_FLAG_SAMPLE_REQUESTED;\n\n                    if ((ptr = list_head(&stream->transforms)))\n                    {\n                        struct transform_entry *entry = LIST_ENTRY(ptr, struct transform_entry, entry);\n                        if (FAILED(hr = source_reader_drain_transform_samples(reader, stream, entry)))\n                            WARN("Failed to drain pending samples, hr %#lx.\\n", hr);\n                    }\n\n                    while (stream->requests)\n                        source_reader_queue_response(reader, stream, S_OK, MF_SOURCE_READERF_ENDOFSTREAM, 0, NULL);\n\n                    break;\n',
     '                    stream->state = STREAM_STATE_EOS;\n                    stream->flags &= ~STREAM_FLAG_SAMPLE_REQUESTED;\n\n                    /* The request which triggered MEEndOfStream is now dangling. If transforms are present,\n                     * complete the dangling request by draining a sample. Subsequent samples will be drained\n                     * in the sample read handler. If draining errors out here (the error is never NEED_INPUT),\n                     * we rely on the app continuing after the error response if it makes sense to do so. For\n                     * example, after a sample allocation failure, requests will succeed once the app has\n                     * released enough samples. Failure should be very rare. */\n                    if ((ptr = list_head(&stream->transforms)))\n                    {\n                        struct transform_entry *entry = LIST_ENTRY(ptr, struct transform_entry, entry);\n                        if (FAILED(hr = source_reader_drain_transform_samples(reader, stream, entry)))\n                        {\n                            WARN("Failed to drain pending samples, hr %#lx.\\n", hr);\n                            if (stream->requests)\n                                source_reader_queue_response(reader, stream, hr, 0, 0, NULL);\n                        }\n                        /* Wake the synchronous reader loop to break on EOS in case nothing was drained. */\n                        if (!reader->async_callback)\n                            WakeAllConditionVariable(&reader->sample_event);\n                    }\n                    else while (stream->requests)\n                        source_reader_queue_response(reader, stream, S_OK, MF_SOURCE_READERF_ENDOFSTREAM, 0, NULL);\n\n                    break;\n'),
    ('c37cb58e4c', 'dlls/ntdll/threadpool.c',
     ' * Object-oriented thread pooling API\n */\n\n#define THREADPOOL_WORKER_TIMEOUT 5000\n',
     ' * Object-oriented thread pooling API\n */\n\n#define THREADPOOL_WORKER_TIMEOUT 60000\n'),
    ('b8ed8fc7f4', 'dlls/ntdll/threadpool.c',
     '    if (!(object->u.io.completions = RtlAllocateHeap( GetProcessHeap(), 0, 8 * sizeof(*object->u.io.completions) )))\n    {\n        tp_threadpool_unlock( pool );\n        RtlFreeHeap( GetProcessHeap(), 0, object );\n        return status;\n',
     '    if (!(object->u.io.completions = RtlAllocateHeap( GetProcessHeap(), 0, 8 * sizeof(*object->u.io.completions) )))\n    {\n        tp_threadpool_unlock( pool );\n        RtlFreeHeap( GetProcessHeap(), 0, object );\n        return STATUS_NO_MEMORY;\n'),
]

TITLES = {'e237972495': 'mmdevapi: Do not query for format support in spatial audio.', 'd93ccd7221': 'mf: Check provided presentation clock has a time source.', '3501d052ce': 'cfgmgr32: Fix querying unnamed properties.', 'a0236b658e': 'cfgmgr32: Catch invalid handles in CM_Unregister_Notification.', '328a20b8a2': 'mfplat: Do not require CONTENT_DOES_NOT_HAVE_TO_MATCH_EXTENSION_OR_MIME_TYPE if no extension is present.', '9a26041b38': 'mfreadwrite: Do not return NEED_MORE_INPUT from source_reader_push_transform_samples().', '2974626684': 'wintrust: Add parameter check in WTHelperGetProvCertFromChain.', '97227defd0': 'dbgeng: Fix GetModuleParameters() used with start module index.', 'd18c3f4d79': 'wldap32: Free memory on error in create_page_control().', 'c6b04cebc0': 'wldap32: Fix buffer overflow in escape_filter_element().', 'ab46fffadd': 'wldap32: Avoid double free in ldap_search_init_pageW().', '7025063aa2': 'wldap32: Fix a memory leak in WLDAP32_ldap_unbind_s().', '19f5f55984': "wldap32: Don't try to free a static buffer in ldap_get_paged_count().", '5ff02cf188': 'mfplat: Return E_INVALIDARG for zero height in MFCalculateImageSize().', '4edd8205ad': 'quartz: Check whether the pin is connected in IBasicVideo::get_VideoWidth() and get_VideoHeight().', '0e7224e852': 'winmm: Use wine_midi_stream_free() to free MIDI stream.', '55ac249ed7': 'avifil32: Correctly compare fcc type in IAVIFile::Load.', 'f436af4047': 'mfplat/buffer: Do not leave uninitialized buffer on d3d9 LockRect() failure.', 'bfb465e290': 'mfplat/buffer: Do not leave uninitialized buffer on DXGI surface mapping failure.', '4bd7fd80be': 'mscoree: Check for NULL This in DllGetClassObject().', '37279f3648': 'kernelbase: Clamp year to dynamic range boundaries in GetTimeZoneInformationForYear().', '277cfd53fe': 'mfreadwrite: Do not respond with ENDOFSTREAM if transforms are present when handling MEEndOfStream.', 'c37cb58e4c': 'ntdll: Increase the threadpool worker timeout to 60 seconds.', 'b8ed8fc7f4': 'ntdll: Use appropriate status code on allocation failure in TpAllocIoCompletion().'}


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: patch-wine-upstream-misc-fixes.py WINE-ROOT")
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
            print(f"::warning::patch-wine-upstream-misc-fixes: {commit} ({TITLES[commit]}) does not apply to {bad} (anchor moved); left out")
    for path, t in texts.items():   # a file is written once, with the commits that applied
        f = root / path
        if f.read_text() != t:
            f.write_text(t)
    taken = sum(len(u.split("+")) for u in order if u not in left_out)   # a unit "a+b" is two or more upstream commits applied together
    if changed == 0 and not left_out:
        print("patch-wine-upstream-misc-fixes: already applied")
    else:
        print(f"patch-wine-upstream-misc-fixes: applied ({changed} hunks of {taken} upstream fixes; {already} already in; {len(left_out)} left out)")


if __name__ == "__main__":
    main()
