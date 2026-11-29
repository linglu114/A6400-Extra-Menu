/* Read-only MTF2 state logger for A6400.
 *
 * Runs independently from the UI and only reads /proc/<im>/maps and the
 * mapped UI's exported status/context words. It never calls Sony APIs,
 * writes target memory, injects input, or changes the UI.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define LOG_PATH "/tmp_bt/a6400-mtf2-watch.log"
#define UI_TOUCH_EN_OFF     0x010Cu
#define UI_TOUCH_OK_OFF     0x011Cu
#define UI_TOUCH_HITS_OFF   0x0120u
#define UI_CTX_VADDR_OFF    0x0E8Cu
#define UI_WAIT_OFF         0x0F78u
#define UI_PROBE_MS_OFF     0x0F80u
#define HOOK_DIAG_MAGIC     0x3147544Du
#define HOOK_DIAG_VERSION   3u
#define INPUT_DIAG_MAGIC    0x3150494Du
#define INPUT_DIAG_VERSION  1u
#define INPUT_RING_OFFSET   40u
#define INPUT_EVENT_BYTES   40u

struct sample {
    uint32_t en, ok, hits;
    int32_t supported, was_pressed, press_valid;
    int16_t x, y, last_x, last_y;
    uint32_t last_action, ctx_hits;
    uint32_t lookup, is_hit, obj_base, vu2_base, cc_base, prof;
    uint32_t wait_release, probe_ms;
    uint32_t have_hook_diag;
    uint32_t hook_supported, hook_last_action, hook_hits, hook_probe_stage;
    uint32_t hook_diag_stage, hook_lookup_err, hook_menu, hook_main_state;
    uint32_t global_stage, global_scan_bytes, global_scan_maps, global_candidates;
    uint32_t global_last_view, global_last_controller;
    uint32_t global_last_count, global_last_current;
    uint32_t global_last_widgets, global_last_buttons, global_last_hits;
    int16_t hook_x, hook_y;
    uint32_t popup, popup_open, pnode, pnode_vtbl;
    uint32_t popup_total, popup_visible, popup_top, popup_hlt;
    uint32_t popup_item, popup_event, menu_selected;
    uint32_t view, view_vtbl, view_mode, view_widget;
    uint32_t popup_branch, popup_hit_mask;
    uint32_t model_view_source, model_stage, model_node, model_item;
    uint32_t have_input_diag;
    uint32_t input_install_result, input_install_stage;
    uint32_t input_callback_calls, input_create_calls, input_push_calls;
    uint32_t input_ring_capacity, input_ring_total;
};

struct input_event_record {
    uint32_t ordinal;
    uint32_t kind;
    uint32_t a;
    uint32_t b;
    uint32_t c;
    uint32_t d;
    uint32_t e;
    uint32_t f;
    uint32_t g;
    uint32_t h;
};

static uint32_t now_ms(void) {
    struct timespec ts;
    if (syscall(SYS_clock_gettime, CLOCK_MONOTONIC, &ts) != 0) return 0;
    return (uint32_t)((uint64_t)ts.tv_sec * 1000u + (uint64_t)ts.tv_nsec / 1000000u);
}

static int parse_pid(const char *text) {
    unsigned value = 0;
    unsigned digits = 0;
    while (*text >= '0' && *text <= '9') {
        value = value * 10u + (unsigned)(*text++ - '0');
        ++digits;
    }
    return digits && !*text && value > 0u ? (int)value : -1;
}

static uint32_t parse_hex(const char *text, const char **end) {
    uint32_t value = 0;
    while (*text) {
        unsigned digit;
        if (*text >= '0' && *text <= '9') digit = (unsigned)(*text - '0');
        else if (*text >= 'a' && *text <= 'f') digit = (unsigned)(*text - 'a' + 10);
        else if (*text >= 'A' && *text <= 'F') digit = (unsigned)(*text - 'A' + 10);
        else break;
        value = (value << 4) | digit;
        ++text;
    }
    if (end) *end = text;
    return value;
}

static int find_im_pid(void) {
    DIR *dir = opendir("/proc");
    if (!dir) return -1;
    struct dirent *ent;
    int pid = -1;
    while ((ent = readdir(dir)) != NULL) {
        int value = parse_pid(ent->d_name);
        if (value <= 0) continue;
        char path[64], comm[32];
        snprintf(path, sizeof(path), "/proc/%d/comm", value);
        int fd = open(path, O_RDONLY);
        if (fd < 0) continue;
        ssize_t n = read(fd, comm, sizeof(comm) - 1u);
        close(fd);
        if (n <= 0) continue;
        comm[n] = 0;
        char *nl = strchr(comm, '\n');
        if (nl) *nl = 0;
        if (!strcmp(comm, "im.elf")) {
            pid = value;
            break;
        }
    }
    closedir(dir);
    return pid;
}

static uint32_t find_ui_rw_base(int pid) {
    char path[64];
    snprintf(path, sizeof(path), "/proc/%d/maps", pid);
    FILE *fp = fopen(path, "r");
    if (!fp) return 0;
    char line[512];
    uint32_t base = 0;
    while (fgets(line, sizeof(line), fp)) {
        if (!strstr(line, "/a6400-film-ui-") || !strstr(line, "rw-p")) continue;
        base = parse_hex(line, NULL);
        break;
    }
    fclose(fp);
    return base;
}

static int ends_with(const char *text, const char *suffix) {
    size_t text_len = strlen(text);
    size_t suffix_len = strlen(suffix);
    return text_len >= suffix_len &&
           !strcmp(text + text_len - suffix_len, suffix);
}

static uint32_t find_hook_rw_range(int pid, uint32_t *end_out) {
    char path[64];
    snprintf(path, sizeof(path), "/proc/%d/maps", pid);
    FILE *fp = fopen(path, "r");
    if (!fp) return 0;
    char line[512];
    uint32_t lo_out = 0, hi_out = 0;
    while (fgets(line, sizeof(line), fp)) {
        unsigned lo = 0, hi = 0;
        char perms[5] = {0}, path_text[256] = {0};
        int fields = sscanf(line, "%x-%x %4s %*s %*s %*s %255s",
                            &lo, &hi, perms, path_text);
        if (fields < 4 || !ends_with(path_text, "/a6400-mtf2-hook.so") ||
            strcmp(perms, "rw-p"))
            continue;
        lo_out = lo;
        hi_out = hi;
        break;
    }
    fclose(fp);
    *end_out = hi_out;
    return lo_out;
}

static int read_words(int fd, uint32_t addr, void *out, size_t bytes) {
    return pread(fd, out, bytes, (off_t)addr) == (ssize_t)bytes;
}

static uint32_t find_hook_diag(int fd, int pid) {
    uint32_t end = 0;
    uint32_t start = find_hook_rw_range(pid, &end);
    if (!start || end <= start || end - start > 1024u * 1024u) return 0;
    uint8_t buffer[4096];
    uint32_t cursor = (start + 3u) & ~3u;
    while (cursor + 8u <= end) {
        size_t request = end - cursor;
        if (request > sizeof(buffer)) request = sizeof(buffer);
        ssize_t n = pread(fd, buffer, request, (off_t)cursor);
        if (n < 8) break;
        for (ssize_t at = 0; at + 8 <= n; at += 4) {
            uint32_t magic = 0, version = 0;
            memcpy(&magic, buffer + at, sizeof(magic));
            memcpy(&version, buffer + at + 4u, sizeof(version));
            if (magic == HOOK_DIAG_MAGIC && version == HOOK_DIAG_VERSION)
                return cursor + (uint32_t)at;
        }
        cursor += (uint32_t)n & ~3u;
    }
    return 0;
}

static uint32_t find_input_diag(int fd, int pid) {
    uint32_t end = 0;
    uint32_t start = find_hook_rw_range(pid, &end);
    if (!start || end <= start || end - start > 1024u * 1024u) return 0;
    uint8_t buffer[4096];
    uint32_t cursor = (start + 3u) & ~3u;
    while (cursor + 8u <= end) {
        size_t request = end - cursor;
        if (request > sizeof(buffer)) request = sizeof(buffer);
        ssize_t n = pread(fd, buffer, request, (off_t)cursor);
        if (n < 8) break;
        for (ssize_t at = 0; at + 8 <= n; at += 4) {
            uint32_t magic = 0, version = 0;
            memcpy(&magic, buffer + at, sizeof(magic));
            memcpy(&version, buffer + at + 4u, sizeof(version));
            if (magic == INPUT_DIAG_MAGIC &&
                version == INPUT_DIAG_VERSION)
                return cursor + (uint32_t)at;
        }
        cursor += (uint32_t)n & ~3u;
    }
    return 0;
}

static int read_hook_diag(int fd, uint32_t addr, struct sample *s) {
    if (!addr) return 0;
    uint32_t words[21];
    if (!read_words(fd, addr, words, sizeof(words))) return 0;
    if (words[0] != HOOK_DIAG_MAGIC || words[1] != HOOK_DIAG_VERSION)
        return 0;
    s->have_hook_diag = 1u;
    s->hook_supported = words[2];
    s->hook_last_action = words[3];
    s->hook_hits = words[4];
    s->hook_probe_stage = words[5];
    s->hook_diag_stage = words[6];
    s->hook_lookup_err = words[7];
    s->hook_menu = words[8];
    s->hook_main_state = words[9];
    s->global_stage = words[10];
    s->global_scan_bytes = words[11];
    s->global_scan_maps = words[12];
    s->global_candidates = words[13];
    s->global_last_view = words[14];
    s->global_last_controller = words[15];
    s->global_last_count = words[16];
    s->global_last_current = words[17];
    s->global_last_widgets = words[18];
    s->global_last_buttons = words[19];
    s->global_last_hits = words[20];
    if (!read_words(fd, addr + 84u, &s->hook_x, sizeof(s->hook_x)) ||
        !read_words(fd, addr + 86u, &s->hook_y, sizeof(s->hook_y)))
        return 0;
    uint32_t popup_words[17];
    if (!read_words(fd, addr + 88u, popup_words, sizeof(popup_words)))
        return 0;
    s->popup = popup_words[0];
    s->popup_open = popup_words[1];
    s->pnode = popup_words[2];
    s->pnode_vtbl = popup_words[3];
    s->popup_total = popup_words[4];
    s->popup_visible = popup_words[5];
    s->popup_top = popup_words[6];
    s->popup_hlt = popup_words[7];
    s->popup_item = popup_words[8];
    s->popup_event = popup_words[9];
    s->menu_selected = popup_words[10];
    s->view = popup_words[11];
    s->view_vtbl = popup_words[12];
    s->view_mode = popup_words[13];
    s->view_widget = popup_words[14];
    s->popup_branch = popup_words[15];
    s->popup_hit_mask = popup_words[16];
    uint32_t model_words[4];
    if (!read_words(fd, addr + 156u, model_words, sizeof(model_words)))
        return 0;
    s->model_view_source = model_words[0];
    s->model_stage = model_words[1];
    s->model_node = model_words[2];
    s->model_item = model_words[3];
    return 1;
}

static int read_input_diag_header(int fd, uint32_t addr,
                                  struct sample *s) {
    if (!addr) return 0;
    uint32_t words[10];
    if (!read_words(fd, addr, words, sizeof(words))) return 0;
    if (words[0] != INPUT_DIAG_MAGIC ||
        words[1] != INPUT_DIAG_VERSION)
        return 0;
    s->have_input_diag = 1u;
    s->input_install_result = words[2];
    s->input_install_stage = words[3];
    s->input_callback_calls = words[4];
    s->input_create_calls = words[5];
    s->input_push_calls = words[6];
    s->input_ring_capacity = words[7];
    s->input_ring_total = words[8];
    return 1;
}

static int read_sample(int fd, uint32_t rw_base, uint32_t hook_diag,
                       uint32_t input_diag, struct sample *s) {
    memset(s, 0, sizeof(*s));
    if (!read_words(fd, rw_base + UI_TOUCH_EN_OFF, &s->en, sizeof(uint32_t))) return 0;
    if (!read_words(fd, rw_base + UI_TOUCH_OK_OFF, &s->ok, sizeof(uint32_t))) return 0;
    if (!read_words(fd, rw_base + UI_TOUCH_HITS_OFF, &s->hits, sizeof(uint32_t))) return 0;

    uint32_t ctx = rw_base + UI_CTX_VADDR_OFF;
    if (!read_words(fd, ctx, &s->supported, sizeof(s->supported))) return 0;
    if (!read_words(fd, ctx + 4u, &s->was_pressed, sizeof(s->was_pressed))) return 0;
    if (!read_words(fd, ctx + 8u, &s->press_valid, sizeof(s->press_valid))) return 0;
    if (!read_words(fd, ctx + 12u, &s->x, sizeof(s->x))) return 0;
    if (!read_words(fd, ctx + 14u, &s->y, sizeof(s->y))) return 0;
    if (!read_words(fd, ctx + 16u, &s->last_x, sizeof(s->last_x))) return 0;
    if (!read_words(fd, ctx + 18u, &s->last_y, sizeof(s->last_y))) return 0;
    if (!read_words(fd, ctx + 20u, &s->last_action, sizeof(s->last_action))) return 0;
    if (!read_words(fd, ctx + 24u, &s->ctx_hits, sizeof(s->ctx_hits))) return 0;
    if (!read_words(fd, ctx + 28u, &s->lookup, sizeof(s->lookup))) return 0;
    if (!read_words(fd, ctx + 32u, &s->is_hit, sizeof(s->is_hit))) return 0;
    if (!read_words(fd, ctx + 36u, &s->obj_base, sizeof(s->obj_base))) return 0;
    if (!read_words(fd, ctx + 40u, &s->vu2_base, sizeof(s->vu2_base))) return 0;
    if (!read_words(fd, ctx + 44u, &s->cc_base, sizeof(s->cc_base))) return 0;
    if (!read_words(fd, ctx + 48u, &s->prof, sizeof(s->prof))) return 0;
    if (!read_words(fd, rw_base + UI_WAIT_OFF, &s->wait_release,
                    sizeof(s->wait_release))) return 0;
    if (!read_words(fd, rw_base + UI_PROBE_MS_OFF, &s->probe_ms,
                    sizeof(s->probe_ms))) return 0;
    (void)read_hook_diag(fd, hook_diag, s);
    (void)read_input_diag_header(fd, input_diag, s);
    return 1;
}

static int same_sample(const struct sample *a, const struct sample *b) {
    return !memcmp(a, b, sizeof(*a));
}

static void print_sample(FILE *out, uint32_t ms, const struct sample *s) {
    fprintf(out,
            "MTF2_STATE ms=%u en=%u ok=%u hits=%u supported=%d was=%d pvalid=%d "
            "x=%d y=%d last=%d,%d action=%u ctx_hits=%u wait=%u "
            "lookup=%08x is_hit=%08x obj=%08x vu2=%08x cc=%08x prof=%08x "
            "hookdiag=%u hk_ok=%u hk_action=%u hk_hits=%u hk_probe=%u "
            "diag_stage=%u lookup_err=%u menu=%08x main_state=%u "
            "gstage=%u gscan=%u gmaps=%u gcand=%u gview=%08x "
            "gctrl=%08x gcount=%u gcur=%u gwidgets=%u gbuttons=%u "
            "ghits=%u gxy=%d,%d "
            "popup=%08x popen=%u pnode=%08x pvt=%08x ptotal=%u pvis=%u "
            "ptop=%u phlt=%u pitem=%u pevt=%08x msel=%08x "
            "pview=%08x pviewvt=%08x pvmode=%u pvw=%08x pbr=%u phits=%02x "
            "mvsrc=%u mstage=%u mnode=%08x mitem=%08x\n",
            ms, s->en, s->ok, s->hits, s->supported, s->was_pressed,
            s->press_valid, s->x, s->y, s->last_x, s->last_y, s->last_action,
            s->ctx_hits, s->wait_release, s->lookup, s->is_hit, s->obj_base,
            s->vu2_base, s->cc_base, s->prof, s->have_hook_diag,
            s->hook_supported, s->hook_last_action, s->hook_hits,
            s->hook_probe_stage, s->hook_diag_stage, s->hook_lookup_err,
            s->hook_menu, s->hook_main_state, s->global_stage,
            s->global_scan_bytes, s->global_scan_maps, s->global_candidates,
            s->global_last_view, s->global_last_controller,
            s->global_last_count, s->global_last_current,
            s->global_last_widgets, s->global_last_buttons,
            s->global_last_hits, s->hook_x, s->hook_y,
            s->popup, s->popup_open, s->pnode, s->pnode_vtbl,
            s->popup_total, s->popup_visible, s->popup_top,
            s->popup_hlt, s->popup_item, s->popup_event,
            s->menu_selected, s->view, s->view_vtbl, s->view_mode,
            s->view_widget, s->popup_branch, s->popup_hit_mask,
            s->model_view_source, s->model_stage, s->model_node,
            s->model_item);
    fprintf(out,
            "MTF2_INPUT_STATE inputdiag=%u iinstall=%u istage=%u "
            "icb=%u icreate=%u ipush=%u icap=%u itotal=%u\n",
            s->have_input_diag, s->input_install_result,
            s->input_install_stage, s->input_callback_calls,
            s->input_create_calls, s->input_push_calls,
            s->input_ring_capacity, s->input_ring_total);
    fflush(out);
}

static void dump_input_events(FILE *out, int fd, uint32_t addr,
                              uint32_t *seen_total) {
    struct sample header;
    memset(&header, 0, sizeof(header));
    if (!read_input_diag_header(fd, addr, &header)) return;
    uint32_t total = header.input_ring_total;
    uint32_t capacity = header.input_ring_capacity;
    if (!capacity || capacity > 256u) return;
    if (total < *seen_total) {
        fprintf(out, "MTF2_INPUT_RESET previous=%u current=%u\n",
                *seen_total, total);
        *seen_total = 0u;
    }
    if (total == *seen_total) return;
    uint32_t first = *seen_total + 1u;
    if (total - first + 1u > capacity) first = total - capacity + 1u;
    for (uint32_t ordinal = first; ordinal <= total; ordinal++) {
        uint32_t index = (ordinal - 1u) & (capacity - 1u);
        struct input_event_record record;
        uint32_t offset = addr + INPUT_RING_OFFSET +
                          index * INPUT_EVENT_BYTES;
        if (!read_words(fd, offset, &record, sizeof(record))) break;
        if (record.ordinal != ordinal) continue;
        fprintf(out,
                "MTF2_INPUT_EVENT ordinal=%u kind=%u "
                "a=%08x b=%08x c=%08x d=%08x "
                "e=%08x f=%08x g=%08x h=%08x\n",
                record.ordinal, record.kind, record.a, record.b,
                record.c, record.d, record.e, record.f, record.g,
                record.h);
        *seen_total = ordinal;
    }
    fflush(out);
}

int main(void) {
    FILE *out = fopen(LOG_PATH, "a");
    if (!out) return 1;
    fprintf(out, "A6400_MTF2_WATCH_BEGIN\n");
    fflush(out);

    int pid = -1, memfd = -1;
    uint32_t rw_base = 0;
    uint32_t hook_diag = 0;
    uint32_t input_diag = 0;
    uint32_t input_seen = 0;
    struct sample previous;
    memset(&previous, 0, sizeof(previous));
    int have_previous = 0;
    uint32_t last_log = 0;

    for (;;) {
        if (pid <= 0 || kill(pid, 0) != 0) {
            if (memfd >= 0) close(memfd);
            memfd = -1;
            rw_base = 0;
            hook_diag = 0;
            input_diag = 0;
            input_seen = 0;
            pid = find_im_pid();
            if (pid > 0) {
                char path[64];
                snprintf(path, sizeof(path), "/proc/%d/mem", pid);
                memfd = open(path, O_RDONLY);
            }
        }
        if (pid > 0 && memfd >= 0 && !rw_base) rw_base = find_ui_rw_base(pid);
        if (pid > 0 && memfd >= 0 && !hook_diag)
            hook_diag = find_hook_diag(memfd, pid);
        if (pid > 0 && memfd >= 0 && !input_diag)
            input_diag = find_input_diag(memfd, pid);

        struct sample current;
        uint32_t ms = now_ms();
        if (pid > 0 && memfd >= 0 && rw_base &&
            read_sample(memfd, rw_base, hook_diag, input_diag, &current)) {
            dump_input_events(out, memfd, input_diag, &input_seen);
            if (!have_previous || !same_sample(&previous, &current) ||
                (uint32_t)(ms - last_log) >= 4000u) {
                print_sample(out, ms, &current);
                previous = current;
                have_previous = 1;
                last_log = ms;
            }
        } else {
            if (have_previous) {
                fprintf(out, "MTF2_WAIT_UI ms=%u pid=%d rw=%08x\n", ms, pid, rw_base);
                fflush(out);
                have_previous = 0;
            }
            rw_base = 0;
        }
        usleep(250000);
    }
}
