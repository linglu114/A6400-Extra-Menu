/* Native Sony A6400 MENU Full-Touch Integration (MTF2).
 *
 * Adapted under the MIT License from ivica00/bionz-x-research
 * `mods/menu_touch_full/menu_touch_full.c` (MenuTouchFull v3, commit ffa974b,
 * hardware-verified on ILCE-6400 v2.00 in E0520/E0522).
 *
 * The A6400 port keeps the author's dual internal mouse-handler hooks, but
 * loads the hook module from the existing UI loader instead of sharing a
 * libObj.so RX cave. The hook runs while Sony's original MENU event stack is
 * still active; the old animate()-tick dispatch remains disabled when the
 * install transaction succeeds.
 *
 * Safety contract:
 *  - Verifies libObj.so, viewUnified2.so, and CautionConfig.so load bases via
 *    dladdr() (without dereferencing unmapped memory) AND validates 14 exact
 *    8-byte machine-code prologues before enabling.
 *  - On non-matching cameras/firmware (e.g. ILCE-6100), self-disables cleanly
 *    with zero memory dereferences to firmware internals.
 *  - Suppressed whenever our Film Menu overlay or Album Preview is open, or
 *    when the user toggles native MENU touch OFF.
 */
#ifndef A6400_MTF2_NATIVE_TOUCH_H
#define A6400_MTF2_NATIVE_TOUCH_H

#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifndef MTF2_MAX_TABS
#define MTF2_MAX_TABS   6u
#endif
#define MTF2_MAX_PAGES  15u
#define MTF2_MAX_ROWS   6u
#define MTF2_MAX_NODE_ITEMS 256u
#define MTF2_MAX_POPUP_ITEMS 256u

#define MTF2_ACT_NONE         0u
#define MTF2_ACT_TAB          1u
#define MTF2_ACT_PAGE         2u
#define MTF2_ACT_ROW_SELECT   3u
#define MTF2_ACT_ROW_ENTER    4u
#define MTF2_ACT_SWIPE_PAGE   5u
#define MTF2_ACT_POPUP_SELECT 6u
#define MTF2_ACT_POPUP_SCROLL 7u
#define MTF2_ACT_POPUP_CANCEL 8u
#define MTF2_ACT_GLOBAL_CATEGORY 9u

#define MTF2_POPUP_BRANCH_NONE          0u
#define MTF2_POPUP_BRANCH_INVALID_NODE  1u
#define MTF2_POPUP_BRANCH_INVALID_COUNT 2u
#define MTF2_POPUP_BRANCH_PREVIEW       3u
#define MTF2_POPUP_BRANCH_CONFIRM       4u
#define MTF2_POPUP_BRANCH_NATIVE_CANCEL 6u
#define MTF2_POPUP_BRANCH_NO_HIT        7u
#define MTF2_POPUP_BRANCH_UNSUPPORTED   8u
#define MTF2_POPUP_BRANCH_SCROLL        9u
#define MTF2_POPUP_BRANCH_NODE_SELECT   11u
#define MTF2_POPUP_BRANCH_INVALID_TYPE  12u
#define MTF2_POPUP_BRANCH_GENERIC_CONFIRM 13u
#define MTF2_POPUP_BRANCH_GENERIC_CANCEL  14u

struct mtf2_point {
    float x;
    float y;
};

struct mtf2_profile {
    uint32_t ev_ctor, op_new, evmgr_push, inh_mode, evmgr_ptr, vm_ptr;
    uint32_t apply_pop, main_st, popup_up, popup_down, binding, cancel_pop;
    uint32_t enter_sel, refresh, pop_open, confirm_pop, set_pop_row;
    uint32_t view_vtbl, menu_vtbl;
    uint32_t idx_child, sel_idx, set_sel_idx, node_vtbl;
    uint32_t flags;
    uint32_t global_vtbl, global_alt_vtbl, global_layout_vtbl;
    uint32_t global_id_slot, global_set_idx, global_update, global_open;
    uint32_t global_check_btn;
    uint32_t popup_cast, list_popup_cast;
    uint32_t popup_set_hlt, popup_move_hlt, popup_confirm, popup_close;
    uint32_t item_selectable;
    uint32_t set_model, model_commit, view_alt_vtbl;
};

#define MTF2_PROFILE_FLAG_CN_OP_NEW 1u

struct mtf2_ctx {
    int supported;
    int was_pressed;
    int press_valid;
    int16_t press_x;
    int16_t press_y;
    int16_t last_x;
    int16_t last_y;
    uint32_t last_action;
    uint32_t hits;
    uint32_t probe_stage;
    uint32_t refresh_menu;
    int swipe_consumed;
    int swipe_attempted;
    int refreshing_menu;
#if defined(__arm__) && !defined(A6400_MTF2_HOST_MOCK)
    uint32_t (*lookup)(uint32_t, uint32_t, uint32_t, uint32_t *);
    int (*is_hit)(uint32_t, const struct mtf2_point *);
    uint32_t (*get_widget)(uint32_t, uint32_t);
    uint32_t obj_base;
    uint32_t vu2_base;
    uint32_t cc_base;
    const struct mtf2_profile *prof;
    uint32_t global_view_cache;
    uint32_t setting_view_cache;
    uint32_t setting_view_menu;
#ifdef A6400_MTF2_HOOK_DIAG
    uint32_t diag_stage;
    uint32_t diag_lookup_err;
    uint32_t diag_menu;
    uint32_t diag_menu_vtbl;
    uint32_t diag_expected_vtbl;
    uint32_t diag_menu_self;
    uint32_t diag_main_state;
    uint32_t diag_press_err;
    uint32_t diag_press_menu;
    uint32_t diag_pre_err;
    uint32_t diag_pre_menu;
    uint32_t diag_layouter;
    uint32_t diag_expected_bucket;
    uint32_t diag_layout_count;
    uint32_t diag_layout_ids[32];
    uint32_t diag_pairs_checked;
    uint32_t diag_match_layout;
    uint32_t diag_match_view;
    uint32_t diag_match_err;
    uint32_t diag_match_menu;
    uint32_t diag_match_vtbl;
    uint32_t diag_match_self;
    uint32_t diag_fixed_view_err;
    uint32_t diag_global_dispatch_stage;
    uint32_t diag_global_scan_bytes;
    uint32_t diag_global_scan_maps;
    uint32_t diag_global_candidates;
    uint32_t diag_global_last_view;
    uint32_t diag_global_last_controller;
    uint32_t diag_global_last_count;
    uint32_t diag_global_last_current;
    uint32_t diag_global_last_widgets;
    uint32_t diag_global_last_buttons;
    uint32_t diag_global_last_hits;
    int16_t diag_x;
    int16_t diag_y;
    uint32_t diag_has_press;
    uint32_t diag_popup;
    uint32_t diag_popup_open;
    uint32_t diag_pnode;
    uint32_t diag_pnode_vtbl;
    uint32_t diag_popup_total;
    uint32_t diag_popup_visible;
    uint32_t diag_popup_top;
    uint32_t diag_popup_hlt;
    uint32_t diag_popup_item;
    uint32_t diag_popup_event;
    uint32_t diag_menu_selected;
    uint32_t diag_view;
    uint32_t diag_view_vtbl;
    uint32_t diag_view_mode;
    uint32_t diag_view_widget;
    uint32_t diag_popup_branch;
    uint32_t diag_popup_hit_mask;
    uint32_t diag_model_view_source;
    uint32_t diag_model_stage;
    uint32_t diag_model_node;
    uint32_t diag_model_item;
#endif
#endif
};

static inline int mtf2_iabs(int v) { return v < 0 ? -v : v; }

#if defined(__arm__) && !defined(A6400_MTF2_HOST_MOCK)

static inline uint32_t mtf2_rd32(uint32_t addr, unsigned off) {
    return *(const volatile uint32_t *)(uintptr_t)(addr + off);
}

static inline unsigned mtf2_rd8(uint32_t addr, unsigned off) {
    return *(const volatile uint8_t *)(uintptr_t)(addr + off);
}

static int mtf2_match8(uint32_t addr, const unsigned char expected[8]) {
    return memcmp((const void *)(uintptr_t)addr, expected, 8u) == 0;
}

static int mtf2_code_ptr_in_module(const void *fn, uint32_t module_base) {
    Dl_info info;
    if (!fn || !module_base) return 0;
    memset(&info, 0, sizeof(info));
    return dladdr(fn, &info) != 0 &&
           info.dli_fbase == (void *)(uintptr_t)module_base;
}

static uint32_t mtf2_find_module_base(const char *suffix) {
    int fd = (int)syscall(SYS_open, "/proc/self/maps", 0, 0);
    if (fd < 0) return 0u;
    size_t slen = strlen(suffix);
    char buf[1024], line[256];
    unsigned pos = 0u;
    uint32_t found = 0u;
    ssize_t n;
    while (!found && (n = (ssize_t)syscall(SYS_read, fd, buf, sizeof(buf))) > 0) {
        for (ssize_t i = 0; i < n; ++i) {
            char c = buf[i];
            if (c == '\n') {
                line[pos] = 0;
                if (pos >= 32u && pos >= slen && strstr(line, "r-xp 00000000") &&
                    strcmp(line + pos - slen, suffix) == 0) {
                    uint32_t v = 0u;
                    unsigned k = 0u;
                    for (; k < pos && line[k] != '-'; ++k) {
                        char h = line[k];
                        unsigned d = (h >= '0' && h <= '9') ? (unsigned)(h - '0') :
                                     (h >= 'a' && h <= 'f') ? (unsigned)(h - 'a' + 10) : 16u;
                        if (d >= 16u) { k = 0u; break; }
                        v = (v << 4) | d;
                    }
                    if (k >= 6u) { found = v; break; }
                }
                pos = 0u;
            } else if (pos + 1u < sizeof(line)) {
                line[pos++] = c;
            }
        }
    }
    (void)syscall(SYS_close, fd);
    return found;
}

