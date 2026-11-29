/*
 * Runtime MTF2 press/release bridge for the Extra Menu UI.
 *
 * Loaded inside im.elf by the existing one-shot UI loader. The author-facing
 * MenuTouchFull implementation hooks two internal WidgetSystem mouse-event
 * handlers, not the public postMousePress/postMouseRelease constructors.
 * Those internal handlers receive (WidgetSystem *, MouseEvent *) and run while
 * Sony's menu layout is still active.
 *
 * The two 12-byte prologues are replayed in an executable trampoline, then
 * control returns to the original function at +12. Installation is preflighted
 * and applied as one transaction so a failed UI patch cannot leave only one of
 * the two Sony handlers hooked.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>
#include "mtf2_native_touch.h"

#define LIBOBJ_PRESS_RVA       0x005F1ECCu
#define LIBOBJ_RELEASE_RVA     0x005F1DC0u
#define LIBOBJ_LAYOUTER_GET_RVA 0x005CA2A0u
#define VIEWGLOBAL_FACTORY_RVA 0x001F976Eu
#define VIEWSETTING_FACTORY_RVA 0x00205574u
#define EVENT_PROLOGUE_SIZE    12u
#define EVENT_RESUME_OFFSET    12u
#define GLOBAL_CTOR_PROLOGUE_SIZE 10u
#define GLOBAL_CTOR_RESUME_OFFSET 10u
#define SETTING_CTOR_PROLOGUE_SIZE 8u
#define SETTING_CTOR_RESUME_OFFSET 8u

#define UI_RX_SKIP_OFF         0x4566u
#define UI_RW_TOUCH_EN_OFF     0x010Cu
#define UI_RW_TOUCH_HITS_OFF   0x0120u
#define UI_RW_CTX_OFF          0x0E8Cu
#define UI_RW_WAIT_RELEASE_OFF 0x0F78u

#define CODE_PAGE_BYTES        4096u
#define PRESS_TRAMPOLINE_OFF   0u
#define RELEASE_TRAMPOLINE_OFF 32u
#define GLOBAL_CTOR_TRAMPOLINE_OFF 64u
#define SETTING_CTOR_TRAMPOLINE_OFF 96u
#define MTF2_DIAG_MAGIC        0x3147544Du
#define MTF2_DIAG_VERSION      3u

typedef uint32_t (*event_fn)(void *, void *);
typedef uint32_t (*global_ctor_fn)(uint32_t, uint32_t);
typedef void (*mouse_position_fn)(void *, unsigned char, int16_t *, int16_t *);
typedef void *(*system_instance_fn)(void);
typedef uint32_t (*layouter_instance_fn)(void);

static struct mtf2_ctx hook_ctx;
static event_fn call_original_press;
static event_fn call_original_release;
static event_fn patched_press_target;
static event_fn patched_release_target;
static global_ctor_fn call_original_global_ctor;
static global_ctor_fn patched_global_ctor_target;
static global_ctor_fn call_original_setting_ctor;
static global_ctor_fn patched_setting_ctor_target;
static mouse_position_fn get_mouse_position;
static system_instance_fn get_system_instance;
static layouter_instance_fn get_layouter_instance;
static unsigned char *code_page;
static uint32_t ui_rw_base;
static int install_result = -1;

#ifdef A6400_MTF2_INPUT_PROBE_ONLY
extern int a6400_mtf2_input_probe_install(uint32_t obj_base);
#endif

struct mtf2_hook_diag_v1 {
    uint32_t magic;
    uint32_t version;
    uint32_t supported;
    uint32_t last_action;
    uint32_t hits;
    uint32_t probe_stage;
    uint32_t diag_stage;
    uint32_t diag_lookup_err;
    uint32_t diag_menu;
    uint32_t diag_main_state;
    uint32_t global_stage;
    uint32_t global_scan_bytes;
    uint32_t global_scan_maps;
    uint32_t global_candidates;
    uint32_t global_last_view;
    uint32_t global_last_controller;
    uint32_t global_last_count;
    uint32_t global_last_current;
    uint32_t global_last_widgets;
    uint32_t global_last_buttons;
    uint32_t global_last_hits;
    int16_t x;
    int16_t y;
    uint32_t popup;
    uint32_t popup_open;
    uint32_t pnode;
    uint32_t pnode_vtbl;
    uint32_t popup_total;
    uint32_t popup_visible;
    uint32_t popup_top;
    uint32_t popup_hlt;
    uint32_t popup_item;
    uint32_t popup_event;
    uint32_t menu_selected;
    uint32_t view;
    uint32_t view_vtbl;
    uint32_t view_mode;
    uint32_t view_widget;
    uint32_t popup_branch;
    uint32_t popup_hit_mask;
    uint32_t model_view_source;
    uint32_t model_stage;
    uint32_t model_node;
    uint32_t model_item;
};

_Static_assert(offsetof(struct mtf2_hook_diag_v1, popup) == 88u,
               "MTF2 hook diagnostic popup ABI");
_Static_assert(sizeof(struct mtf2_hook_diag_v1) == 172u,
               "MTF2 hook diagnostic ABI size");

__attribute__((visibility("default"), used))
volatile struct mtf2_hook_diag_v1 a6400_mtf2_hook_diag_v1 = {
    .magic = MTF2_DIAG_MAGIC,
    .version = MTF2_DIAG_VERSION
};

static uint32_t mtf2_press_entry(void *system, void *message);
static uint32_t mtf2_release_entry(void *system, void *message);
static uint32_t mtf2_global_ctor_entry(uint32_t arg0, uint32_t arg1);
static uint32_t mtf2_setting_ctor_entry(uint32_t arg0, uint32_t arg1);

static const unsigned char press_prologue[EVENT_PROLOGUE_SIZE] = {
    0x2d,0xe9,0xf0,0x47, 0x88,0xb0, 0x4f,0xf0,0x14,0x09, 0x01,0x22
};
static const unsigned char release_prologue[EVENT_PROLOGUE_SIZE] = {
    0x2d,0xe9,0xf0,0x47, 0x88,0xb0, 0x4f,0xf0,0x14,0x08, 0x01,0x22
};
static const unsigned char global_ctor_prologue[GLOBAL_CTOR_PROLOGUE_SIZE] = {
    0xb0,0xb5, 0x4f,0xf4,0xac,0x70, 0x00,0xaf, 0x0d,0x46
};
static const unsigned char setting_ctor_prologue[SETTING_CTOR_PROLOGUE_SIZE] = {
    0xb0,0xb5, 0x4f,0xf4,0x74,0x70, 0x00,0xaf
};

static int ends_with(const char *text, const char *suffix) {
    size_t text_len = strlen(text);
    size_t suffix_len = strlen(suffix);
    return text_len >= suffix_len &&
           strcmp(text + text_len - suffix_len, suffix) == 0;
}

static int load_ui_maps(uint32_t *rx_base, uint32_t *rw_base) {
    FILE *fp = fopen("/proc/self/maps", "r");
    if (!fp) return 0;
    char line[512];
    *rx_base = 0;
    *rw_base = 0;
    while (fgets(line, sizeof(line), fp)) {
        unsigned lo = 0, hi = 0, off = 0, inode = 0;
        char perms[5] = {0}, dev[16] = {0}, path[256] = {0};
        int n = sscanf(line, "%x-%x %4s %x %15s %u %255s",
                       &lo, &hi, perms, &off, dev, &inode, path);
        if (n < 6 || !ends_with(path, "/a6400-film-ui-v3-persist.so")) continue;
        if (!strcmp(perms, "r-xp") && !off) *rx_base = lo;
        if (!strcmp(perms, "rw-p")) *rw_base = lo;
    }
    fclose(fp);
    return *rx_base && *rw_base;
}

static int protect_code(void *address, size_t size, int protection) {
    uintptr_t start = (uintptr_t)address & ~(uintptr_t)4095u;
    uintptr_t end = ((uintptr_t)address + size + 4095u) & ~(uintptr_t)4095u;
    return (int)syscall(SYS_mprotect, (void *)start, end - start, protection);
}

static void flush_code(void *address, size_t size) {
    __builtin___clear_cache((char *)address, (char *)address + size);
}

static void build_original_trampoline(unsigned char *code,
                                      const void *function,
                                      const unsigned char *prologue) {
    static const unsigned char jump[8] = {
        0xdf,0xf8,0x00,0xf0,0x00,0xbf,0x00,0xbf
    };
    uintptr_t fn = (uintptr_t)function;
    uintptr_t target = (((fn & ~(uintptr_t)1u) + EVENT_RESUME_OFFSET) |
                        (uintptr_t)1u);
    memcpy(code, prologue, EVENT_PROLOGUE_SIZE);
    memcpy(code + EVENT_PROLOGUE_SIZE, jump, sizeof(jump));
    memcpy(code + EVENT_PROLOGUE_SIZE + 4u, &target, sizeof(target));
    flush_code(code, EVENT_PROLOGUE_SIZE + sizeof(jump));
}

static void build_global_ctor_trampoline(unsigned char *code,
                                         const void *function) {
    static const unsigned char jump[8] = {
        0xdf,0xf8,0x00,0xf0,0x00,0xbf,0x00,0xbf
    };
    uintptr_t fn = (uintptr_t)function;
    uintptr_t target =
        (((fn & ~(uintptr_t)1u) + GLOBAL_CTOR_RESUME_OFFSET) |
         (uintptr_t)1u);
    memcpy(code, global_ctor_prologue, GLOBAL_CTOR_PROLOGUE_SIZE);
    code[GLOBAL_CTOR_PROLOGUE_SIZE] = 0x00;
    code[GLOBAL_CTOR_PROLOGUE_SIZE + 1u] = 0xbf;
    memcpy(code + GLOBAL_CTOR_PROLOGUE_SIZE + 2u, jump, sizeof(jump));
    memcpy(code + GLOBAL_CTOR_PROLOGUE_SIZE + 6u,
           &target, sizeof(target));
    flush_code(code, GLOBAL_CTOR_PROLOGUE_SIZE + 2u + sizeof(jump));
}

static void build_setting_ctor_trampoline(unsigned char *code,
                                          const void *function) {
    static const unsigned char jump[8] = {
        0xdf,0xf8,0x00,0xf0,0x00,0xbf,0x00,0xbf
    };
    uintptr_t fn = (uintptr_t)function;
    uintptr_t target =
        (((fn & ~(uintptr_t)1u) + SETTING_CTOR_RESUME_OFFSET) |
         (uintptr_t)1u);
    memcpy(code, setting_ctor_prologue, SETTING_CTOR_PROLOGUE_SIZE);
    memcpy(code + SETTING_CTOR_PROLOGUE_SIZE, jump, sizeof(jump));
    memcpy(code + SETTING_CTOR_PROLOGUE_SIZE + 4u,
           &target, sizeof(target));
    flush_code(code, SETTING_CTOR_PROLOGUE_SIZE + sizeof(jump));
}

static int absolute_branch_stub(const unsigned char *code) {
    return code[0] == 0xdf && code[1] == 0xf8 &&
           code[2] == 0x00 && code[3] == 0xf0 &&
           code[8] == 0x00 && code[9] == 0xbf &&
           code[10] == 0x00 && code[11] == 0xbf;
}

static int global_ctor_entry_matches(const void *function) {
    uintptr_t fn = (uintptr_t)function & ~(uintptr_t)1u;
    if (!fn) return 0;
    const unsigned char *code = (const unsigned char *)fn;
    return memcmp(code, global_ctor_prologue,
                  GLOBAL_CTOR_PROLOGUE_SIZE) == 0;
}

static int setting_ctor_entry_matches(const void *function) {
    uintptr_t fn = (uintptr_t)function & ~(uintptr_t)1u;
    if (!fn) return 0;
    const unsigned char *code = (const unsigned char *)fn;
    return memcmp(code, setting_ctor_prologue,
                  SETTING_CTOR_PROLOGUE_SIZE) == 0;
}

static int event_entry_matches(const void *function,
                               const unsigned char *prologue,
                               int allow_guard_stub) {
    uintptr_t fn = (uintptr_t)function & ~(uintptr_t)1u;
    if (!fn) return 0;
    const unsigned char *code = (const unsigned char *)fn;
    return memcmp(code, prologue, EVENT_PROLOGUE_SIZE) == 0 ||
           (allow_guard_stub && absolute_branch_stub(code));
}

static void publish_branch(uintptr_t target, const unsigned char *branch) {
    /* Publish the literal and padding before the LDR.W opcode. A thread that
     * wins the race during installation still sees either the complete
     * original prologue or a complete absolute jump. */
    memcpy((void *)(target + 4u), branch + 4u, EVENT_PROLOGUE_SIZE - 4u);
    __sync_synchronize();
    memcpy((void *)target, branch, 4u);
    flush_code((void *)target, EVENT_PROLOGUE_SIZE);
}

