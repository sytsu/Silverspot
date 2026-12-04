/* SPDX-License-Identifier: GPL-3.0-only */
/* Silverspot (2026-12-04): DLSS Super Resolution on MetalFX's temporal scaler for Direct3D 12 (brief G1), the recording half.
 *
 * Included at the end of madeira_d3d12.c. _nvngx.dll (build/silverspot-nvngx/nvngx_d3d12.cpp) finds this export in d3d12.dll by name:
 * desc NULL asks whether this device has the temporal scaler (S_OK) or not (E_NOTIMPL); otherwise one MC_TSCALE command is recorded
 * into the list, replayed by ss_exec_tscale (silverspot_ngx_exec.inc). A list that is not this runtime's (another d3d12.dll, a wrapper)
 * gets E_NOINTERFACE, and _nvngx.dll reports DLSS as unavailable. */

struct ss_tscale_desc {          /* the same layout in nvngx_d3d12.cpp */
    UINT size;                   /* sizeof (struct ss_tscale_desc) */
    ID3D12Resource *color, *output, *depth, *motion, *exposure;
    UINT width, height;          /* the render subrect (0: the whole color texture) */
    float jitter_x, jitter_y, mv_scale_x, mv_scale_y, pre_exposure;
    UINT reset, depth_reversed, auto_exposure;
};

__declspec(dllexport) HRESULT MadeiraD3D12TemporalScale(ID3D12GraphicsCommandList *list, const struct ss_tscale_desc *d) {
    struct mad_list *l = (struct mad_list *)list;
    struct mad_cmd *c;
    if (!l || l->vtbl != &g_list_vtbl) return E_NOINTERFACE;
    if (!d) return l->device && MTLDevice_supportsFXTemporalScaler(l->device->mtl_device) ? S_OK : E_NOTIMPL;
    if (d->size < sizeof *d || !d->color || !d->output || !d->depth || !d->motion) return E_INVALIDARG;
    if (!(c = mad_list_push(l, MC_TSCALE))) return E_OUTOFMEMORY;
    c->u.tscale.color = (struct mad_resource *)d->color; c->u.tscale.output = (struct mad_resource *)d->output;
    c->u.tscale.depth = (struct mad_resource *)d->depth; c->u.tscale.motion = (struct mad_resource *)d->motion;
    c->u.tscale.exposure = (struct mad_resource *)d->exposure;
    c->u.tscale.w = d->width; c->u.tscale.h = d->height;
    c->u.tscale.flags = (d->reset ? 1u : 0u) | (d->depth_reversed ? 2u : 0u) | (d->auto_exposure ? 4u : 0u);
    c->u.tscale.jx = d->jitter_x; c->u.tscale.jy = d->jitter_y;
    c->u.tscale.mvx = d->mv_scale_x; c->u.tscale.mvy = d->mv_scale_y; c->u.tscale.pre = d->pre_exposure;
    return S_OK;
}