static int mtf2_range_is_mapped(uint32_t address, uint32_t size) {
    if (!address || !size || address > UINT32_MAX - size) return 0;
    int fd = (int)syscall(SYS_open, "/proc/self/maps", 0, 0);
    if (fd < 0) return 0;
    char buf[1024], line[256];
    unsigned pos = 0u;
    ssize_t n;
    int found = 0;
    while (!found &&
           (n = (ssize_t)syscall(SYS_read, fd, buf, sizeof(buf))) > 0) {
        for (ssize_t i = 0; i < n; ++i) {
            char c = buf[i];
            if (c == '\n') {
                line[pos] = 0;
                unsigned lo = 0u, hi = 0u;
                char perms[5] = {0};
                if (sscanf(line, "%x-%x %4s", &lo, &hi, perms) == 3 &&
                    perms[0] == 'r' &&
                    address >= lo && address < hi &&
                    size <= hi - address) {
                    found = 1;
                    break;
                }
                pos = 0u;
            } else if (pos + 1u < sizeof(line)) {
                line[pos++] = c;
            }
        }
    }
    (void)syscall(SYS_close, fd);
    return found;
}

static int mtf2_global_view_valid(const struct mtf2_ctx *ctx, uint32_t view) {
    if (!view || !ctx->prof || !mtf2_range_is_mapped(view, 0x158u))
        return 0;
    uint32_t primary = ctx->vu2_base + ctx->prof->global_vtbl;
    uint32_t alt = ctx->vu2_base + ctx->prof->global_alt_vtbl;
    if (mtf2_rd32(view, 0u) != primary ||
        mtf2_rd32(view, 0x28u) != alt)
        return 0;
    uint32_t controller = mtf2_rd32(view, 0x14cu);
    if (!controller || !mtf2_range_is_mapped(controller, 0x20u) ||
        mtf2_rd32(controller, 0u) !=
            ctx->vu2_base + ctx->prof->global_layout_vtbl)
        return 0;
    uint32_t count = mtf2_rd32(controller, 0x0cu);
    /* The controller's selected index can survive a mode transition while
     * referring to the previous category set. It is safe to rewrite it when a
     * button is actually hit, but it is not evidence that this view is stale. */
    return count >= 1u && count <= MTF2_MAX_TABS;
}

static uint32_t mtf2_handle_global_menu(struct mtf2_ctx *ctx, uint32_t view,
                                        int16_t x, int16_t y);

static uint32_t mtf2_scan_global_hit(struct mtf2_ctx *ctx,
                                     int16_t x, int16_t y) {
    FILE *fp = fopen("/proc/self/maps", "r");
    if (!fp) return 0u;
    int memfd = (int)syscall(SYS_open, "/proc/self/mem", 0, 0);
    if (memfd < 0) {
        fclose(fp);
        return 0u;
    }
    const uint32_t scan_limit = 64u * 1024u * 1024u;
    uint32_t scanned = 0u;
    uint32_t action = MTF2_ACT_NONE;
    uint32_t seen[16];
    unsigned seen_count = 0u;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_scan_bytes = 0u;
    ctx->diag_global_scan_maps = 0u;
    ctx->diag_global_candidates = 0u;
#endif
    char line[512];
    while (action == MTF2_ACT_NONE && scanned < scan_limit &&
           fgets(line, sizeof(line), fp)) {
        unsigned lo = 0u, hi = 0u;
        char perms[5] = {0};
        char path[256] = {0};
        int fields = sscanf(line, "%x-%x %4s %*s %*s %*s %255s",
                            &lo, &hi, perms, path);
        if (fields < 3 || !hi || hi <= lo ||
            perms[0] != 'r' || perms[1] != 'w')
            continue;
        int heap_like = fields < 4 || !path[0] ||
                        strstr(path, "[heap]") ||
                        strstr(path, "[anon") ||
                        strstr(path, "/dev/ashmem") ||
                        strstr(path, "memfd:");
        if (!heap_like || hi - lo < 0x158u) continue;
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_global_scan_maps++;
#endif

        uint8_t buffer[16384];
        uint32_t cursor = (lo + 3u) & ~3u;
        while (action == MTF2_ACT_NONE && cursor + sizeof(uint32_t) <= hi &&
               scanned < scan_limit) {
            size_t request = hi - cursor;
            if (request > sizeof(buffer)) request = sizeof(buffer);
            if (request > scan_limit - scanned) request = scan_limit - scanned;
            if (request < sizeof(uint32_t)) break;
            ssize_t n = pread(memfd, buffer, request, (off_t)cursor);
            if (n < (ssize_t)sizeof(uint32_t)) break;
            for (ssize_t at = 0;
                 at + (ssize_t)sizeof(uint32_t) <= n; at += 4) {
                uint32_t vptr;
                memcpy(&vptr, buffer + at, sizeof(vptr));
                uint32_t object = 0u;
                if (vptr == ctx->vu2_base + ctx->prof->global_vtbl)
                    object = cursor + (uint32_t)at;
                else if (vptr == ctx->vu2_base + ctx->prof->global_alt_vtbl &&
                         (uint32_t)at >= 0x28u)
                    object = cursor + (uint32_t)at - 0x28u;
                if (!object || object < lo || object > hi - 0x158u ||
                    !mtf2_global_view_valid(ctx, object))
                    continue;
                unsigned duplicate = 0u;
                for (unsigned i = 0u; i < seen_count; ++i) {
                    if (seen[i] == object) {
                        duplicate = 1u;
                        break;
                    }
                }
                if (duplicate) continue;
                if (seen_count < sizeof(seen) / sizeof(seen[0]))
                    seen[seen_count++] = object;
#ifdef A6400_MTF2_HOOK_DIAG
                ctx->diag_global_candidates++;
#endif
                action = mtf2_handle_global_menu(ctx, object, x, y);
                if (action != MTF2_ACT_NONE) break;
            }
            scanned += (uint32_t)n;
            cursor += (uint32_t)n & ~3u;
        }
    }
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_scan_bytes = scanned;
#endif
    (void)syscall(SYS_close, memfd);
    fclose(fp);
    return action;
}

static int mtf2_probe_fail(struct mtf2_ctx *ctx, uint32_t stage) {
    ctx->probe_stage = stage;
    return 0;
}

