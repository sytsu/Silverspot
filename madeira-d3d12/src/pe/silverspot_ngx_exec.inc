/* SPDX-License-Identifier: GPL-3.0-only */
/* Silverspot (2026-12-04): DLSS Super Resolution on MetalFX's temporal scaler for Direct3D 12 (brief G1), the replay half.
 *
 * Included by madeira_d3d12.c after exec_resolve. _nvngx.dll's NVSDK_NGX_D3D12_EvaluateFeature (build/silverspot-nvngx) records one
 * MC_TSCALE command through MadeiraD3D12TemporalScale (silverspot_ngx_export.inc); at replay it ends the open encoder, applies pending
 * clears and encodes MTLFXTemporalScaler on the list's command buffer, waiting for and updating the device fence like the present
 * path's spatial scaler. Scalers are made once per size and format set (synchronous initialisation) and kept. Motion vectors must be at
 * render resolution in RG16Float, RG32Float or RGBA16Float (DXMT's D3D11 path also converts integer formats and display-resolution
 * vectors; _nvngx.dll refuses display-resolution vectors at CreateFeature). Log tag: [dlss]. Untested on a device. */

struct ss_tscaler { obj_handle_t dev, scaler; UINT cpf, opf, dpf, mpf, iw, ih, ow, oh, autoexp; };
static struct ss_tscaler g_ss_tscalers[8];
static SRWLOCK g_ss_tscaler_lock = SRWLOCK_INIT;
static volatile LONG g_ss_tscale_said, g_ss_tscale_count;

static enum WMTPixelFormat ss_tscale_mv_format(enum WMTPixelFormat pf) {
    switch (pf) {
    case WMTPixelFormatRG16Float: case WMTPixelFormatRG32Float: case WMTPixelFormatRGBA16Float: return pf;
    default: return WMTPixelFormatInvalid;
    }
}

/* SILVERSPOT_DLSS_MAX_SCALE: this device's MTLFXTemporalScalerDescriptor.supportedInputContentMaxScale (SilverspotDLSS.swift). */
static float ss_tscale_max_scale(void) {
    static float v;
    if (!v) {
        char b[32] = {0};
        float f = GetEnvironmentVariableA("SILVERSPOT_DLSS_MAX_SCALE", b, sizeof b) ? (float)atof(b) : 0.0f;
        v = f >= 1.0f && f <= 3.0f ? f : 2.0f;
    }
    return v;
}

static obj_handle_t ss_tscaler_get(struct mad_exec *e, const struct mad_cmd *c, enum WMTPixelFormat mpf) {
    struct mad_resource *col = c->u.tscale.color, *out = c->u.tscale.output, *dep = c->u.tscale.depth;
    obj_handle_t dev = e->q->device->mtl_device, s = 0;
    UINT autoexp = (c->u.tscale.flags & 4) ? 1 : 0, i, free_at = 8;
    struct WMTFXTemporalScalerInfo info;
    AcquireSRWLockExclusive(&g_ss_tscaler_lock);
    for (i = 0; i < 8; i++) {
        struct ss_tscaler *t = &g_ss_tscalers[i];
        if (!t->scaler) { if (free_at == 8) free_at = i; continue; }
        if (t->dev == dev && t->cpf == (UINT)col->tex_pf && t->opf == (UINT)out->tex_pf && t->dpf == (UINT)dep->tex_pf && t->mpf == (UINT)mpf
            && t->iw == col->width && t->ih == col->height && t->ow == out->width && t->oh == out->height && t->autoexp == autoexp) { s = t->scaler; break; }
    }
    if (!s) {
        memset(&info, 0, sizeof info);
        info.color_format = col->tex_pf; info.output_format = out->tex_pf; info.depth_format = dep->tex_pf; info.motion_format = mpf;
        info.input_width = col->width; info.input_height = col->height; info.output_width = out->width; info.output_height = out->height;
        info.input_content_min_scale = 1.0f; info.input_content_max_scale = ss_tscale_max_scale();
        info.auto_exposure = autoexp != 0; info.input_content_properties_enabled = true; info.requires_synchronous_initialization = true;
        s = MTLDevice_newTemporalScaler(dev, &info);
        d3d12_log("[dlss] MetalFX temporal scaler %ux%u -> %ux%u (color %u, output %u, depth %u, motion %u, auto exposure %u, max scale %.2f): %s\n",
                  col->width, col->height, out->width, out->height, (unsigned)col->tex_pf, (unsigned)out->tex_pf, (unsigned)dep->tex_pf,
                  (unsigned)mpf, autoexp, info.input_content_max_scale, s ? "made" : "FAILED");
        if (s) {
            if (free_at == 8) { NSObject_release(g_ss_tscalers[7].scaler); free_at = 7; }   /* the oldest slot goes; the cache is for resizes */
            g_ss_tscalers[free_at].dev = dev; g_ss_tscalers[free_at].scaler = s;
            g_ss_tscalers[free_at].cpf = (UINT)col->tex_pf; g_ss_tscalers[free_at].opf = (UINT)out->tex_pf;
            g_ss_tscalers[free_at].dpf = (UINT)dep->tex_pf; g_ss_tscalers[free_at].mpf = (UINT)mpf;
            g_ss_tscalers[free_at].iw = col->width; g_ss_tscalers[free_at].ih = col->height;
            g_ss_tscalers[free_at].ow = out->width; g_ss_tscalers[free_at].oh = out->height; g_ss_tscalers[free_at].autoexp = autoexp;
        }
    }
    ReleaseSRWLockExclusive(&g_ss_tscaler_lock);
    return s;
}