static void publish_global_ctor_branch(uintptr_t target,
                                       const unsigned char *branch) {
    memcpy((void *)(target + 4u), branch + 4u,
           GLOBAL_CTOR_PROLOGUE_SIZE - 4u);
    __sync_synchronize();
    memcpy((void *)target, branch, 4u);
    flush_code((void *)target, GLOBAL_CTOR_PROLOGUE_SIZE);
}

static void publish_setting_ctor_branch(uintptr_t target,
                                        const unsigned char *branch) {
    memcpy((void *)(target + 4u), branch + 4u,
           SETTING_CTOR_PROLOGUE_SIZE - 4u);
    __sync_synchronize();
    memcpy((void *)target, branch, 4u);
    flush_code((void *)target, SETTING_CTOR_PROLOGUE_SIZE);
}

static int install_transaction(uint32_t ui_rx_base) {
    static const unsigned char ui_expected[6] = {
        0x06,0x2e,0x7f,0xf4,0xec,0xae
    };
    static const unsigned char ui_replacement[6] = {
        0xff,0xf7,0x18,0xbf,0x00,0xbf
    };
    uintptr_t press = (uintptr_t)patched_press_target & ~(uintptr_t)1u;
    uintptr_t release = (uintptr_t)patched_release_target & ~(uintptr_t)1u;
    uintptr_t global_ctor =
        (uintptr_t)patched_global_ctor_target & ~(uintptr_t)1u;
    uintptr_t setting_ctor =
        (uintptr_t)patched_setting_ctor_target & ~(uintptr_t)1u;
    unsigned char *ui_target = (unsigned char *)(uintptr_t)
        (ui_rx_base + UI_RX_SKIP_OFF);
    unsigned char press_branch[EVENT_PROLOGUE_SIZE] = {
        0xdf,0xf8,0x00,0xf0, 0,0,0,0, 0x00,0xbf, 0x00,0xbf
    };
    unsigned char release_branch[EVENT_PROLOGUE_SIZE] = {
        0xdf,0xf8,0x00,0xf0, 0,0,0,0, 0x00,0xbf, 0x00,0xbf
    };
    unsigned char global_ctor_branch[GLOBAL_CTOR_PROLOGUE_SIZE] = {
        0xdf,0xf8,0x04,0xf0, 0x00,0xbf, 0,0,0,0
    };
    unsigned char setting_ctor_branch[SETTING_CTOR_PROLOGUE_SIZE] = {
        0xdf,0xf8,0x00,0xf0, 0,0,0,0
    };
    unsigned char press_old[EVENT_PROLOGUE_SIZE];
    unsigned char release_old[EVENT_PROLOGUE_SIZE];
    unsigned char global_ctor_old[GLOBAL_CTOR_PROLOGUE_SIZE];
    unsigned char setting_ctor_old[SETTING_CTOR_PROLOGUE_SIZE];
    unsigned char ui_old[sizeof(ui_expected)];
    uintptr_t press_entry = (uintptr_t)mtf2_press_entry | (uintptr_t)1u;
    uintptr_t release_entry = (uintptr_t)mtf2_release_entry | (uintptr_t)1u;
    uintptr_t global_ctor_entry =
        (uintptr_t)mtf2_global_ctor_entry | (uintptr_t)1u;
    uintptr_t setting_ctor_entry =
        (uintptr_t)mtf2_setting_ctor_entry | (uintptr_t)1u;

    if (!press || !release || !global_ctor || !setting_ctor ||
        ((global_ctor + 6u) & 3u) ||
        (setting_ctor & 3u) ||
        !event_entry_matches((void *)press, press_prologue, 0) ||
        !event_entry_matches((void *)release, release_prologue, 1) ||
        !global_ctor_entry_matches((void *)global_ctor) ||
        !setting_ctor_entry_matches((void *)setting_ctor) ||
        memcmp(ui_target, ui_expected, sizeof(ui_expected))) {
        return 0;
    }

    memcpy(press_old, (const void *)press, sizeof(press_old));
    memcpy(release_old, (const void *)release, sizeof(release_old));
    memcpy(global_ctor_old, (const void *)global_ctor,
           sizeof(global_ctor_old));
    memcpy(setting_ctor_old, (const void *)setting_ctor,
           sizeof(setting_ctor_old));
    memcpy(ui_old, ui_target, sizeof(ui_old));
    memcpy(press_branch + 4, &press_entry, sizeof(press_entry));
    memcpy(release_branch + 4, &release_entry, sizeof(release_entry));
    memcpy(global_ctor_branch + 6, &global_ctor_entry,
           sizeof(global_ctor_entry));
    memcpy(setting_ctor_branch + 4, &setting_ctor_entry,
           sizeof(setting_ctor_entry));

    if (protect_code((void *)press, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_WRITE | PROT_EXEC)) return 0;
    if (protect_code((void *)release, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_WRITE | PROT_EXEC)) {
        protect_code((void *)press, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        return 0;
    }
    if (protect_code((void *)global_ctor, GLOBAL_CTOR_PROLOGUE_SIZE,
                     PROT_READ | PROT_WRITE | PROT_EXEC)) {
        protect_code((void *)release, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        protect_code((void *)press, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        return 0;
    }
    if (protect_code((void *)setting_ctor, SETTING_CTOR_PROLOGUE_SIZE,
                     PROT_READ | PROT_WRITE | PROT_EXEC)) {
        protect_code((void *)global_ctor, GLOBAL_CTOR_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        protect_code((void *)release, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        protect_code((void *)press, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        return 0;
    }
    if (protect_code(ui_target, sizeof(ui_expected),
                     PROT_READ | PROT_WRITE | PROT_EXEC)) {
        protect_code((void *)setting_ctor, SETTING_CTOR_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        protect_code((void *)global_ctor, GLOBAL_CTOR_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        protect_code((void *)release, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        protect_code((void *)press, EVENT_PROLOGUE_SIZE,
                     PROT_READ | PROT_EXEC);
        return 0;
    }

    publish_branch(press, press_branch);
    publish_branch(release, release_branch);
    publish_global_ctor_branch(global_ctor, global_ctor_branch);
    publish_setting_ctor_branch(setting_ctor, setting_ctor_branch);
    memcpy(ui_target, ui_replacement, sizeof(ui_replacement));
    flush_code(ui_target, sizeof(ui_replacement));

    if (memcmp((const void *)press, press_branch, sizeof(press_branch)) ||
        memcmp((const void *)release, release_branch, sizeof(release_branch)) ||
        memcmp((const void *)global_ctor, global_ctor_branch,
               sizeof(global_ctor_branch)) ||
        memcmp((const void *)setting_ctor, setting_ctor_branch,
               sizeof(setting_ctor_branch)) ||
        memcmp(ui_target, ui_replacement, sizeof(ui_replacement))) {
        memcpy((void *)press, press_old, sizeof(press_old));
        memcpy((void *)release, release_old, sizeof(release_old));
        memcpy((void *)global_ctor, global_ctor_old,
               sizeof(global_ctor_old));
        memcpy((void *)setting_ctor, setting_ctor_old,
               sizeof(setting_ctor_old));
        memcpy(ui_target, ui_old, sizeof(ui_old));
        flush_code((void *)press, sizeof(press_old));
        flush_code((void *)release, sizeof(release_old));
        flush_code((void *)global_ctor, sizeof(global_ctor_old));
        flush_code((void *)setting_ctor, sizeof(setting_ctor_old));
        flush_code(ui_target, sizeof(ui_old));
        (void)protect_code(ui_target, sizeof(ui_expected),
                           PROT_READ | PROT_EXEC);
        (void)protect_code((void *)global_ctor, GLOBAL_CTOR_PROLOGUE_SIZE,
                           PROT_READ | PROT_EXEC);
        (void)protect_code((void *)setting_ctor, SETTING_CTOR_PROLOGUE_SIZE,
                           PROT_READ | PROT_EXEC);
        (void)protect_code((void *)release, EVENT_PROLOGUE_SIZE,
                           PROT_READ | PROT_EXEC);
        (void)protect_code((void *)press, EVENT_PROLOGUE_SIZE,
                           PROT_READ | PROT_EXEC);
        return 0;
    }

    (void)protect_code(ui_target, sizeof(ui_expected),
                       PROT_READ | PROT_EXEC);
    (void)protect_code((void *)global_ctor, GLOBAL_CTOR_PROLOGUE_SIZE,
                       PROT_READ | PROT_EXEC);
    (void)protect_code((void *)setting_ctor, SETTING_CTOR_PROLOGUE_SIZE,
                       PROT_READ | PROT_EXEC);
    (void)protect_code((void *)release, EVENT_PROLOGUE_SIZE,
                       PROT_READ | PROT_EXEC);
    (void)protect_code((void *)press, EVENT_PROLOGUE_SIZE,
                       PROT_READ | PROT_EXEC);
    return 1;
}

static int ui_touch_enabled(void) {
    if (!ui_rw_base) return 1;
    return *(volatile uint32_t *)(uintptr_t)
               (ui_rw_base + UI_RW_TOUCH_EN_OFF) != 0u &&
           *(volatile uint32_t *)(uintptr_t)
               (ui_rw_base + UI_RW_WAIT_RELEASE_OFF) == 0u;
}

static void publish_state(void) {
    if (!ui_rw_base) return;
    *(volatile uint32_t *)(uintptr_t)(ui_rw_base + UI_RW_TOUCH_HITS_OFF) =
        hook_ctx.hits;
    volatile unsigned char *ui_ctx = (volatile unsigned char *)(uintptr_t)
        (ui_rw_base + UI_RW_CTX_OFF);
    *(volatile int32_t *)(ui_ctx + 0x00) = hook_ctx.supported;
    *(volatile int32_t *)(ui_ctx + 0x04) = hook_ctx.was_pressed;
    *(volatile int32_t *)(ui_ctx + 0x08) = hook_ctx.press_valid;
    *(volatile int16_t *)(ui_ctx + 0x0C) = hook_ctx.press_x;
    *(volatile int16_t *)(ui_ctx + 0x0E) = hook_ctx.press_y;
    *(volatile int16_t *)(ui_ctx + 0x10) = hook_ctx.last_x;
    *(volatile int16_t *)(ui_ctx + 0x12) = hook_ctx.last_y;
    *(volatile uint32_t *)(ui_ctx + 0x14) = hook_ctx.last_action;
    *(volatile uint32_t *)(ui_ctx + 0x18) = hook_ctx.hits;

    volatile struct mtf2_hook_diag_v1 *d = &a6400_mtf2_hook_diag_v1;
    d->magic = MTF2_DIAG_MAGIC;
    d->version = MTF2_DIAG_VERSION;
    d->supported = (uint32_t)hook_ctx.supported;
    d->last_action = hook_ctx.last_action;
    d->hits = hook_ctx.hits;
    d->probe_stage = hook_ctx.probe_stage;
    d->x = hook_ctx.last_x;
    d->y = hook_ctx.last_y;
#ifdef A6400_MTF2_HOOK_DIAG
    d->diag_stage = hook_ctx.diag_stage;
    d->diag_lookup_err = hook_ctx.diag_lookup_err;
    d->diag_menu = hook_ctx.diag_menu;
    d->diag_main_state = hook_ctx.diag_main_state;
    d->global_stage = hook_ctx.diag_global_dispatch_stage;
    d->global_scan_bytes = hook_ctx.diag_global_scan_bytes;
    d->global_scan_maps = hook_ctx.diag_global_scan_maps;
    d->global_candidates = hook_ctx.diag_global_candidates;
    d->global_last_view = hook_ctx.diag_global_last_view;
    d->global_last_controller = hook_ctx.diag_global_last_controller;
    d->global_last_count = hook_ctx.diag_global_last_count;
    d->global_last_current = hook_ctx.diag_global_last_current;
    d->global_last_widgets = hook_ctx.diag_global_last_widgets;
    d->global_last_buttons = hook_ctx.diag_global_last_buttons;
    d->global_last_hits = hook_ctx.diag_global_last_hits;
    d->popup = hook_ctx.diag_popup;
    d->popup_open = hook_ctx.diag_popup_open;
    d->pnode = hook_ctx.diag_pnode;
    d->pnode_vtbl = hook_ctx.diag_pnode_vtbl;
    d->popup_total = hook_ctx.diag_popup_total;
    d->popup_visible = hook_ctx.diag_popup_visible;
    d->popup_top = hook_ctx.diag_popup_top;
    d->popup_hlt = hook_ctx.diag_popup_hlt;
    d->popup_item = hook_ctx.diag_popup_item;
    d->popup_event = hook_ctx.diag_popup_event;
    d->menu_selected = hook_ctx.diag_menu_selected;
    d->view = hook_ctx.diag_view;
    d->view_vtbl = hook_ctx.diag_view_vtbl;
    d->view_mode = hook_ctx.diag_view_mode;
    d->view_widget = hook_ctx.diag_view_widget;
    d->popup_branch = hook_ctx.diag_popup_branch;
    d->popup_hit_mask = hook_ctx.diag_popup_hit_mask;
    d->model_view_source = hook_ctx.diag_model_view_source;
    d->model_stage = hook_ctx.diag_model_stage;
    d->model_node = hook_ctx.diag_model_node;
    d->model_item = hook_ctx.diag_model_item;
#else
    d->diag_stage = 0u;
    d->diag_lookup_err = 0u;
    d->diag_menu = 0u;
    d->diag_main_state = 0u;
    d->global_stage = 0u;
    d->global_scan_bytes = 0u;
    d->global_scan_maps = 0u;
    d->global_candidates = 0u;
    d->global_last_view = 0u;
    d->global_last_controller = 0u;
    d->global_last_count = 0u;
    d->global_last_current = 0u;
    d->global_last_widgets = 0u;
    d->global_last_buttons = 0u;
    d->global_last_hits = 0u;
    d->popup = 0u;
    d->popup_open = 0u;
    d->pnode = 0u;
    d->pnode_vtbl = 0u;
    d->popup_total = 0u;
    d->popup_visible = 0u;
    d->popup_top = 0u;
    d->popup_hlt = 0u;
    d->popup_item = 0u;
    d->popup_event = 0u;
    d->menu_selected = 0u;
    d->view = 0u;
    d->view_vtbl = 0u;
    d->view_mode = 0u;
    d->view_widget = 0u;
    d->popup_branch = 0u;
    d->popup_hit_mask = 0u;
#endif
}

static int read_touch(void *system, void *message, int16_t *x, int16_t *y) {
    if (!system || !message || !get_mouse_position) return 0;
    unsigned mouse = ((const uint8_t *)message)[20];
    if (mouse >= 4u) return 0;
    *x = 0;
    *y = 0;
    get_mouse_position(system, mouse, x, y);
    return *x != 32767 && *y != 32767;
}

static int current_system_matches(void *system) {
    return system && get_system_instance &&
           system == get_system_instance();
}

#ifdef A6400_MTF2_HOOK_DIAG
static int readable_rw_range(uint32_t address, uint32_t size) {
    if (!address || (address & 3u) || !size) return 0;
    FILE *fp = fopen("/proc/self/maps", "r");
    if (!fp) return 0;
    char line[512];
    int found = 0;
    while (fgets(line, sizeof(line), fp)) {
        unsigned lo = 0, hi = 0;
        char perms[5] = {0};
        if (sscanf(line, "%x-%x %4s", &lo, &hi, perms) != 3) continue;
        if (perms[0] == 'r' && perms[1] == 'w' &&
            address >= lo && address < hi && size <= hi - address) {
            found = 1;
            break;
        }
    }
    fclose(fp);
    return found;
}

static void diag_snapshot_layouts(void) {
    uint32_t layouter = hook_ctx.diag_layouter;
    hook_ctx.diag_layout_count = 0u;
    hook_ctx.diag_expected_bucket = 0xaadca2c7u & 15u;
    hook_ctx.diag_pairs_checked = 0u;
    hook_ctx.diag_match_layout = 0u;
    hook_ctx.diag_match_view = 0u;
    hook_ctx.diag_match_err = ~0u;
    hook_ctx.diag_match_menu = 0u;
    hook_ctx.diag_match_vtbl = 0u;
    hook_ctx.diag_match_self = 0u;
    hook_ctx.diag_fixed_view_err = ~0u;
    if (!readable_rw_range(layouter, 16u * sizeof(uint32_t))) return;
    for (uint32_t bucket = 0u; bucket < 16u; bucket++) {
        uint32_t node = mtf2_rd32(layouter, bucket * sizeof(uint32_t));
        for (unsigned depth = 0u; node && depth < 8u; depth++) {
            if (!readable_rw_range(node, 0x54u)) break;
            uint32_t layout_id = mtf2_rd32(node, 8u);
            if (hook_ctx.diag_layout_count <
                sizeof(hook_ctx.diag_layout_ids) /
                sizeof(hook_ctx.diag_layout_ids[0])) {
                hook_ctx.diag_layout_ids[hook_ctx.diag_layout_count++] =
                    layout_id;
            }
            uint32_t fixed_err = ~0u;
            uint32_t fixed_menu = 0u;
            if (hook_ctx.lookup) {
                hook_ctx.diag_pairs_checked++;
                fixed_menu = hook_ctx.lookup(layout_id, 0xdfdc8dddu,
                                             0xa056f604u, &fixed_err);
            }
            hook_ctx.diag_fixed_view_err = fixed_err;
            if (!fixed_err && fixed_menu &&
                readable_rw_range(fixed_menu, 0x20u)) {
                uint32_t expected = hook_ctx.vu2_base +
                                    hook_ctx.prof->menu_vtbl;
                uint32_t vtbl = mtf2_rd32(fixed_menu, 0u);
                uint32_t self = mtf2_rd32(fixed_menu, 0x1cu);
                if (!hook_ctx.diag_match_menu &&
                    vtbl == expected && self == fixed_menu) {
                    hook_ctx.diag_match_layout = layout_id;
                    hook_ctx.diag_match_view = 0xdfdc8dddu;
                    hook_ctx.diag_match_err = fixed_err;
                    hook_ctx.diag_match_menu = fixed_menu;
                    hook_ctx.diag_match_vtbl = vtbl;
                    hook_ctx.diag_match_self = self;
                }
            }
            for (uint32_t view_bucket = 0u; view_bucket < 16u; view_bucket++) {
                uint32_t view_node = mtf2_rd32(node, 0x14u +
                                              view_bucket * sizeof(uint32_t));
                for (unsigned view_depth = 0u;
                     view_node && view_depth < 4u; view_depth++) {
                    if (!readable_rw_range(view_node, 0x10u)) break;
                    uint32_t view_id = mtf2_rd32(view_node, 8u);
                    uint32_t err = ~0u;
                    uint32_t menu = 0u;
                    if (hook_ctx.lookup) {
                        hook_ctx.diag_pairs_checked++;
                        menu = hook_ctx.lookup(layout_id, view_id,
                                              0xa056f604u, &err);
                    }
                    if (!err && menu && readable_rw_range(menu, 0x20u)) {
                        uint32_t expected = hook_ctx.vu2_base +
                                            hook_ctx.prof->menu_vtbl;
                        uint32_t vtbl = mtf2_rd32(menu, 0u);
                        uint32_t self = mtf2_rd32(menu, 0x1cu);
                        if (!hook_ctx.diag_match_menu &&
                            vtbl == expected && self == menu) {
                            hook_ctx.diag_match_layout = layout_id;
                            hook_ctx.diag_match_view = view_id;
                            hook_ctx.diag_match_err = err;
                            hook_ctx.diag_match_menu = menu;
                            hook_ctx.diag_match_vtbl = vtbl;
                            hook_ctx.diag_match_self = self;
                        }
                    }
                    uint32_t next_view = mtf2_rd32(view_node, 0x0cu);
                    if (next_view == view_node) break;
                    view_node = next_view;
                }
            }
            uint32_t next = mtf2_rd32(node, 0x0cu);
            if (next == node) break;
            node = next;
        }
    }
}

static void diag_lookup(uint32_t *err_out, uint32_t *menu_out,
                        int capture_layouts) {
    uint32_t err = ~0u;
    uint32_t menu = 0u;
    if (hook_ctx.lookup) {
        menu = hook_ctx.lookup(0xaadca2c7u, 0xdfdc8dddu, 0xa056f604u,
                               &err);
    }
    if (get_layouter_instance) {
        hook_ctx.diag_layouter = get_layouter_instance();
        if (capture_layouts) diag_snapshot_layouts();
    }
    *err_out = err;
    *menu_out = menu;
}
#endif

__attribute__((noinline, used))
static uint32_t mtf2_global_ctor_entry(uint32_t arg0, uint32_t arg1) {
    uint32_t result = call_original_global_ctor(arg0, arg1);
    if (result) hook_ctx.global_view_cache = result;
    return result;
}

__attribute__((noinline, used))
static uint32_t mtf2_setting_ctor_entry(uint32_t arg0, uint32_t arg1) {
    uint32_t result = call_original_setting_ctor(arg0, arg1);
    if (result) {
        hook_ctx.setting_view_cache = result;
        hook_ctx.setting_view_menu = 0u;
        (void)mtf2_refresh_live_menu(&hook_ctx, 1);
    }
    return result;
}

__attribute__((noinline, used))
static uint32_t mtf2_press_entry(void *system, void *message) {
    uint32_t result = call_original_press(system, message);
    if (install_result == 0 && current_system_matches(system)) {
        /* A physical MENU action can open the second-level setting view
         * directly when the first-level screen is disabled. Bind that newly
         * active instance before its first painted/ hit-tested frame. */
        (void)mtf2_refresh_live_menu(&hook_ctx, 0);
#ifdef A6400_MTF2_HOOK_DIAG
        diag_lookup(&hook_ctx.diag_press_err, &hook_ctx.diag_press_menu, 0);
#endif
        int16_t x = 32767, y = 32767;
        int allow = ui_touch_enabled();
        int valid = allow && read_touch(system, message, &x, &y);
        mtf2_on_touch_poll(&hook_ctx, allow, 5, valid ? x : 32767,
                           valid ? y : 32767);
        publish_state();
    }
    return result;
}

__attribute__((noinline, used))
static uint32_t mtf2_release_entry(void *system, void *message) {
#ifdef A6400_MTF2_HOOK_DIAG
    if (install_result == 0 && current_system_matches(system)) {
        diag_lookup(&hook_ctx.diag_pre_err, &hook_ctx.diag_pre_menu, 1);
    }
#endif
    uint32_t result = call_original_release(system, message);
    if (install_result == 0 && current_system_matches(system)) {
        (void)mtf2_refresh_live_menu(&hook_ctx, 0);
        int16_t x = 32767, y = 32767;
        int allow = ui_touch_enabled();
        int valid = allow && read_touch(system, message, &x, &y);
        mtf2_on_touch_poll(&hook_ctx, allow, 6, valid ? x : 32767,
                           valid ? y : 32767);
        publish_state();
    }
    return result;
}

__attribute__((visibility("default")))
int a6400_mtf2_hook_install_v1(void) {
    if (install_result == 0) return 0;

    void *handle = dlopen("/usr/lib/libObj.so", RTLD_NOW | RTLD_GLOBAL);
    if (!handle) return 1;

    get_mouse_position = (mouse_position_fn)dlsym(handle,
        "_ZNK2ux6wgtsys12WidgetSystem24getMousePosInFramebufferEhRsS2_");
    get_system_instance = (system_instance_fn)dlsym(handle,
        "_ZN2ux6wgtsys12WidgetSystem15sys_getInstanceEv");
    if (!get_mouse_position || !get_system_instance) return 2;

    uint32_t ui_rx = 0;
    if (!load_ui_maps(&ui_rx, &ui_rw_base)) return 3;
    if (!mtf2_probe_and_init(&hook_ctx)) return 4;

    patched_press_target = (event_fn)(uintptr_t)
        (hook_ctx.obj_base + LIBOBJ_PRESS_RVA + 1u);
    patched_release_target = (event_fn)(uintptr_t)
        (hook_ctx.obj_base + LIBOBJ_RELEASE_RVA + 1u);
    patched_global_ctor_target = (global_ctor_fn)(uintptr_t)
        (hook_ctx.vu2_base + VIEWGLOBAL_FACTORY_RVA);
    patched_setting_ctor_target = (global_ctor_fn)(uintptr_t)
        (hook_ctx.vu2_base + VIEWSETTING_FACTORY_RVA);
    get_layouter_instance = (layouter_instance_fn)(uintptr_t)
        (hook_ctx.obj_base + LIBOBJ_LAYOUTER_GET_RVA + 1u);
    if (!event_entry_matches(patched_press_target, press_prologue, 0) ||
        !event_entry_matches(patched_release_target, release_prologue, 1) ||
        !global_ctor_entry_matches(patched_global_ctor_target) ||
        !setting_ctor_entry_matches(patched_setting_ctor_target)) {
        return 5;
    }

    code_page = (unsigned char *)mmap(NULL, CODE_PAGE_BYTES,
                                     PROT_READ | PROT_WRITE,
                                     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (code_page == MAP_FAILED || !code_page) {
        code_page = NULL;
        return 6;
    }
    memset(code_page, 0, CODE_PAGE_BYTES);
    build_original_trampoline(code_page + PRESS_TRAMPOLINE_OFF,
                              patched_press_target, press_prologue);
    build_original_trampoline(code_page + RELEASE_TRAMPOLINE_OFF,
                              patched_release_target, release_prologue);
    build_global_ctor_trampoline(
        code_page + GLOBAL_CTOR_TRAMPOLINE_OFF,
        patched_global_ctor_target);
    build_setting_ctor_trampoline(
        code_page + SETTING_CTOR_TRAMPOLINE_OFF,
        patched_setting_ctor_target);
    if (protect_code(code_page, CODE_PAGE_BYTES,
                     PROT_READ | PROT_EXEC)) {
        munmap(code_page, CODE_PAGE_BYTES);
        code_page = NULL;
        return 6;
    }
    call_original_press = (event_fn)(uintptr_t)
        (code_page + PRESS_TRAMPOLINE_OFF + 1u);
    call_original_release = (event_fn)(uintptr_t)
        (code_page + RELEASE_TRAMPOLINE_OFF + 1u);
    call_original_global_ctor = (global_ctor_fn)(uintptr_t)
        (code_page + GLOBAL_CTOR_TRAMPOLINE_OFF + 1u);
    call_original_setting_ctor = (global_ctor_fn)(uintptr_t)
        (code_page + SETTING_CTOR_TRAMPOLINE_OFF + 1u);

    if (!install_transaction(ui_rx)) {
        munmap(code_page, CODE_PAGE_BYTES);
        code_page = NULL;
        call_original_press = NULL;
        call_original_release = NULL;
        call_original_global_ctor = NULL;
        call_original_setting_ctor = NULL;
        return 7;
    }

#ifdef A6400_MTF2_INPUT_PROBE_ONLY
    /* The input probe is observation-only. Its failure must not disable the
     * already-installed touch bridge; it publishes its own diagnostic status. */
    (void)a6400_mtf2_input_probe_install(hook_ctx.obj_base);
#endif
    install_result = 0;
    __sync_synchronize();
    publish_state();
    return 0;
}