static int mtf2_probe_and_init(struct mtf2_ctx *ctx) {
    memset(ctx, 0, sizeof(*ctx));
    void *lookup_sym = dlsym(RTLD_DEFAULT,
        "_ZN2ux6wgtlay14WidgetLayouter9getWidgetEjjjRNS0_9ErrorCodeE");
    void *ishit_sym = dlsym(RTLD_DEFAULT,
        "_ZN2ux6wgtsys6Widget5isHitERKNS_4core7Vector2E");
    void *widget_sym = dlsym(RTLD_DEFAULT, "_ZN8ViewBase9getWidgetEj");
    if (!lookup_sym) return mtf2_probe_fail(ctx, 1u);
    if (!ishit_sym) return mtf2_probe_fail(ctx, 2u);

    Dl_info i_obj, i_ishit, i_widget, i_cc;
    memset(&i_obj, 0, sizeof(i_obj));
    memset(&i_ishit, 0, sizeof(i_ishit));
    memset(&i_widget, 0, sizeof(i_widget));
    if (!dladdr(lookup_sym, &i_obj) || !i_obj.dli_fbase)
        return mtf2_probe_fail(ctx, 3u);
    if (!dladdr(ishit_sym, &i_ishit) || !i_ishit.dli_fbase)
        return mtf2_probe_fail(ctx, 4u);
    uint32_t obj_b = (uint32_t)(uintptr_t)i_obj.dli_fbase;
    if (i_ishit.dli_fbase != i_obj.dli_fbase)
        return mtf2_probe_fail(ctx, 5u);
    if (widget_sym &&
        (!dladdr(widget_sym, &i_widget) || !i_widget.dli_fbase))
        widget_sym = NULL;
    if (widget_sym && i_widget.dli_fbase != i_obj.dli_fbase)
        widget_sym = NULL;
    /* viewUnified2.so is loaded outside our RTLD_DEFAULT search scope on the
     * Jiangsu A6400. Resolve its base from the process map, matching the
     * original MenuTouchFull loader's module-relative approach. */
    uint32_t vu2_b = mtf2_find_module_base("b/viewUnified2.so");
    ctx->obj_base = obj_b;
    if (!vu2_b) return mtf2_probe_fail(ctx, 6u);
    uint32_t cc_b = mtf2_find_module_base("/CautionConfig.so");
    ctx->vu2_base = vu2_b;
    if (!cc_b) return mtf2_probe_fail(ctx, 7u);
    ctx->cc_base = cc_b;

    /* Module-relative profile table (ILCE-6400 / ILCE-6100). Each entry is
     * guarded by 10 exact 8-byte machine-code fingerprints + dladdr base check. */
    static const struct mtf2_profile profiles[2] = {
        { /* ILCE-6400 v2.00 */
            0x000fce20u, 0x000fd974u, 0x00100d5cu, 0x00606814u, 0x01371984u, 0x014257ecu,
            0x00212ca4u, 0x005aa534u, 0x005ab34cu, 0x005ab376u, 0x005ab430u, 0x005ab84cu,
            0x005ac044u, 0x005ac110u, 0x005afb60u, 0x005b038au, 0x005b0f10u,
            0x008e2270u, 0x009391d0u,
            0x007c6bbau, 0x007c6c16u, 0x007c70dau, 0x00ab9400u,
            0u,
            0x008e1458u, 0x008e15bcu, 0x008e0ff8u,
            0x000949790u, 0x001f9d0au, 0x001f9930u, 0x001f98f4u,
            0x005a2a1cu,
            0x005a4da0u, 0x005af6a4u, 0x005a6e44u, 0x005a6e78u,
            0x005a5ab2u, 0x005a5158u, 0x007c6f04u, 0x002ff0ccu, 0x0020b580u,
            0x008e23f0u
        },
        { /* ILCE-6400 v2.00 alternate build (China/Jiangsu production) */
            0x000fce20u, 0x000fd974u, 0x00100d5cu, 0x0060688cu, 0x01371984u, 0x014257ecu,
            0x00212ca4u, 0x005aa534u, 0x005ab34cu, 0x005ab376u, 0x005ab430u, 0x005ab84cu,
            0x005ac044u, 0x005ac110u, 0x005afb60u, 0x005b038au, 0x005b0f10u,
            0x008e2270u, 0x009391d0u,
            0x007c6bbau, 0x007c6c16u, 0x007c70dau, 0x00ab9400u,
            MTF2_PROFILE_FLAG_CN_OP_NEW,
            0x008e1458u, 0x008e15bcu, 0x008e0ff8u,
            0x000949790u, 0x001f9d0au, 0x001f9930u, 0x001f98f4u,
            0x005a2a1cu,
            0x005a4da0u, 0x005af6a4u, 0x005a6e44u, 0x005a6e78u,
            0x005a5ab2u, 0x005a5158u, 0x007c6f04u, 0x002ff0ccu, 0x0020b580u,
            0x008e23f0u
        }
    };
    static const unsigned char fp_ev_ctor[8]     = {0x12,0xc6,0x8f,0xe2,0x6d,0xca,0x8c,0xe2};
    static const unsigned char fp_op_new[8]      = {0x12,0xc6,0x8f,0xe2,0x6d,0xca,0x8c,0xe2};
    static const unsigned char fp_op_new_cn[8]   = {0x12,0xc6,0x8f,0xe2,0x6c,0xca,0x8c,0xe2};
    static const unsigned char fp_evmgr_push[8]  = {0x78,0x47,0xc0,0x46,0x12,0xc6,0x8f,0xe2};
    static const unsigned char fp_inh_mode[8]    = {0x98,0xb5,0x00,0xaf,0x90,0xf8,0x21,0x40};
    static const unsigned char fp_apply_pop[8]   = {0x2d,0xe9,0xf0,0x43,0x93,0xb0,0x4f,0xf0};
    static const unsigned char fp_main_st[8]     = {0xd0,0xf8,0xe0,0x01,0x80,0xb5,0xa0,0xf1};
    static const unsigned char fp_binding[8]     = {0xb0,0xb5,0x00,0xf5,0xc2,0x35,0x8a,0xb0};
    static const unsigned char fp_refresh[8]     = {0x00,0xf5,0xc2,0x33,0x03,0xf5,0x2a,0x73};
    static const unsigned char fp_pop_open[8]    = {0x00,0xf5,0xc8,0x40,0x80,0xb5,0x00,0xaf};
    static const unsigned char fp_set_pop_row[8] = {0xb0,0xb5,0x00,0xaf,0x04,0x46,0x0d,0x46};
    static const unsigned char fp_global_update[8] =
        {0x2d,0xe9,0xf0,0x4f,0x83,0xb0,0x04,0x46};
    static const unsigned char fp_global_open[8] =
        {0xb0,0xb5,0x04,0x46,0x00,0xaf,0xd0,0xf8};
    static const unsigned char fp_global_set_idx[8] =
        {0x80,0xb5,0x00,0xaf,0x41,0x61,0x80,0xbd};
    static const unsigned char fp_global_check_btn[8] =
        {0x80,0xb5,0x00,0xaf,0xbd,0xe8,0x80,0x40};
    static const unsigned char fp_popup_cast[8] =
        {0xb0,0xb5,0x05,0x46,0x07,0x4c,0x00,0xaf};
    static const unsigned char fp_popup_set_hlt[8] =
        {0xb0,0xb5,0x00,0xaf,0x04,0x46,0x0d,0x46};
    static const unsigned char fp_popup_move_hlt[8] =
        {0xf8,0xb5,0x00,0xaf,0x04,0x46,0x0e,0x46};
    static const unsigned char fp_popup_confirm[8] =
        {0x2d,0xe9,0xf0,0x41,0x04,0x46,0x00,0xaf};
    static const unsigned char fp_popup_close[8] =
        {0x2d,0xe9,0xf8,0x43,0x03,0x21,0x00,0xaf};
    static const unsigned char fp_item_selectable[8] =
        {0x80,0xb5,0x82,0xb0,0x00,0xaf,0x3a,0x1d};
    static const unsigned char fp_set_model[8] =
        {0xb0,0xb5,0x82,0xb0,0x04,0x46,0x00,0xaf};
    static const unsigned char fp_model_commit[8] =
        {0xf8,0xb5,0x04,0x46,0x00,0xaf,0x15,0x46};

    int cc_sel_ok = 0;
    for (unsigned pi = 0u; pi < sizeof(profiles) / sizeof(profiles[0]); ++pi) {
        const struct mtf2_profile *p = &profiles[pi];
        const unsigned char *op_new_fp =
            (p->flags & MTF2_PROFILE_FLAG_CN_OP_NEW) ? fp_op_new_cn : fp_op_new;
        memset(&i_cc, 0, sizeof(i_cc));
        if (!dladdr((void *)(uintptr_t)(cc_b + p->sel_idx), &i_cc) ||
            i_cc.dli_fbase != (void *)(uintptr_t)cc_b) {
            continue;
        }
        cc_sel_ok = 1;
        if (mtf2_match8(obj_b + p->ev_ctor, fp_ev_ctor) &&
            mtf2_match8(obj_b + p->op_new, op_new_fp) &&
            mtf2_match8(obj_b + p->evmgr_push, fp_evmgr_push) &&
            mtf2_match8(obj_b + p->inh_mode, fp_inh_mode) &&
            mtf2_match8(vu2_b + p->apply_pop, fp_apply_pop) &&
            mtf2_match8(vu2_b + p->main_st, fp_main_st) &&
            mtf2_match8(vu2_b + p->binding, fp_binding) &&
            mtf2_match8(vu2_b + p->refresh, fp_refresh) &&
            mtf2_match8(vu2_b + p->pop_open, fp_pop_open) &&
            mtf2_match8(vu2_b + p->set_pop_row, fp_set_pop_row) &&
            mtf2_match8(vu2_b + p->global_update, fp_global_update) &&
            mtf2_match8(vu2_b + p->global_open, fp_global_open) &&
            mtf2_match8(vu2_b + p->global_set_idx, fp_global_set_idx) &&
            mtf2_match8(vu2_b + p->global_check_btn, fp_global_check_btn) &&
            mtf2_match8(vu2_b + p->popup_cast, fp_popup_cast) &&
            mtf2_match8(vu2_b + p->list_popup_cast, fp_popup_cast) &&
            mtf2_match8(vu2_b + p->popup_set_hlt, fp_popup_set_hlt) &&
            mtf2_match8(vu2_b + p->popup_move_hlt, fp_popup_move_hlt) &&
            mtf2_match8(vu2_b + p->popup_confirm, fp_popup_confirm) &&
            mtf2_match8(vu2_b + p->popup_close, fp_popup_close) &&
            mtf2_match8(cc_b + p->item_selectable, fp_item_selectable) &&
            mtf2_match8(vu2_b + p->set_model, fp_set_model) &&
            mtf2_match8(vu2_b + p->model_commit, fp_model_commit)) {
            ctx->lookup = (uint32_t (*)(uint32_t, uint32_t, uint32_t, uint32_t *))lookup_sym;
            ctx->is_hit = (int (*)(uint32_t, const struct mtf2_point *))ishit_sym;
            ctx->get_widget = (uint32_t (*)(uint32_t, uint32_t))widget_sym;
            ctx->obj_base = obj_b;
            ctx->vu2_base = vu2_b;
            ctx->cc_base = cc_b;
            ctx->prof = p;
            ctx->supported = 1;
            ctx->probe_stage = 100u;
            return 1;
        }
    }
    return mtf2_probe_fail(ctx, cc_sel_ok ? 20u : 8u);
}

