/* Read-only Sony MENU object locator for A6400 MTF2 diagnosis. */
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

#define LOG_PATH "/tmp_bt/a6400-mtf2-menu-scan.log"
#define UI_CTX_OFF 0x0E8Cu
#define MAX_MAPS 256

struct map_range {
    uint32_t start, end;
    int writable;
    char path[256];
};

struct runtime {
    int pid;
    int memfd;
    uint32_t ui_rw;
    uint32_t vu2;
    uint32_t cc;
    uint32_t prof;
    uint32_t menu_vtbl;
    uint32_t node_vtbl;
    int map_count;
    struct map_range maps[MAX_MAPS];
};

static uint32_t now_ms(void) {
    struct {
        long seconds;
        long nanoseconds;
    } ts;
    if (syscall(SYS_clock_gettime, 1, &ts) != 0) return 0;
    return (uint32_t)((uint64_t)ts.seconds * 1000u +
                      (uint64_t)ts.nanoseconds / 1000000u);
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

static int ends_with(const char *text, const char *suffix) {
    size_t text_len = strlen(text);
    size_t suffix_len = strlen(suffix);
    return text_len >= suffix_len &&
           strcmp(text + text_len - suffix_len, suffix) == 0;
}

static int load_maps(struct runtime *rt) {
    char path[64];
    snprintf(path, sizeof(path), "/proc/%d/maps", rt->pid);
    FILE *fp = fopen(path, "r");
    if (!fp) return 0;

    rt->map_count = 0;
    rt->ui_rw = 0;
    rt->vu2 = 0;
    rt->cc = 0;
    char line[512];
    while (fgets(line, sizeof(line), fp)) {
        char *p = line;
        uint32_t start = parse_hex(p, (const char **)&p);
        if (*p++ != '-') continue;
        uint32_t end = parse_hex(p, (const char **)&p);
        while (*p == ' ') ++p;
        char *perms = p;
        while (*p && *p != ' ') ++p;
        if (*p) *p++ = 0;
        while (*p == ' ') ++p;
        char *offset = p;
        while (*p && *p != ' ') ++p;
        if (*p) *p++ = 0;
        while (*p == ' ') ++p;
        while (*p && *p != ' ') ++p;
        while (*p == ' ') ++p;
        while (*p && *p != ' ') ++p;
        while (*p == ' ') ++p;
        char *pathp = p;
        while (*pathp == ' ') ++pathp;
        size_t plen = strcspn(pathp, "\r\n");
        pathp[plen] = 0;
        int writable = perms[0] == 'r' && perms[1] == 'w';

        if (rt->map_count < MAX_MAPS) {
            struct map_range *map = &rt->maps[rt->map_count++];
            map->start = start;
            map->end = end;
            map->writable = writable;
            snprintf(map->path, sizeof(map->path), "%s", pathp);
        }
        if (plen && !strcmp(offset, "00000000") &&
            !strncmp(perms, "r-xp", 4)) {
            if (ends_with(pathp, "b/viewUnified2.so")) rt->vu2 = start;
            if (ends_with(pathp, "/CautionConfig.so")) rt->cc = start;
        }
        if (writable && strstr(pathp, "/a6400-film-ui-")) {
            rt->ui_rw = start;
        }
    }
    fclose(fp);
    return rt->ui_rw && rt->vu2 && rt->cc && rt->map_count > 0;
}

static int read_exact(struct runtime *rt, uint32_t addr, void *out, size_t size) {
    return pread(rt->memfd, out, size, (off_t)addr) == (ssize_t)size;
}

static uint32_t read_u32(struct runtime *rt, uint32_t addr, int *ok) {
    uint32_t value = 0;
    int good = read_exact(rt, addr, &value, sizeof(value));
    if (ok) *ok = good;
    return value;
}

static int read_context(struct runtime *rt, uint32_t *hits,
                        int16_t *x, int16_t *y) {
    uint32_t ctx = rt->ui_rw + UI_CTX_OFF;
    *hits = read_u32(rt, ctx + 0x18u, NULL);
    *x = (int16_t)read_u32(rt, ctx + 0x0cu, NULL);
    *y = (int16_t)read_u32(rt, ctx + 0x0eu, NULL);
    rt->prof = read_u32(rt, ctx + 0x30u, NULL);
    rt->vu2 = read_u32(rt, ctx + 0x28u, NULL);
    rt->cc = read_u32(rt, ctx + 0x2cu, NULL);
    if (!rt->prof || !rt->vu2 || !rt->cc) return 0;
    uint32_t menu_off = read_u32(rt, rt->prof + 0x48u, NULL);
    uint32_t node_off = read_u32(rt, rt->prof + 0x58u, NULL);
    rt->menu_vtbl = rt->vu2 + menu_off;
    rt->node_vtbl = rt->cc + node_off;
    return rt->menu_vtbl && rt->node_vtbl;
}

static int address_in_rw_map(const struct runtime *rt, uint32_t addr,
                             uint32_t size) {
    for (int i = 0; i < rt->map_count; ++i) {
        const struct map_range *map = &rt->maps[i];
        if (map->writable && addr >= map->start && addr < map->end &&
            size <= map->end - addr) {
            return 1;
        }
    }
    return 0;
}

static void log_candidate(FILE *out, struct runtime *rt, uint32_t menu,
                          uint32_t root, uint32_t node_refs) {
    int ok1 = 0, ok2 = 0, ok3 = 0, ok4 = 0, ok5 = 0;
    uint32_t self = read_u32(rt, menu + 0x1cu, &ok1);
    uint32_t root_ptr = read_u32(rt, menu + 0x186acu, &ok2);
    uint32_t root_vtbl = root_ptr ? read_u32(rt, root_ptr, &ok3) : 0;
    uint32_t rows = root_ptr ? read_u32(rt, root_ptr + 8u, &ok4) : 0;
    uint32_t row = read_u32(rt, menu + 0x1f8u, &ok5);
    fprintf(out,
            "MENU_CANDIDATE addr=%08x self=%08x selfflag=%d byte21=%u "
            "root=%08x root_vtbl=%08x rows=%u menu_row=%08x "
            "node_refs=%u ok=%d%d%d%d%d\n",
            menu, self, self == menu,
            read_u32(rt, menu + 0x21u, NULL) & 0xffu,
            root_ptr, root_vtbl, rows, row, node_refs,
            ok1, ok2, ok3, ok4, ok5);
    fflush(out);
}

static void scan_once(struct runtime *rt, FILE *out) {
    uint32_t hits = 0;
    int16_t x = 0, y = 0;
    if (!read_context(rt, &hits, &x, &y)) return;

    fprintf(out,
            "MTF2_SCAN ms=%u hits=%u x=%d y=%d vu2=%08x cc=%08x "
            "prof=%08x menu_vtbl=%08x node_vtbl=%08x\n",
            now_ms(), hits, x, y, rt->vu2, rt->cc, rt->prof,
            rt->menu_vtbl, rt->node_vtbl);
    fflush(out);

    uint32_t node_refs = 0;
    uint8_t buffer[65536];
    for (int mi = 0; mi < rt->map_count; ++mi) {
        const struct map_range *map = &rt->maps[mi];
        if (!map->writable || map->end - map->start > 0x800000u) continue;
        uint32_t cursor = (map->start + 3u) & ~3u;
        while (cursor + 4u <= map->end) {
            size_t request = map->end - cursor;
            if (request > sizeof(buffer)) request = sizeof(buffer);
            ssize_t n = pread(rt->memfd, buffer, request, (off_t)cursor);
            if (n < 4) break;
            for (ssize_t i = 0; i + 4 <= n; i += 4) {
                uint32_t value;
                memcpy(&value, buffer + i, sizeof(value));
                uint32_t addr = cursor + (uint32_t)i;
                if (value == rt->node_vtbl) {
                    ++node_refs;
                    if (node_refs <= 32u) {
                        uint32_t self = read_u32(rt, addr, NULL);
                        uint32_t childs =
                            self ? read_u32(rt, self + 8u, NULL) : 0;
                        fprintf(out, "NODE_PTR addr=%08x childs=%u\n",
                                addr, childs);
                        fflush(out);
                    }
                }
                if (value == rt->menu_vtbl &&
                    address_in_rw_map(rt, addr, 0x186b0u)) {
                    log_candidate(out, rt, addr, 0, node_refs);
                }
            }
            cursor += (uint32_t)n & ~3u;
        }
    }
    fprintf(out, "MTF2_SCAN_END node_refs=%u\n", node_refs);
    fflush(out);
}

int main(void) {
    FILE *out = fopen(LOG_PATH, "w");
    if (!out) return 1;
    fprintf(out, "A6400_MTF2_MENU_SCAN_BEGIN\n");
    fflush(out);

    struct runtime rt;
    memset(&rt, 0, sizeof(rt));
    for (;;) {
        rt.pid = find_im_pid();
        if (rt.pid <= 0) {
            usleep(500000);
            continue;
        }
        char mempath[64];
        snprintf(mempath, sizeof(mempath), "/proc/%d/mem", rt.pid);
        rt.memfd = open(mempath, O_RDONLY);
        if (rt.memfd < 0 || !load_maps(&rt)) {
            if (rt.memfd >= 0) close(rt.memfd);
            usleep(500000);
            continue;
        }
        scan_once(&rt, out);
        close(rt.memfd);
        sleep(1);
    }
}