static void ss_exec_tscale(struct mad_exec *e, const struct mad_cmd *c) {
    struct mad_resource *col = c->u.tscale.color, *out = c->u.tscale.output, *dep = c->u.tscale.depth;
    struct mad_resource *mv = c->u.tscale.motion, *ex = c->u.tscale.exposure;
    struct WMTFXTemporalScalerProps p;
    enum WMTPixelFormat mpf;
    obj_handle_t scaler, ff;
    if (!col || !out || !dep || !mv || !col->texture || !out->texture || !dep->texture || !mv->texture || !e->cb) { MAD_SKIP(e); return; }
    mpf = ss_tscale_mv_format(mv->tex_pf);
    if (mpf == WMTPixelFormatInvalid) {
        if (InterlockedIncrement(&g_ss_tscale_said) <= 3)
            d3d12_log("[dlss] skipped: motion vectors in Metal format %u (RG16Float, RG32Float or RGBA16Float only)\n", (unsigned)mv->tex_pf);
        MAD_SKIP(e); return;
    }
    if (!(scaler = ss_tscaler_get(e, c, mpf))) { MAD_SKIP(e); return; }
    exec_end(e);
    while (e->npend) exec_flush_clear(e, 0);
    memset(&p, 0, sizeof p);
    p.input_content_width = c->u.tscale.w ? c->u.tscale.w : col->width;
    p.input_content_height = c->u.tscale.h ? c->u.tscale.h : col->height;
    p.reset = (c->u.tscale.flags & 1) != 0;
    p.depth_reversed = (c->u.tscale.flags & 2) != 0;
    p.motion_vector_scale_x = c->u.tscale.mvx; p.motion_vector_scale_y = c->u.tscale.mvy;
    p.jitter_offset_x = c->u.tscale.jx; p.jitter_offset_y = c->u.tscale.jy;
    p.pre_exposure = c->u.tscale.pre > 0.0f ? c->u.tscale.pre : 1.0f;
    /* As the present path's spatial scaler: the scaler waits for the device fence and updates it, and what follows waits again. */
    ff = e->q->device->enc_fence;
    MTLCommandBuffer_encodeTemporalScale(e->cb, scaler, col->texture, out->texture, dep->texture, mv->texture,
                                         ex && ex->texture ? ex->texture : 0, ff, &p);
    e->wr_all = 1; e->fence_needed = 1;
    e->f6_sync_needed = 1; e->f6_list_start = 1;
    if (InterlockedIncrement(&g_ss_tscale_count) == 1)
        d3d12_log("[dlss] first MetalFX temporal upscale: %ux%u of %ux%u -> %ux%u, jitter %.3f %.3f, motion scale %.1f %.1f\n",
                  p.input_content_width, p.input_content_height, col->width, col->height, out->width, out->height,
                  p.jitter_offset_x, p.jitter_offset_y, p.motion_vector_scale_x, p.motion_vector_scale_y);
}