static void mtf2_sync_refresh(const struct mtf2_ctx *ctx, uint32_t menu) {
    void (*binding)(uint32_t) =
        (void (*)(uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->binding + 1u);
    void (*refresh)(uint32_t, uint32_t) =
        (void (*)(uint32_t, uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->refresh + 1u);
    binding(menu);
    refresh(menu, 0u);
}

/* The second-level ViewSettingMenu can be opened directly with MENU, without
 * visiting the first-level category screen. Refresh both that factory-created
 * instance and any instance first observed by the touch state machine, so its
 * rows bind the current camera values before they are displayed or hit-tested. */
static int mtf2_refresh_live_menu(struct mtf2_ctx *ctx, int force) {
    if (!ctx || !ctx->prof || !ctx->lookup || ctx->refreshing_menu)
        return 0;
    uint32_t err = ~0u;
    uint32_t menu = ctx->lookup(0xaadca2c7u, 0xdfdc8dddu, 0xa056f604u, &err);
    if (err || !menu ||
        mtf2_rd32(menu, 0u) != ctx->vu2_base + ctx->prof->menu_vtbl ||
        mtf2_rd32(menu, 0x1cu) != menu ||
        mtf2_rd8(menu, 0x21u) != 2u) {
        ctx->refresh_menu = 0u;
        return 0;
    }
    if (!force && ctx->refresh_menu == menu)
        return 0;
    uint32_t root = mtf2_rd32(menu, 0x186acu);
    if (!root || mtf2_rd32(root, 0u) != ctx->cc_base + ctx->prof->node_vtbl) {
        ctx->refresh_menu = 0u;
        return 0;
    }
    ctx->refreshing_menu = 1;
    mtf2_sync_refresh(ctx, menu);
    ctx->refreshing_menu = 0;
    ctx->refresh_menu = menu;
    return 1;
}

static int mtf2_set_selected_index(struct mtf2_ctx *ctx, uint32_t node,
                                   unsigned index) {
    if (!ctx->prof || !node || !index ||
        !mtf2_range_is_mapped(node, sizeof(uint32_t)))
        return 0;
    int (*selected_index)(uint32_t, unsigned *) =
        (int (*)(uint32_t, unsigned *))(uintptr_t)
            (ctx->cc_base + ctx->prof->sel_idx + 1u);
    void (*set_selected_index)(uint32_t, unsigned) =
        (void (*)(uint32_t, unsigned))(uintptr_t)
            (ctx->cc_base + ctx->prof->set_sel_idx + 1u);
    if (!mtf2_code_ptr_in_module((const void *)selected_index, ctx->cc_base) ||
        !mtf2_code_ptr_in_module((const void *)set_selected_index, ctx->cc_base))
        return 0;
    set_selected_index(node, index);
    unsigned selected = 0;
    return selected_index(node, &selected) == 1 && selected == index;
}

static int mtf2_apply_selected_index(struct mtf2_ctx *ctx, uint32_t node,
                                     unsigned index) {
    if (!ctx->prof || !node || !index ||
        !mtf2_range_is_mapped(node, sizeof(uint32_t)))
        return 0;
    void (*set_selected_index)(uint32_t, unsigned) =
        (void (*)(uint32_t, unsigned))(uintptr_t)
            (ctx->cc_base + ctx->prof->set_sel_idx + 1u);
    if (!mtf2_code_ptr_in_module((const void *)set_selected_index, ctx->cc_base))
        return 0;
    set_selected_index(node, index);
    return 1;
}

static int mtf2_apply_value_to_model(struct mtf2_ctx *ctx,
                                     uint32_t view, uint32_t node,
                                     uint32_t item) {
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_model_node = node;
    ctx->diag_model_item = item;
    ctx->diag_model_stage = 1u;
#endif
    if (!ctx->prof || !ctx->prof->model_commit || !view || !node || !item)
        return 0;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_model_stage = 2u;
#endif
    if (!mtf2_range_is_mapped(view, 0x170u) ||
        !mtf2_range_is_mapped(node, 0x28u) ||
        !mtf2_range_is_mapped(item, 0x28u))
        return 0;
    uint32_t node_vtbl = mtf2_rd32(node, 0u);
    uint32_t item_vtbl = mtf2_rd32(item, 0u);
    uint32_t data_mgr = mtf2_rd32(view, 0x16cu);
    uint32_t data_mgr_vtbl = data_mgr ? mtf2_rd32(data_mgr, 0u) : 0u;
    uint32_t commit = data_mgr_vtbl ? mtf2_rd32(data_mgr_vtbl, 0x3cu) : 0u;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_model_stage = 3u;
#endif
    if (!mtf2_code_ptr_in_module((const void *)node_vtbl, ctx->cc_base) ||
        !mtf2_code_ptr_in_module((const void *)item_vtbl, ctx->cc_base) ||
        !mtf2_range_is_mapped(data_mgr, 4u) ||
        !mtf2_range_is_mapped(data_mgr_vtbl, 0x40u) ||
        !mtf2_range_is_mapped(commit & ~1u, 2u))
        return 0;
    int (*commit_model)(uint32_t, uint32_t, uint32_t) =
        (int (*)(uint32_t, uint32_t, uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->model_commit + 1u);
    if (!mtf2_code_ptr_in_module((const void *)commit_model, ctx->vu2_base)) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_model_stage = 4u;
#endif
        return 0;
    }
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_model_stage = 5u;
#endif
    if (!commit_model(view, node, item)) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_model_stage = 6u;
#endif
        return 0;
    }
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_model_stage = 7u;
#endif
    return 1;
}

static int mtf2_popup_scroll_position(unsigned top, unsigned visible,
                                      unsigned option_count, int down,
                                      unsigned *next_top) {
    if (!next_top || !visible || top >= option_count) return 0;
    unsigned max_top = option_count > visible ? option_count - visible : 0u;
    unsigned target = top;
    if (down) {
        if (top >= max_top) return 0;
        target = top + visible;
        if (target > max_top) target = max_top;
    } else if (top) {
        target = top > visible ? top - visible : 0u;
    } else {
        return 0;
    }
    if (target == top) return 0;
    *next_top = target;
    return 1;
}

static inline unsigned mtf2_popup_visible_count(unsigned option_count) {
    return option_count > MTF2_MAX_ROWS ? MTF2_MAX_ROWS : option_count;
}

static int mtf2_setting_view_valid(const struct mtf2_ctx *ctx,
                                   uint32_t view) {
    if (!ctx->prof || !view || !mtf2_range_is_mapped(view, 0x1a4u))
        return 0;
    uint32_t primary = ctx->vu2_base + ctx->prof->view_vtbl;
    uint32_t alternate = ctx->vu2_base + ctx->prof->view_alt_vtbl;
    if (mtf2_rd32(view, 0u) != primary ||
        mtf2_rd32(view, 0x28u) != alternate)
        return 0;
    uint32_t root = mtf2_rd32(view, 0x1a0u);
    uint32_t controller = mtf2_rd32(view, 0x16cu);
    if (!root || !controller ||
        !mtf2_range_is_mapped(root, 12u) ||
        !mtf2_code_ptr_in_module((const void *)mtf2_rd32(root, 0u),
                                 ctx->cc_base) ||
        !mtf2_range_is_mapped(controller, 4u))
        return 0;
    return 1;
}

static uint32_t mtf2_find_setting_view_in_map(struct mtf2_ctx *ctx,
                                              uint32_t menu) {
    FILE *maps = fopen("/proc/self/maps", "r");
    if (!maps) return 0u;
    uint32_t lo = 0u, hi = 0u;
    char perms[5] = {0};
    char line[512];
    while (fgets(line, sizeof(line), maps)) {
        unsigned start = 0u, end = 0u;
        if (sscanf(line, "%x-%x %4s", &start, &end, perms) != 3)
            continue;
        if (menu >= start && menu < end) {
            lo = start;
            hi = end;
            break;
        }
    }
    fclose(maps);
    if (!lo || !hi || lo >= hi || perms[0] != 'r' || perms[1] != 'w')
        return 0u;

    int memfd = (int)syscall(SYS_open, "/proc/self/mem", 0, 0);
    if (memfd < 0) return 0u;
    const uint32_t scan_limit = 16u * 1024u * 1024u;
    uint32_t scanned = 0u;
    uint32_t cursor = (lo + 3u) & ~3u;
    uint32_t result = 0u;
    unsigned char buffer[16384];
    while (!result && cursor + sizeof(uint32_t) <= hi &&
           scanned < scan_limit) {
        size_t request = hi - cursor;
        if (request > sizeof(buffer)) request = sizeof(buffer);
        if (request > scan_limit - scanned) request = scan_limit - scanned;
        ssize_t n = pread(memfd, buffer, request, (off_t)cursor);
        if (n < (ssize_t)sizeof(uint32_t)) break;
        for (ssize_t at = 0;
             at + (ssize_t)sizeof(uint32_t) <= n; at += 4) {
            uint32_t vptr;
            memcpy(&vptr, buffer + at, sizeof(vptr));
            if (vptr != ctx->vu2_base + ctx->prof->view_vtbl)
                continue;
            uint32_t candidate = cursor + (uint32_t)at;
            if (mtf2_setting_view_valid(ctx, candidate)) {
                result = candidate;
                break;
            }
        }
        scanned += (uint32_t)n;
        cursor += (uint32_t)n & ~3u;
    }
    (void)syscall(SYS_close, memfd);
    return result;
}

static uint32_t mtf2_find_setting_menu_view(struct mtf2_ctx *ctx,
                                            uint32_t menu) {
    if (!ctx->prof || !menu) return 0u;
    if (ctx->setting_view_cache &&
        mtf2_setting_view_valid(ctx, ctx->setting_view_cache)) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_model_view_source = 3u;
#endif
        return ctx->setting_view_cache;
    }
    if (ctx->setting_view_menu == menu &&
        mtf2_setting_view_valid(ctx, ctx->setting_view_cache)) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_model_view_source = 3u;
#endif
        return ctx->setting_view_cache;
    }
    uint32_t vid = mtf2_rd32(menu, 0x14cu);
    uint32_t vm = mtf2_rd32(ctx->obj_base + ctx->prof->vm_ptr, 0u);
    uint32_t view_vtbl = ctx->vu2_base + ctx->prof->view_vtbl;
    if (vm && mtf2_range_is_mapped(vm, 0x24u)) {
        int cnt = (int)mtf2_rd32(vm, 0u);
        uint32_t entries = mtf2_rd32(vm, 0x20u);
        if (entries && cnt > 0 && cnt <= 128 &&
            mtf2_range_is_mapped(entries, (uint32_t)cnt * 16u)) {
            for (int i = 0; i < cnt; i++) {
                uint32_t ent = entries + (uint32_t)i * 16u;
                uint32_t vwrap = mtf2_rd32(ent, 4u);
                if (!vwrap || mtf2_rd32(ent, 8u) != vid) continue;
                if (mtf2_rd32(vwrap, 0u) == view_vtbl) {
                    ctx->setting_view_cache = vwrap;
                    ctx->setting_view_menu = menu;
#ifdef A6400_MTF2_HOOK_DIAG
                    ctx->diag_model_view_source = 1u;
#endif
                    return vwrap;
                }
                uint32_t inner = mtf2_rd32(vwrap, 0x18u);
                if (inner && mtf2_rd32(inner, 0u) == view_vtbl) {
                    ctx->setting_view_cache = inner;
                    ctx->setting_view_menu = menu;
#ifdef A6400_MTF2_HOOK_DIAG
                    ctx->diag_model_view_source = 1u;
#endif
                    return inner;
                }
            }
        }
    }
    uint32_t scanned = mtf2_find_setting_view_in_map(ctx, menu);
    if (scanned) {
        ctx->setting_view_cache = scanned;
        ctx->setting_view_menu = menu;
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_model_view_source = 2u;
#endif
    }
    return scanned;
}

static uint32_t mtf2_find_registered_view(const struct mtf2_ctx *ctx,
                                          uint32_t vtbl_rva,
                                          uint32_t alt_vtbl_rva) {
    uint32_t vm = mtf2_rd32(ctx->obj_base + ctx->prof->vm_ptr, 0u);
    if (!vm || !mtf2_range_is_mapped(vm, 0x24u)) return 0u;
    int cnt = (int)mtf2_rd32(vm, 0u);
    uint32_t entries = mtf2_rd32(vm, 0x20u);
    if (!entries || cnt <= 0 || cnt > 128 ||
        !mtf2_range_is_mapped(entries, (uint32_t)cnt * 16u))
        return 0u;

    uint32_t expected = ctx->vu2_base + vtbl_rva;
    uint32_t expected_alt = ctx->vu2_base + alt_vtbl_rva;
    for (int i = 0; i < cnt; ++i) {
        uint32_t ent = entries + (uint32_t)i * 16u;
        uint32_t view = mtf2_rd32(ent, 4u);
        if (!view || !mtf2_range_is_mapped(view, 0x2cu)) continue;
        if (mtf2_rd32(view, 0u) == expected ||
            (expected_alt && mtf2_rd32(view, 0x28u) == expected_alt))
            return view;
        uint32_t inner = mtf2_rd32(view, 0x18u);
        if (!inner || !mtf2_range_is_mapped(inner, 0x2cu)) continue;
        if (mtf2_rd32(inner, 0u) == expected ||
            (expected_alt && mtf2_rd32(inner, 0x28u) == expected_alt))
            return inner;
    }
    return 0u;
}

static uint32_t mtf2_handle_global_menu(struct mtf2_ctx *ctx, uint32_t view,
                                         int16_t x, int16_t y) {
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_last_view = view;
    ctx->diag_global_last_controller = 0u;
    ctx->diag_global_last_count = 0u;
    ctx->diag_global_last_current = 0u;
    ctx->diag_global_last_widgets = 0u;
    ctx->diag_global_last_buttons = 0u;
    ctx->diag_global_last_hits = 0u;
#endif
    if (!view || !ctx->prof || !ctx->get_widget ||
        !mtf2_code_ptr_in_module((const void *)ctx->get_widget, ctx->obj_base) ||
        !mtf2_range_is_mapped(view, 0x158u))
        return MTF2_ACT_NONE;

    uint32_t primary_vtbl = ctx->vu2_base + ctx->prof->global_vtbl;
    uint32_t alt_vtbl = ctx->vu2_base + ctx->prof->global_alt_vtbl;
    uint32_t layout_vtbl = ctx->vu2_base + ctx->prof->global_layout_vtbl;
    if (mtf2_rd32(view, 0u) != primary_vtbl ||
        mtf2_rd32(view, 0x28u) != alt_vtbl)
        return MTF2_ACT_NONE;

    uint32_t controller = mtf2_rd32(view, 0x14cu);
    if (!controller || !mtf2_range_is_mapped(controller, 0x20u) ||
        mtf2_rd32(controller, 0u) != layout_vtbl)
        return MTF2_ACT_NONE;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_last_controller = controller;
#endif

    uint32_t count = mtf2_rd32(controller, 0x0cu);
    /* Do not reject on current >= count here. A stale/out-of-range selection
     * is repaired by set_index() after an actual button hit; using it as a
     * liveness gate made the first layer intermittently disappear after USB or
     * native-service mode changes. */
    uint32_t current = mtf2_rd32(controller, 0x14u);
    uint32_t rows = mtf2_rd32(controller, 0x08u);
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_last_count = count;
    ctx->diag_global_last_current = current;
#endif
    if (count < 1u || count > MTF2_MAX_TABS ||
        !rows || !mtf2_range_is_mapped(rows, count * 16u))
        return MTF2_ACT_NONE;

    uint32_t id_slot = ctx->vu2_base + ctx->prof->global_id_slot;
    if (!mtf2_range_is_mapped(id_slot, sizeof(uint32_t)))
        return MTF2_ACT_NONE;
    uint32_t ids = mtf2_rd32(id_slot, 0u);
    if (!ids || !mtf2_range_is_mapped(ids, count * sizeof(uint32_t)))
        return MTF2_ACT_NONE;

    void (*set_index)(uint32_t, uint32_t) =
        (void (*)(uint32_t, uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->global_set_idx + 1u);
    void (*update)(uint32_t) =
        (void (*)(uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->global_update + 1u);
    void (*open_selected)(uint32_t) =
        (void (*)(uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->global_open + 1u);
    uint32_t (*check_button)(uint32_t) =
        (uint32_t (*)(uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->global_check_btn + 1u);
    if (!mtf2_code_ptr_in_module((const void *)set_index, ctx->vu2_base) ||
        !mtf2_code_ptr_in_module((const void *)update, ctx->vu2_base) ||
        !mtf2_code_ptr_in_module((const void *)open_selected, ctx->vu2_base) ||
        !mtf2_code_ptr_in_module((const void *)check_button, ctx->vu2_base))
        return MTF2_ACT_NONE;

    struct mtf2_point pt = {(float)x, (float)y};
    for (uint32_t i = 0u; i < count; ++i) {
        uint32_t widget_id = mtf2_rd32(ids, i * sizeof(uint32_t));
        if (!widget_id) continue;
        uint32_t widget = ctx->get_widget(view, widget_id);
        if (!widget || !mtf2_range_is_mapped(widget, 0x20u)) continue;
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_global_last_widgets++;
#endif
        uint32_t button = check_button(widget);
        if (!button || !mtf2_range_is_mapped(button, 0x20u)) continue;
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_global_last_buttons++;
#endif
        if (!ctx->is_hit(button, &pt)) continue;
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_global_last_hits++;
#endif

        if (i != current) set_index(controller, i);
        update(view);
        open_selected(view);
        (void)mtf2_refresh_live_menu(ctx, 1);
        ctx->global_view_cache = 0u;
        return MTF2_ACT_GLOBAL_CATEGORY;
    }
    return MTF2_ACT_NONE;
}

static uint32_t mtf2_dispatch_global_menu(struct mtf2_ctx *ctx,
                                           int16_t x, int16_t y) {
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_dispatch_stage = 0u;
    ctx->diag_global_scan_bytes = 0u;
    ctx->diag_global_scan_maps = 0u;
    ctx->diag_global_candidates = 0u;
#endif
    uint32_t first = ctx->global_view_cache;
    int first_valid = mtf2_global_view_valid(ctx, first);
    if (!first_valid) {
        ctx->global_view_cache = 0u;
    } else {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_global_dispatch_stage = 1u;
#endif
        uint32_t action = mtf2_handle_global_menu(ctx, first, x, y);
        if (action != MTF2_ACT_NONE) return action;
    }

    uint32_t registered = mtf2_find_registered_view(
        ctx, ctx->prof->global_vtbl, ctx->prof->global_alt_vtbl);
    if (registered && registered != first &&
        mtf2_global_view_valid(ctx, registered)) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_global_dispatch_stage = 2u;
#endif
        uint32_t action = mtf2_handle_global_menu(ctx, registered, x, y);
        if (action != MTF2_ACT_NONE) return action;
    }

#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_dispatch_stage = 3u;
#endif
    uint32_t action = mtf2_scan_global_hit(ctx, x, y);
    if (action != MTF2_ACT_NONE) return action;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_global_dispatch_stage =
        ctx->diag_global_candidates ? 5u : 4u;
#endif
    return MTF2_ACT_NONE;
}

static int mtf2_setting_node_subclass_valid(const struct mtf2_ctx *ctx,
                                            uint32_t pnode,
                                            uint32_t pnode_vtbl,
                                            uint32_t base_vtbl) {
    if (!ctx || !ctx->cc_base || !pnode || !pnode_vtbl ||
        pnode_vtbl == base_vtbl || !mtf2_range_is_mapped(pnode, 12u) ||
        !mtf2_code_ptr_in_module((const void *)pnode_vtbl, ctx->cc_base))
        return 0;
    uint32_t children = mtf2_rd32(pnode, 4u);
    uint32_t total = mtf2_rd32(pnode, 8u);
    return total >= 1u && total <= MTF2_MAX_NODE_ITEMS &&
           (children & 3u) == 0u &&
           mtf2_range_is_mapped(children, total * sizeof(uint32_t));
}

static uint32_t mtf2_handle_popup(struct mtf2_ctx *ctx, uint32_t menu,
                                  int16_t x, int16_t y, int dx, int dy, int has_press) {
    uint32_t popup = menu + 0xfb20u;
    if (!mtf2_range_is_mapped(popup, 0x6494u)) return MTF2_ACT_NONE;
    uint32_t popup_vtbl = mtf2_rd32(popup, 0u);
    if (!popup_vtbl ||
        !mtf2_range_is_mapped(popup_vtbl, 0x194u) ||
        !mtf2_range_is_mapped(mtf2_rd32(popup_vtbl, 0x190u) & ~1u, 2u))
        return MTF2_ACT_NONE;
    uint32_t type_getter = mtf2_rd32(popup_vtbl, 0x190u) & ~1u;
    if (!mtf2_code_ptr_in_module((const void *)type_getter, ctx->vu2_base) &&
        !mtf2_code_ptr_in_module((const void *)type_getter, ctx->obj_base))
        return MTF2_ACT_NONE;
    uint32_t pnode = mtf2_rd32(popup, 0x6490u);
    uint32_t node_vtbl = ctx->cc_base + ctx->prof->node_vtbl;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_popup = popup;
    ctx->diag_pnode = pnode;
    ctx->diag_pnode_vtbl =
        pnode && mtf2_range_is_mapped(pnode, sizeof(uint32_t))
            ? mtf2_rd32(pnode, 0u) : 0u;
    ctx->diag_popup_event = mtf2_rd32(popup, 0x277cu);
    ctx->diag_menu_selected = mtf2_rd32(menu, 0x1fcu);
    ctx->diag_popup_total = 0u;
    ctx->diag_popup_visible = 0u;
    ctx->diag_popup_top = 0u;
    ctx->diag_popup_hlt = 0u;
    ctx->diag_popup_item = 0u;
    ctx->diag_popup_hit_mask = 0u;
    ctx->diag_popup_branch = MTF2_POPUP_BRANCH_NONE;
#endif
    int node_valid =
        pnode && mtf2_range_is_mapped(pnode, sizeof(uint32_t)) &&
        (mtf2_rd32(pnode, 0u) == node_vtbl ||
         mtf2_setting_node_subclass_valid(
             ctx, pnode, mtf2_rd32(pnode, 0u), node_vtbl));
    if (!node_valid) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_popup_branch = MTF2_POPUP_BRANCH_INVALID_NODE;
#endif
    }

    void (*popup_up)(uint32_t) =
        (void (*)(uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->popup_up + 1u);
    void (*popup_down)(uint32_t) =
        (void (*)(uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->popup_down + 1u);
    uint32_t (*menu_popup_cast)(uint32_t) =
        (uint32_t (*)(uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->popup_cast + 1u);
    uint32_t (*menu_list_popup_cast)(uint32_t) =
        (uint32_t (*)(uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->list_popup_cast + 1u);
#ifndef A6400_MTF2_INPUT_PROBE_ONLY
    void (*cancel_list_popup)(uint32_t) =
        (void (*)(uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->cancel_pop + 1u);
    void (*set_list_popup_row)(uint32_t, uint32_t) =
        (void (*)(uint32_t, uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->set_pop_row + 1u);
    void (*set_menu_popup_row)(uint32_t, uint32_t) =
        (void (*)(uint32_t, uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->popup_set_hlt + 1u);
    uint32_t (*move_menu_popup)(uint32_t, uint32_t) =
        (uint32_t (*)(uint32_t, uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->popup_move_hlt + 1u);
    void (*close_menu_popup)(uint32_t) =
        (void (*)(uint32_t))(uintptr_t)
            (ctx->vu2_base + ctx->prof->popup_close + 1u);
#endif

    int popup_is_list =
        menu_list_popup_cast(popup) == popup;
    int popup_is_generic =
        !popup_is_list && menu_popup_cast(popup) == popup;
    if (!popup_is_list && !popup_is_generic) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_popup_branch = MTF2_POPUP_BRANCH_INVALID_TYPE;
#endif
        return MTF2_ACT_NONE;
    }
#ifdef A6400_MTF2_INPUT_PROBE_ONLY
    (void)popup_is_list;
    (void)popup_is_generic;
#endif
    uint32_t view = mtf2_find_setting_menu_view(ctx, menu);
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_view = view;
    if (view && mtf2_range_is_mapped(view, 0x160u)) {
        ctx->diag_view_vtbl = mtf2_rd32(view, 0u);
        ctx->diag_view_mode = mtf2_rd32(view, 0x14cu);
        ctx->diag_view_widget = mtf2_rd32(view, 0x15cu);
    } else {
        ctx->diag_view_vtbl = 0u;
        ctx->diag_view_mode = 0u;
        ctx->diag_view_widget = 0u;
    }
#endif

    unsigned vis_cnt = mtf2_rd8(popup, 0x6480u);
    unsigned total = node_valid ? mtf2_rd32(pnode, 8u) :
                                 MTF2_MAX_POPUP_ITEMS;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_popup_total = total;
    ctx->diag_popup_visible = vis_cnt;
#endif
    if (total < 1u || total > MTF2_MAX_NODE_ITEMS ||
        vis_cnt < 1u || vis_cnt > MTF2_MAX_ROWS) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_popup_branch = MTF2_POPUP_BRANCH_INVALID_COUNT;
#endif
        return MTF2_ACT_NONE;
    }

    unsigned top = mtf2_rd8(popup, 0x648cu);
    unsigned option_order[MTF2_MAX_POPUP_ITEMS];
    unsigned option_count = 0u;
    int (*indexed_child)(uint32_t, unsigned, uint32_t *) =
        (int (*)(uint32_t, unsigned, uint32_t *))(uintptr_t)
            (ctx->cc_base + ctx->prof->idx_child + 1u);
    int (*item_selectable)(uint32_t, unsigned) =
        (int (*)(uint32_t, unsigned))(uintptr_t)
            (ctx->cc_base + ctx->prof->item_selectable + 1u);
    if (!mtf2_code_ptr_in_module((const void *)indexed_child, ctx->cc_base) ||
        !mtf2_code_ptr_in_module((const void *)item_selectable, ctx->cc_base)) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_popup_branch = MTF2_POPUP_BRANCH_INVALID_NODE;
#endif
        return MTF2_ACT_NONE;
    }
    memset(option_order, 0, sizeof(option_order));
    if (node_valid) {
        for (unsigned raw_row = 1u;
             raw_row <= total && raw_row <= MTF2_MAX_POPUP_ITEMS;
             ++raw_row) {
            uint32_t option_node = 0u;
            if (indexed_child(pnode, raw_row, &option_node) != 1 ||
                !option_node || !mtf2_range_is_mapped(option_node, 0x28u))
                continue;
            /* Preserve firmware display order. SRNum is not a universal
             * visual key and raw child slots may contain context placeholders. */
            if (item_selectable(pnode, raw_row) == 1)
                option_order[option_count++] = raw_row;
        }
    } else {
        for (unsigned raw_row = 1u;
             raw_row <= total && option_count < MTF2_MAX_POPUP_ITEMS;
             ++raw_row)
            option_order[option_count++] = raw_row;
    }
    if (!option_count) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_popup_branch = MTF2_POPUP_BRANCH_INVALID_NODE;
#endif
        return MTF2_ACT_NONE;
    }
    if (has_press && mtf2_iabs(dy) >= 36 && mtf2_iabs(dy) > mtf2_iabs(dx)) {
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_popup_branch = MTF2_POPUP_BRANCH_SCROLL;
#endif
#ifndef A6400_MTF2_INPUT_PROBE_ONLY
        if (popup_is_generic) {
            unsigned next_top = 0u;
            if (mtf2_popup_scroll_position(
                    top, mtf2_popup_visible_count(option_count),
                    option_count, dy < 0, &next_top)) {
                *(volatile uint8_t *)(uintptr_t)(popup + 0x648cu) =
                    (uint8_t)next_top;
                set_menu_popup_row(popup, 0u);
            } else {
                (void)move_menu_popup(popup, dy < 0 ? 1u : 0u);
            }
        } else if (dy < 0) {
            popup_down(menu);
        } else {
            popup_up(menu);
        }
#else
        (void)popup_up;
        (void)popup_down;
#endif
        return MTF2_ACT_POPUP_SCROLL;
    }

#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_popup_top = top;
    ctx->diag_popup_hlt = mtf2_rd8(popup, 0x648du);
#endif
    struct mtf2_point pt = {(float)x, (float)y};

    for (unsigned r = 0; r < vis_cnt; r++) {
        unsigned option_pos = top + r;
        unsigned opt = 0u;
        if (option_pos >= option_count) break;
        opt = option_order[option_pos];
        if (!opt || opt > total) break;
        unsigned row_mask = 0u;
        if (ctx->is_hit(popup + 0x1070u + r * 0x398u, &pt))
            row_mask |= 0x01u;
        if (ctx->is_hit(popup + 0x36a8u + r * 0x220u, &pt))
            row_mask |= 0x02u;
        if (ctx->is_hit(popup + 0x4368u + r * 0x220u, &pt))
            row_mask |= 0x04u;
        if (r < 5u &&
            ctx->is_hit(popup + 0x5028u + r * 0x220u, &pt))
            row_mask |= 0x08u;
#ifdef A6400_MTF2_HOOK_DIAG
        if (row_mask) {
            ctx->diag_popup_hit_mask = row_mask;
            ctx->diag_popup_item = opt;
        }
#endif
        if (row_mask & 0x03u) {
#ifdef A6400_MTF2_INPUT_PROBE_ONLY
#ifdef A6400_MTF2_HOOK_DIAG
            ctx->diag_popup_hlt = r;
            ctx->diag_popup_item = opt;
            ctx->diag_popup_branch = MTF2_POPUP_BRANCH_NODE_SELECT;
#endif
            /* Observation build: a touch may be recorded, but it must never
             * move the native selection, preview a value, confirm the popup or
             * synthesize an input event. Use the physical Center key. */
            return MTF2_ACT_POPUP_SELECT;
#else
            if (node_valid && !mtf2_apply_selected_index(ctx, pnode, opt))
                return MTF2_ACT_NONE;
            if (popup_is_list)
                set_list_popup_row(popup, r);
            else if (popup_is_generic)
                set_menu_popup_row(popup, r);
            else
                return MTF2_ACT_NONE;
            *(volatile uint32_t *)(uintptr_t)(menu + 0x1fcu) = option_pos;
            if (node_valid) {
                uint32_t selected_item = 0u;
                if (indexed_child(pnode, opt, &selected_item) != 1 ||
                    !selected_item ||
                    !mtf2_apply_value_to_model(
                        ctx, view, pnode, selected_item))
                    return MTF2_ACT_NONE;
            }
#ifdef A6400_MTF2_HOOK_DIAG
            ctx->diag_popup_hlt = r;
            ctx->diag_popup_item = opt;
            ctx->diag_menu_selected = option_pos;
#endif
#ifdef A6400_MTF2_HOOK_DIAG
            ctx->diag_popup_branch = popup_is_generic
                ? MTF2_POPUP_BRANCH_GENERIC_CONFIRM
                : MTF2_POPUP_BRANCH_CONFIRM;
#endif
            /* The model commit above is the single final write. Close without
             * emitting the native confirm event, which would submit a second
             * item derived from top+hlt, then rebuild the displayed row from
             * the committed model state. */
            if (popup_is_list)
                cancel_list_popup(menu);
            else
                close_menu_popup(popup);
            mtf2_sync_refresh(ctx, menu);
            return MTF2_ACT_POPUP_SELECT;
#endif
        }
#ifdef A6400_MTF2_HOOK_DIAG
        if (row_mask) {
            ctx->diag_popup_branch = MTF2_POPUP_BRANCH_UNSUPPORTED;
            return MTF2_ACT_NONE;
        }
#endif
    }

    unsigned edge_mask = 0u;
    if (ctx->is_hit(popup + 0x314u, &pt)) edge_mask |= 0x01u;
    if (ctx->is_hit(popup + 0x64cu, &pt)) edge_mask |= 0x02u;
    if (ctx->is_hit(popup + 0x60d8u, &pt)) edge_mask |= 0x04u;
    if (ctx->is_hit(popup + 0x5c04u, &pt)) edge_mask |= 0x08u;
    if (ctx->is_hit(popup + 0x2780u, &pt)) edge_mask |= 0x10u;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_popup_hit_mask = edge_mask;
#endif
    if ((!(edge_mask & 0x02u) || x < 80 || x > 560 || y < 32 || y > 456) &&
        !(edge_mask & 0x04u) && !(edge_mask & 0x08u) && !(edge_mask & 0x10u)) {
#ifdef A6400_MTF2_INPUT_PROBE_ONLY
#ifdef A6400_MTF2_HOOK_DIAG
        ctx->diag_popup_branch = MTF2_POPUP_BRANCH_NATIVE_CANCEL;
#endif
        /* Do not inject KEY_MENU in the observation build. The user can leave
         * the popup with the physical Back key after the Center observation. */
        return MTF2_ACT_POPUP_CANCEL;
#else
        if (popup_is_generic) {
#ifdef A6400_MTF2_HOOK_DIAG
            ctx->diag_popup_branch = MTF2_POPUP_BRANCH_GENERIC_CANCEL;
#endif
            close_menu_popup(popup);
            mtf2_sync_refresh(ctx, menu);
        } else {
#ifdef A6400_MTF2_HOOK_DIAG
            ctx->diag_popup_branch = MTF2_POPUP_BRANCH_NATIVE_CANCEL;
#endif
            cancel_list_popup(menu);
        }
        return MTF2_ACT_POPUP_CANCEL;
#endif
    }
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_popup_branch = MTF2_POPUP_BRANCH_NO_HIT;
#endif
    return MTF2_ACT_NONE;
}

static uint32_t mtf2_dispatch_release(struct mtf2_ctx *ctx,
                                      int16_t x, int16_t y, int dx, int dy, int has_press) {
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_stage = 0u;
    ctx->diag_lookup_err = ~0u;
    ctx->diag_menu = 0u;
    ctx->diag_menu_vtbl = 0u;
    ctx->diag_expected_vtbl = 0u;
    ctx->diag_menu_self = 0u;
    ctx->diag_main_state = 0u;
    ctx->diag_x = x;
    ctx->diag_y = y;
    ctx->diag_has_press = has_press != 0;
    ctx->diag_popup = 0u;
    ctx->diag_popup_open = 0u;
    ctx->diag_pnode = 0u;
    ctx->diag_pnode_vtbl = 0u;
    ctx->diag_popup_total = 0u;
    ctx->diag_popup_visible = 0u;
    ctx->diag_popup_top = 0u;
    ctx->diag_popup_hlt = 0u;
    ctx->diag_popup_item = 0u;
    ctx->diag_popup_event = 0u;
    ctx->diag_menu_selected = 0u;
    ctx->diag_view = 0u;
    ctx->diag_view_vtbl = 0u;
    ctx->diag_view_mode = 0u;
    ctx->diag_view_widget = 0u;
    ctx->diag_popup_branch = MTF2_POPUP_BRANCH_NONE;
    ctx->diag_popup_hit_mask = 0u;
    ctx->diag_model_view_source = 0u;
    ctx->diag_model_stage = 0u;
    ctx->diag_model_node = 0u;
    ctx->diag_model_item = 0u;
#define MTF2_DIAG_FAIL(stage) (ctx->diag_stage = 200u + (stage))
#else
#define MTF2_DIAG_FAIL(stage) ((void)0)
#endif
#define MTF2_DISPATCH_FAIL(stage) do { \
    ctx->probe_stage = 200u + (stage); \
    MTF2_DIAG_FAIL(stage); \
    return MTF2_ACT_NONE; \
} while (0)
    if (!ctx->supported || !ctx->prof || !ctx->obj_base ||
        !mtf2_code_ptr_in_module((const void *)ctx->lookup, ctx->obj_base) ||
        !mtf2_code_ptr_in_module((const void *)ctx->is_hit, ctx->obj_base) ||
        x == 32767 || y == 32767) {
        MTF2_DISPATCH_FAIL(1u);
    }

    uint32_t err = ~0u;
    uint32_t menu = ctx->lookup(0xaadca2c7u, 0xdfdc8dddu, 0xa056f604u, &err);
    uint32_t menu_vtbl = ctx->vu2_base + ctx->prof->menu_vtbl;
    uint32_t node_vtbl = ctx->cc_base + ctx->prof->node_vtbl;
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_lookup_err = err;
    ctx->diag_menu = menu;
    ctx->diag_expected_vtbl = menu_vtbl;
    if (!err && menu && !(menu & 3u)) {
        ctx->diag_menu_vtbl = mtf2_rd32(menu, 0u);
        ctx->diag_menu_self = mtf2_rd32(menu, 0x1cu);
        ctx->diag_main_state = (uint32_t)mtf2_rd8(menu, 0x21u);
    }
#endif
    if (err || !menu || mtf2_rd32(menu, 0u) != menu_vtbl ||
        mtf2_rd32(menu, 0x1cu) != menu) {
        ctx->refresh_menu = 0u;
        uint32_t global_act = mtf2_dispatch_global_menu(ctx, x, y);
        if (global_act != MTF2_ACT_NONE) return global_act;
        MTF2_DISPATCH_FAIL(2u);
    }
    if (ctx->refresh_menu != menu) {
        mtf2_sync_refresh(ctx, menu);
        ctx->refresh_menu = menu;
        return MTF2_ACT_NONE;
    }
    /* A successful second-layer lookup means the menu tree has changed mode.
     * Do not reuse a ViewGlobalMenu object cached from an earlier first-layer
     * visit; the next return to layer one must discover the live instance. */
    ctx->global_view_cache = 0u;

    int (*main_state)(uint32_t) =
        (int (*)(uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->main_st + 1u);
    int (*inherited_mode)(uint32_t) =
        (int (*)(uint32_t))(uintptr_t)(ctx->obj_base + ctx->prof->inh_mode + 1u);
    int (*popup_open)(uint32_t) =
        (int (*)(uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->pop_open + 1u);
    if (mtf2_rd8(menu, 0x21u) != 2u || inherited_mode(menu) > 2) {
        uint32_t global_act = mtf2_dispatch_global_menu(ctx, x, y);
        if (global_act != MTF2_ACT_NONE) return global_act;
        MTF2_DISPATCH_FAIL(3u);
    }

    int popup_is_open = popup_open(menu + 0xfb20u);
#ifdef A6400_MTF2_HOOK_DIAG
    ctx->diag_popup = menu + 0xfb20u;
    ctx->diag_popup_open = (uint32_t)(popup_is_open != 0);
    ctx->diag_popup_event = mtf2_rd32(menu + 0xfb20u, 0x277cu);
    ctx->diag_menu_selected = mtf2_rd32(menu, 0x1fcu);
#endif
    if (popup_is_open) {
        uint32_t popup_act = mtf2_handle_popup(ctx, menu, x, y, dx, dy, has_press);
        if (popup_act == MTF2_ACT_NONE) MTF2_DISPATCH_FAIL(4u);
        return popup_act;
    }

    if (!main_state(menu)) {
        uint32_t global_act = mtf2_dispatch_global_menu(ctx, x, y);
        if (global_act != MTF2_ACT_NONE) return global_act;
        MTF2_DISPATCH_FAIL(5u);
    }

    uint32_t root = mtf2_rd32(menu, 0x186acu);
    if (!root || mtf2_rd32(root, 0u) != node_vtbl) {
        uint32_t global_act = mtf2_dispatch_global_menu(ctx, x, y);
        if (global_act != MTF2_ACT_NONE) return global_act;
        MTF2_DISPATCH_FAIL(6u);
    }

    int (*selected_index)(uint32_t, unsigned *) =
        (int (*)(uint32_t, unsigned *))(uintptr_t)(ctx->cc_base + ctx->prof->sel_idx + 1u);
    int (*indexed_child)(uint32_t, unsigned, uint32_t *) =
        (int (*)(uint32_t, unsigned, uint32_t *))(uintptr_t)(ctx->cc_base + ctx->prof->idx_child + 1u);
    int (*enter_selected)(uint32_t, uint32_t) =
        (int (*)(uint32_t, uint32_t))(uintptr_t)(ctx->vu2_base + ctx->prof->enter_sel + 1u);
    int (*item_selectable)(uint32_t, unsigned) =
        (int (*)(uint32_t, unsigned))(uintptr_t)
            (ctx->cc_base + ctx->prof->item_selectable + 1u);
    if (!mtf2_code_ptr_in_module((const void *)item_selectable, ctx->cc_base))
        MTF2_DISPATCH_FAIL(13u);

    unsigned tabs = mtf2_rd32(root, 8u), tab_sel = 0;
    if (tabs < 1u || tabs > MTF2_MAX_TABS ||
        selected_index(root, &tab_sel) != 1 || tab_sel < 1u || tab_sel > tabs) {
        uint32_t global_act = mtf2_dispatch_global_menu(ctx, x, y);
        if (global_act != MTF2_ACT_NONE) return global_act;
        MTF2_DISPATCH_FAIL(7u);
    }

    struct mtf2_point pt = {(float)x, (float)y};
    int is_swipe = has_press && mtf2_iabs(dx) >= 48 && mtf2_iabs(dx) > 2 * mtf2_iabs(dy);

    if (!is_swipe) {
        for (unsigned i = 0; i < tabs; i++) {
            if (ctx->is_hit(menu + 0x0b9cu + i * 0x220u, &pt)) {
                if (i + 1u != tab_sel &&
                    mtf2_set_selected_index(ctx, root, i + 1u)) {
                    mtf2_sync_refresh(ctx, menu);
                }
                return MTF2_ACT_TAB;
            }
        }
    }

    if (mtf2_rd8(menu, 0x1d8u)) MTF2_DISPATCH_FAIL(8u);

    uint32_t tab_node = 0;
    if (indexed_child(root, tab_sel, &tab_node) != 1 || !tab_node ||
        mtf2_rd32(tab_node, 0u) != node_vtbl) {
        MTF2_DISPATCH_FAIL(9u);
    }

    unsigned pages = mtf2_rd32(tab_node, 8u), page_sel = 0;
    uint32_t page_node = 0;
    if (pages < 1u || pages > MTF2_MAX_PAGES ||
        selected_index(tab_node, &page_sel) != 1 || page_sel < 1u || page_sel > pages ||
        indexed_child(tab_node, page_sel, &page_node) != 1 || !page_node ||
        mtf2_rd32(page_node, 0u) != node_vtbl) {
        MTF2_DISPATCH_FAIL(10u);
    }

    unsigned rows = mtf2_rd32(page_node, 8u), row_sel = 0;
    unsigned visual_row = mtf2_rd32(menu, 0x1f8u);
    unsigned raw_rows[MTF2_MAX_ROWS];
    unsigned visible_rows = 0u;
    if (rows < 1u || rows > MTF2_MAX_NODE_ITEMS ||
        selected_index(page_node, &row_sel) != 1 || row_sel < 1u || row_sel > rows) {
        MTF2_DISPATCH_FAIL(11u);
    }
    for (unsigned raw_row = 1u;
         raw_row <= rows && visible_rows < MTF2_MAX_ROWS; ++raw_row) {
        /* Pages may contain a non-selectable placeholder that the Sony
         * renderer omits. The six physical row widgets address the filtered
         * sequence, not raw children[1..6]. AF1 has exactly that shape:
         * two Focus Area nodes share id 6, but the first has state 0 and is
         * not drawn. */
        if (item_selectable(page_node, raw_row))
            raw_rows[visible_rows++] = raw_row;
    }
    if (visible_rows < 1u || visual_row >= visible_rows) {
        MTF2_DISPATCH_FAIL(11u);
    }

    if (is_swipe) {
        if (dx < 0) {
            if (page_sel < pages)
                mtf2_set_selected_index(ctx, tab_node, page_sel + 1u);
            else
                mtf2_set_selected_index(ctx, root, tab_sel < tabs ? tab_sel + 1u : 1u);
        } else {
            if (page_sel > 1u)
                mtf2_set_selected_index(ctx, tab_node, page_sel - 1u);
            else
                mtf2_set_selected_index(ctx, root, tab_sel > 1u ? tab_sel - 1u : tabs);
        }
        mtf2_sync_refresh(ctx, menu);
        return MTF2_ACT_SWIPE_PAGE;
    }

    for (unsigned p = 0; p < pages; p++) {
        if (ctx->is_hit(menu + 0x166b4u + p * 0x220u, &pt)) {
            if (p + 1u != page_sel &&
                mtf2_set_selected_index(ctx, tab_node, p + 1u)) {
                mtf2_sync_refresh(ctx, menu);
            }
            return MTF2_ACT_PAGE;
        }
    }

    for (unsigned r = 0; r < visible_rows; r++) {
        if (ctx->is_hit(menu + 0x9350u + r * 0x1118u, &pt)) {
            unsigned raw_row = raw_rows[r];
            uint32_t leaf = 0;
            if (indexed_child(page_node, raw_row, &leaf) != 1 || !leaf ||
                !mtf2_range_is_mapped(leaf, 0x28u)) {
                return MTF2_ACT_NONE;
            }
            if (row_sel != mtf2_rd32(leaf, 0x20u)) {
                if (mtf2_set_selected_index(ctx, page_node, raw_row)) {
                    mtf2_sync_refresh(ctx, menu);
                }
                return MTF2_ACT_ROW_SELECT;
            }
            enter_selected(menu, leaf);
            return MTF2_ACT_ROW_ENTER;
        }
    }
    MTF2_DISPATCH_FAIL(12u);
#undef MTF2_DIAG_FAIL
#undef MTF2_DISPATCH_FAIL
}

#else /* Host unit-test stub */

static int mtf2_probe_and_init(struct mtf2_ctx *ctx) {
    memset(ctx, 0, sizeof(*ctx));
#ifdef A6400_MTF2_HOST_MOCK
    ctx->supported = 1;
    return 1;
#else
    return 0;
#endif
}

#ifdef A6400_MTF2_HOST_MOCK
static uint32_t mtf2_host_mock_dispatch(int16_t x, int16_t y, int dx, int dy, int has_press);
static uint32_t mtf2_dispatch_release(struct mtf2_ctx *ctx,
                                      int16_t x, int16_t y, int dx, int dy, int has_press) {
    if (!ctx->supported || x == 32767 || y == 32767) return MTF2_ACT_NONE;
    return mtf2_host_mock_dispatch(x, y, dx, dy, has_press);
}
#else
static uint32_t mtf2_dispatch_release(struct mtf2_ctx *ctx,
                                      int16_t x, int16_t y, int dx, int dy, int has_press) {
    (void)ctx; (void)x; (void)y; (void)dx; (void)dy; (void)has_press;
    return MTF2_ACT_NONE;
}
#endif

#endif /* __arm__ */

/* Poll-driven press/drag/release tracker called once per animate() tick.
 * Sony clears mouse_position to (32767, 32767) upon release (state==6), so we
 * latch the final valid coordinates during state==5 and dispatch on 5 -> 6. */
static inline uint32_t mtf2_on_touch_poll(struct mtf2_ctx *ctx, int allow,
                                          int touch_state, short x, short y) {
    if (!ctx->supported || !allow) {
        ctx->was_pressed = 0;
        ctx->press_valid = 0;
        ctx->refresh_menu = 0u;
        ctx->swipe_consumed = 0;
        ctx->swipe_attempted = 0;
        return MTF2_ACT_NONE;
    }
    if (touch_state == 5) {
        int valid_xy = (x >= 0 && x < 640 && y >= 0 && y < 480);
        if (!ctx->was_pressed) {
            ctx->was_pressed = 1;
            ctx->swipe_consumed = 0;
            ctx->swipe_attempted = 0;
            if (valid_xy) {
                ctx->press_x = x;
                ctx->press_y = y;
                ctx->last_x = x;
                ctx->last_y = y;
                ctx->press_valid = 1;
#if defined(__arm__) && !defined(A6400_MTF2_HOST_MOCK)
                (void)mtf2_refresh_live_menu(ctx, 0);
#endif
            } else {
                ctx->press_valid = 0;
            }
        } else if (valid_xy) {
            if (!ctx->press_valid) {
                ctx->press_x = x;
                ctx->press_y = y;
                ctx->press_valid = 1;
            }
            ctx->last_x = x;
            ctx->last_y = y;
        }
        if (ctx->press_valid && valid_xy &&
            !ctx->swipe_consumed && !ctx->swipe_attempted) {
            int dx = (int)x - (int)ctx->press_x;
            int dy = (int)y - (int)ctx->press_y;
            if (mtf2_iabs(dx) >= 48 && mtf2_iabs(dx) > 2 * mtf2_iabs(dy)) {
                ctx->swipe_attempted = 1;
                uint32_t act = mtf2_dispatch_release(ctx, x, y, dx, dy, 1);
                if (act == MTF2_ACT_SWIPE_PAGE) {
                    ctx->swipe_consumed = 1;
                    ctx->last_action = act;
                    ctx->hits++;
                    return act;
                }
            }
        }
        return MTF2_ACT_NONE;
    }
    if (touch_state == 6 && ctx->was_pressed) {
        ctx->was_pressed = 0;
        int has_press = ctx->press_valid;
        int swipe_consumed = ctx->swipe_consumed;
        ctx->press_valid = 0;
        ctx->swipe_consumed = 0;
        ctx->swipe_attempted = 0;
        if (!has_press || swipe_consumed) return MTF2_ACT_NONE;
        int16_t rx = (x >= 0 && x < 640 && y >= 0 && y < 480) ? x : ctx->last_x;
        int16_t ry = (x >= 0 && x < 640 && y >= 0 && y < 480) ? y : ctx->last_y;
        int dx = (int)rx - (int)ctx->press_x;
        int dy = (int)ry - (int)ctx->press_y;
        uint32_t act = mtf2_dispatch_release(ctx, rx, ry, dx, dy, 1);
        if (act != MTF2_ACT_NONE) {
            ctx->last_action = act;
            ctx->hits++;
        }
        return act;
    }
    if (touch_state != 6) {
        ctx->was_pressed = 0;
        ctx->press_valid = 0;
        ctx->swipe_consumed = 0;
        ctx->swipe_attempted = 0;
    }
    return MTF2_ACT_NONE;
}

#endif /* A6400_MTF2_NATIVE_TOUCH_H */
