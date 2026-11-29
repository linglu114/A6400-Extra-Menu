/* Read-only live scan for A6400 first/second-level menu view objects. */
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define MAX_MAPS 4096
#define VIEW_BASE_MENU_PRIMARY_RVA   0x008e0b58u
#define VIEW_BASE_MENU_SECONDARY_RVA 0x008e0cbcu
#define VIEW_BASE_MENU_OBJECT_SIZE   0x148u
#define VIEW_GLOBAL_MENU_PRIMARY_RVA  0x008e1458u
#define VIEW_GLOBAL_MENU_SECONDARY_RVA 0x008e15bcu
#define VIEW_GLOBAL_MENU_OBJECT_SIZE  0x158u
#define MENU_LAYOUT_VTABLE_RVA        0x008e0ff8u
#define MENU_LAYOUT_DUMP_SIZE         0x100u
#define PAS_BTN_IMAGE_STRING_RVA      0x00937b38u
#define MAX_BUTTON_OBJECTS            64u

struct map_range {
    uint32_t start;
    uint32_t end;
    int writable;
    char path[256];
};

struct target {
    uint32_t value;
    const char *name;
    unsigned hits;
};

static int in_range(uint32_t value, uint32_t start, uint32_t end) {
    return value >= start && value < end;
}

static const struct map_range *find_map(const struct map_range maps[], int count,
                                        uint32_t address) {
    for (int i = 0; i < count; ++i)
        if (address >= maps[i].start && address < maps[i].end) return &maps[i];
    return NULL;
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

static int load_maps(int pid, struct map_range maps[MAX_MAPS],
                     uint32_t *view_base, uint32_t *caution_base) {
    char path[64];
    snprintf(path, sizeof(path), "/proc/%d/maps", pid);
    FILE *fp = fopen(path, "r");
    if (!fp) return 0;

    int count = 0;
    char line[512];
    *view_base = 0;
    *caution_base = 0;
    while (fgets(line, sizeof(line), fp) && count < MAX_MAPS) {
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
        char *map_path = p;
        while (*map_path == ' ') ++map_path;
        size_t len = strcspn(map_path, "\r\n");
        map_path[len] = 0;

        struct map_range *map = &maps[count++];
        map->start = start;
        map->end = end;
        map->writable = perms[0] == 'r' && perms[1] == 'w';
        snprintf(map->path, sizeof(map->path), "%s", map_path);
        if (len && !strcmp(offset, "00000000") &&
            !strncmp(perms, "r-xp", 4)) {
            if (strstr(map_path, "/viewUnified2.so")) *view_base = start;
            if (strstr(map_path, "/CautionConfig.so")) *caution_base = start;
        }
    }
    fclose(fp);
    return count;
}

static void scan_map(int fd, const struct map_range *map,
                     struct target *targets, unsigned target_count) {
    int heap_like = map->path[0] == 0 ||
                    strstr(map->path, "[heap]") ||
                    strstr(map->path, "[anon") ||
                    strstr(map->path, "/dev/ashmem") ||
                    strstr(map->path, "memfd:");
    if (!map->writable || !heap_like || map->end <= map->start) return;
    uint8_t buffer[65536];
    uint32_t cursor = (map->start + 3u) & ~3u;
    while (cursor + sizeof(uint32_t) <= map->end) {
        size_t request = map->end - cursor;
        if (request > sizeof(buffer)) request = sizeof(buffer);
        ssize_t n = pread(fd, buffer, request, (off_t)cursor);
        if (n < (ssize_t)sizeof(uint32_t)) break;
        for (ssize_t i = 0; i + (ssize_t)sizeof(uint32_t) <= n; i += 4) {
            uint32_t value;
            memcpy(&value, buffer + i, sizeof(value));
            for (unsigned t = 0; t < target_count; ++t) {
                if (value != targets[t].value || targets[t].hits >= 32u) continue;
                ++targets[t].hits;
                uint32_t address = cursor + (uint32_t)i;
                uint32_t head[12] = {0};
                if (pread(fd, head, sizeof(head), (off_t)address) ==
                    (ssize_t)sizeof(head)) {
                    printf("HIT %-20s map=%08x-%08x addr=%08x "
                           "words=%08x %08x %08x %08x %08x %08x "
                           "%08x %08x %08x %08x %08x %08x\n",
                           targets[t].name, map->start, map->end, address,
                           head[0], head[1], head[2], head[3], head[4],
                           head[5], head[6], head[7], head[8], head[9],
                           head[10], head[11]);
                    fflush(stdout);
                }
            }
        }
        cursor += (uint32_t)n & ~3u;
    }
}

static int resolve_vtable_name(int fd, uint32_t vptr, uint32_t view_base,
                               char name[192]) {
    uint32_t data_start = view_base + 0x008b5660u;
    uint32_t data_end = data_start + 0x0008ef48u;
    uint32_t rodata_start = view_base + 0x00666968u;
    uint32_t rodata_end = rodata_start + 0x001ac486u;
    if (!in_range(vptr, data_start, data_end)) return 0;

    for (unsigned delta = 0; delta <= 8u; delta += 8u) {
        if (vptr < delta + 4u) continue;
        uint32_t typeinfo = 0;
        if (pread(fd, &typeinfo, sizeof(typeinfo),
                  (off_t)(vptr - delta - 4u)) != (ssize_t)sizeof(typeinfo))
            continue;
        if (!in_range(typeinfo, data_start, data_end)) continue;
        uint32_t name_ptr = 0;
        if (pread(fd, &name_ptr, sizeof(name_ptr),
                  (off_t)(typeinfo + 4u)) != (ssize_t)sizeof(name_ptr))
            continue;
        if (!in_range(name_ptr, rodata_start, rodata_end)) continue;
        if (pread(fd, name, 191u, (off_t)name_ptr) != 191) continue;
        name[191] = 0;
        for (unsigned i = 0; i < 191u && name[i]; ++i)
            if (name[i] < 32 || name[i] > 126) return 0;
        if (name[0]) return 1;
    }
    return 0;
}

static void scan_view_objects(int fd, const struct map_range *map,
                              uint32_t view_base, uint32_t seen[256],
                              unsigned *seen_count) {
    int heap_like = map->path[0] == 0 ||
                    strstr(map->path, "[heap]") ||
                    strstr(map->path, "[anon") ||
                    strstr(map->path, "/dev/ashmem") ||
                    strstr(map->path, "memfd:");
    if (!map->writable || !heap_like || map->end <= map->start) return;
    uint32_t data_start = view_base + 0x008b5660u;
    uint32_t data_end = data_start + 0x0008ef48u;
    uint8_t buffer[65536];
    uint32_t cursor = (map->start + 3u) & ~3u;
    while (cursor + sizeof(uint32_t) <= map->end) {
        size_t request = map->end - cursor;
        if (request > sizeof(buffer)) request = sizeof(buffer);
        ssize_t n = pread(fd, buffer, request, (off_t)cursor);
        if (n < (ssize_t)sizeof(uint32_t)) break;
        for (ssize_t i = 0; i + (ssize_t)sizeof(uint32_t) <= n; i += 4) {
            uint32_t vptr;
            memcpy(&vptr, buffer + i, sizeof(vptr));
            if (!in_range(vptr, data_start, data_end)) continue;
            unsigned duplicate = 0;
            for (unsigned index = 0; index < *seen_count; ++index)
                if (seen[index] == vptr) {
                    duplicate = 1;
                    break;
                }
            if (duplicate || *seen_count >= 256u) continue;
            char name[192];
            if (!resolve_vtable_name(fd, vptr, view_base, name)) continue;
            seen[(*seen_count)++] = vptr;
            uint32_t address = cursor + (uint32_t)i;
            uint32_t head[8] = {0};
            if (pread(fd, head, sizeof(head), (off_t)address) ==
                (ssize_t)sizeof(head)) {
                printf("VOBJ map=%08x-%08x addr=%08x vptr=%08x rva=%06x "
                       "class=%s words=%08x %08x %08x %08x %08x %08x %08x %08x\n",
                       map->start, map->end, address, vptr,
                       vptr - view_base, name,
                       head[0], head[1], head[2], head[3],
                       head[4], head[5], head[6], head[7]);
                fflush(stdout);
            }
        }
        cursor += (uint32_t)n & ~3u;
    }
}

static void dump_named_object(int fd, const struct map_range maps[],
                              int map_count, uint32_t object,
                              uint32_t size, uint32_t view_base,
                              const char *label) {
    if (size > 0x1000u || object > UINT32_MAX - size) return;
    uint8_t bytes[0x1000];
    if (pread(fd, bytes, size, (off_t)object) != (ssize_t)size)
        return;

    printf("OBJ_BEGIN label=%s base=%08x size=%x\n", label, object, size);
    for (unsigned off = 0; off < size; off += 16u) {
        printf("OBJ_RAW label=%s +%03x", label, off);
        for (unsigned i = 0; i < 16u && off + i < size; ++i)
            printf(" %02x", bytes[off + i]);
        putchar('\n');
    }

    for (unsigned off = 0; off + 4u <= size; off += 4u) {
        uint32_t value;
        memcpy(&value, bytes + off, sizeof(value));
        if (!value) continue;
        const struct map_range *owner = find_map(maps, map_count, value);
        printf("OBJ_WORD label=%s +%03x=%08x%s%s", label, off, value,
               owner ? " map=" : "",
               owner ? owner->path[0] ? owner->path : "<anonymous>" : "");
        if (value == view_base + VIEW_BASE_MENU_PRIMARY_RVA)
            printf(" class=ViewBaseMenu-primary");
        else if (value == view_base + VIEW_BASE_MENU_SECONDARY_RVA)
            printf(" class=ViewBaseMenu-secondary");
        else if (value == view_base + VIEW_GLOBAL_MENU_PRIMARY_RVA)
            printf(" class=ViewGlobalMenu-primary");
        else if (value == view_base + VIEW_GLOBAL_MENU_SECONDARY_RVA)
            printf(" class=ViewGlobalMenu-secondary");
        else if (value == view_base + MENU_LAYOUT_VTABLE_RVA)
            printf(" class=MenuLayout");
        else if (in_range(value, view_base + 0x008b5660u,
                          view_base + 0x009445a8u)) {
            char name[192];
            if (resolve_vtable_name(fd, value, view_base, name))
                printf(" vptr_class=%s", name);
        }
        putchar('\n');
    }
    printf("OBJ_END label=%s base=%08x\n", label, object);
}

static uint32_t read_u32_at(int fd, uint32_t address) {
    uint32_t value = 0;
    if (pread(fd, &value, sizeof(value), (off_t)address) !=
        (ssize_t)sizeof(value))
        return 0;
    return value;
}

static void scan_button_objects(int fd, const struct map_range *map,
                                uint32_t view_base,
                                uint32_t seen[MAX_BUTTON_OBJECTS],
                                unsigned *seen_count) {
    int heap_like = map->path[0] == 0 ||
                    strstr(map->path, "[heap]") ||
                    strstr(map->path, "[anon") ||
                    strstr(map->path, "/dev/ashmem") ||
                    strstr(map->path, "memfd:");
    if (!map->writable || !heap_like || map->end <= map->start) return;

    const uint32_t expected = view_base + PAS_BTN_IMAGE_STRING_RVA;
    uint8_t buffer[65536];
    uint32_t cursor = (map->start + 3u) & ~3u;
    while (cursor + sizeof(uint32_t) <= map->end &&
           *seen_count < MAX_BUTTON_OBJECTS) {
        size_t request = map->end - cursor;
        if (request > sizeof(buffer)) request = sizeof(buffer);
        ssize_t n = pread(fd, buffer, request, (off_t)cursor);
        if (n < (ssize_t)sizeof(uint32_t)) break;
        for (ssize_t i = 0; i + (ssize_t)sizeof(uint32_t) <= n; i += 4) {
            uint32_t vptr;
            memcpy(&vptr, buffer + i, sizeof(vptr));
            if (vptr != expected) continue;
            uint32_t object = cursor + (uint32_t)i;
            unsigned duplicate = 0;
            for (unsigned k = 0; k < *seen_count; ++k) {
                if (seen[k] == object) {
                    duplicate = 1;
                    break;
                }
            }
            if (duplicate) continue;
            seen[(*seen_count)++] = object;
            uint32_t head[12] = {0};
            if (pread(fd, head, sizeof(head), (off_t)object) ==
                (ssize_t)sizeof(head)) {
                printf("BTN_VOBJ map=%08x-%08x addr=%08x "
                       "words=%08x %08x %08x %08x %08x %08x "
                       "%08x %08x %08x %08x %08x %08x\n",
                       map->start, map->end, object, head[0], head[1],
                       head[2], head[3], head[4], head[5], head[6],
                       head[7], head[8], head[9], head[10], head[11]);
                fflush(stdout);
            }
        }
        cursor += (uint32_t)n & ~3u;
    }
}

static int dump_global_controller(int fd, const struct map_range maps[],
                                  int map_count, uint32_t object,
                                  uint32_t view_base) {
    uint32_t controller = read_u32_at(fd, object + 0x14cu);
    if (!controller || !find_map(maps, map_count, controller)) return 0;

    uint32_t rows = read_u32_at(fd, controller + 8u);
    uint32_t count = read_u32_at(fd, controller + 12u);
    uint32_t mapping = read_u32_at(fd, controller + 4u);
    uint32_t current = read_u32_at(fd, controller + 20u);
    printf("GLOBAL_CONTROLLER view=%08x object=%08x rows=%08x "
           "mapping=%08x count=%u current=%u\n",
           object, controller, rows, mapping, count, current);
    dump_named_object(fd, maps, map_count, controller, 0x20u, view_base,
                      "ViewGlobalController");
    if (rows && count >= 1u && count <= 8u &&
        find_map(maps, map_count, rows)) {
        dump_named_object(fd, maps, map_count, rows, count * 16u, view_base,
                          "ViewGlobalCategoryRows");
        for (uint32_t i = 0; i < count; ++i) {
            uint32_t row = rows + i * 16u;
            uint32_t widget_id = read_u32_at(fd, row);
            uint32_t field4 = read_u32_at(fd, row + 4u);
            uint32_t field8 = read_u32_at(fd, row + 8u);
            uint32_t field12 = read_u32_at(fd, row + 12u);
            printf("GLOBAL_CATEGORY index=%u row=%08x widget_id=%08x "
                   "field04=%08x field08=%08x field0c=%08x\n",
                   i, row, widget_id, field4, field8, field12);
        }
    }
    if (mapping && count >= 1u && count <= 8u &&
        find_map(maps, map_count, mapping))
        dump_named_object(fd, maps, map_count, mapping, count * 16u, view_base,
                          "ViewGlobalDirectionMap");
    return 1;
}

int main(int argc, char **argv) {
    int duration = argc > 1 ? atoi(argv[1]) : 1;
    int interval_ms = argc > 2 ? atoi(argv[2]) : 1000;
    if (duration < 1) duration = 1;
    if (duration > 1800) duration = 1800;
    if (interval_ms < 10) interval_ms = 10;
    if (interval_ms > 5000) interval_ms = 5000;

    static struct map_range maps[MAX_MAPS];
    static uint32_t seen[256];
    static uint32_t seen_menu_objects[32];
    static uint32_t seen_global_menus[16];
    static uint32_t seen_menu_layouts[32];
    static uint32_t seen_buttons[MAX_BUTTON_OBJECTS];
    unsigned seen_menu_count = 0;
    unsigned seen_global_count = 0;
    unsigned seen_layout_count = 0;
    unsigned seen_button_count = 0;
    unsigned seen_count = 0;
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("VIEW_WATCH_BEGIN duration=%d interval_ms=%d\n",
           duration, interval_ms);

    for (int cycle = 0; cycle < duration; ++cycle) {
        int pid = find_im_pid();
        if (pid <= 0) {
            printf("VIEW_WATCH_WAIT cycle=%d no_im_pid\n", cycle);
                usleep((useconds_t)interval_ms * 1000u);
            continue;
        }
        char mempath[64];
        snprintf(mempath, sizeof(mempath), "/proc/%d/mem", pid);
        int fd = open(mempath, O_RDONLY);
        if (fd < 0) {
            printf("VIEW_WATCH_WAIT cycle=%d open_mem\n", cycle);
                usleep((useconds_t)interval_ms * 1000u);
            continue;
        }

        uint32_t view_base = 0, caution_base = 0;
        int map_count = load_maps(pid, maps, &view_base, &caution_base);
        if (!map_count || !view_base) {
            printf("VIEW_WATCH_WAIT cycle=%d maps=%d view_base=%08x "
                   "caution_base=%08x\n",
                   cycle, map_count, view_base, caution_base);
            close(fd);
                usleep((useconds_t)interval_ms * 1000u);
            continue;
        }

        struct target targets[] = {
            {view_base + 0x008e1458u, "ViewGlobalMenu_A", 0},
            {view_base + 0x008e15bcu, "ViewGlobalMenu_B", 0},
            {view_base + 0x008e2270u, "ViewSettingMenu_A", 0},
            {view_base + 0x008e23f0u, "ViewSettingMenu_B", 0},
            {view_base + 0x009391d0u, "PAS_MenuListTab", 0},
            {view_base + 0x00932a70u, "PAS_MenuTab", 0},
            {view_base + 0x0092ccf0u, "PAS_MyMenuListTab", 0},
            {view_base + 0x0093bef0u, "PAS_MenuTable", 0},
            {view_base + 0x00934060u, "PAS_MenuTableIcon", 0},
            {view_base + 0x008e0ff8u, "MenuLayout", 0},
            {caution_base + 0x00ab9400u, "CmnViewSettingNode", 0},
        };
        printf("VIEW_WATCH_CYCLE cycle=%d pid=%d view_base=%08x maps=%d\n",
               cycle, pid, view_base, map_count);
        for (int i = 0; i < map_count; ++i)
            scan_map(fd, &maps[i], targets,
                     sizeof(targets) / sizeof(targets[0]));
        for (int i = 0; i < map_count; ++i)
            scan_view_objects(fd, &maps[i], view_base, seen, &seen_count);
        for (int i = 0; i < map_count; ++i) {
            const struct map_range *map = &maps[i];
            int heap_like = map->path[0] == 0 ||
                            strstr(map->path, "[heap]") ||
                            strstr(map->path, "[anon") ||
                            strstr(map->path, "/dev/ashmem") ||
                            strstr(map->path, "memfd:");
            if (!map->writable || !heap_like || map->end <= map->start)
                continue;
            uint8_t buffer[65536];
            uint32_t cursor = (map->start + 3u) & ~3u;
            while (cursor + sizeof(uint32_t) <= map->end) {
                size_t request = map->end - cursor;
                if (request > sizeof(buffer)) request = sizeof(buffer);
                ssize_t n = pread(fd, buffer, request, (off_t)cursor);
                if (n < (ssize_t)sizeof(uint32_t)) break;
                for (ssize_t at = 0;
                     at + (ssize_t)sizeof(uint32_t) <= n; at += 4) {
                    uint32_t vptr;
                    memcpy(&vptr, buffer + at, sizeof(vptr));
                    uint32_t object = 0;
                    if (vptr == view_base + VIEW_BASE_MENU_PRIMARY_RVA)
                        object = cursor + (uint32_t)at;
                    else if (vptr == view_base + VIEW_BASE_MENU_SECONDARY_RVA)
                        object = cursor + (uint32_t)at - 0x28u;
                    if (object && object >= map->start) {
                        unsigned duplicate = 0;
                        for (unsigned k = 0; k < seen_menu_count; ++k) {
                            if (seen_menu_objects[k] == object) {
                                duplicate = 1;
                                break;
                            }
                        }
                        if (!duplicate && seen_menu_count <
                                          sizeof(seen_menu_objects) /
                                          sizeof(seen_menu_objects[0])) {
                            seen_menu_objects[seen_menu_count++] = object;
                            dump_named_object(fd, maps, map_count, object,
                                              VIEW_BASE_MENU_OBJECT_SIZE,
                                              view_base, "ViewBaseMenu");
                        }
                    }

                    object = 0;
                    if (vptr == view_base + VIEW_GLOBAL_MENU_PRIMARY_RVA)
                        object = cursor + (uint32_t)at;
                    else if (vptr == view_base + VIEW_GLOBAL_MENU_SECONDARY_RVA)
                        object = cursor + (uint32_t)at - 0x28u;
                    if (object && object >= map->start) {
                        unsigned duplicate = 0;
                        for (unsigned k = 0; k < seen_global_count; ++k) {
                            if (seen_global_menus[k] == object) {
                                duplicate = 1;
                                break;
                            }
                        }
                        if (!duplicate && seen_global_count <
                                          sizeof(seen_global_menus) /
                                          sizeof(seen_global_menus[0])) {
                            seen_global_menus[seen_global_count++] = object;
                            dump_named_object(fd, maps, map_count, object,
                                              VIEW_GLOBAL_MENU_OBJECT_SIZE,
                                              view_base, "ViewGlobalMenu");
                        }
                    }

                    if (vptr == view_base + MENU_LAYOUT_VTABLE_RVA) {
                        object = cursor + (uint32_t)at;
                        unsigned duplicate = 0;
                        for (unsigned k = 0; k < seen_layout_count; ++k) {
                            if (seen_menu_layouts[k] == object) {
                                duplicate = 1;
                                break;
                            }
                        }
                        if (!duplicate && seen_layout_count <
                                          sizeof(seen_menu_layouts) /
                                          sizeof(seen_menu_layouts[0])) {
                            seen_menu_layouts[seen_layout_count++] = object;
                            dump_named_object(fd, maps, map_count, object,
                                              MENU_LAYOUT_DUMP_SIZE, view_base,
                                              "MenuLayout");
                        }
                    }
                }
                cursor += (uint32_t)n & ~3u;
            }
        }
        if (seen_global_count)
            for (int i = 0; i < map_count; ++i)
                scan_button_objects(fd, &maps[i], view_base, seen_buttons,
                                    &seen_button_count);
        for (unsigned i = 0; i < sizeof(targets) / sizeof(targets[0]); ++i)
            if (targets[i].hits)
                printf("COUNT %-20s %u\n", targets[i].name, targets[i].hits);
        printf("VIEW_WATCH_CYCLE_END cycle=%d vobj_unique=%u\n",
               cycle, seen_count);
        if (seen_global_count &&
            dump_global_controller(fd, maps, map_count,
                                   seen_global_menus[0], view_base)) {
            printf("FOCUS_CAPTURE_OK cycle=%d global=%08x buttons=%u\n",
                   cycle, seen_global_menus[0], seen_button_count);
            close(fd);
            break;
        }
        close(fd);
        if (cycle + 1 < duration)
            usleep((useconds_t)interval_ms * 1000u);
    }
    printf("VIEW_WATCH_END menu_objects=%u global_menus=%u menu_layouts=%u\n",
           seen_menu_count, seen_global_count, seen_layout_count);
    return 0;
}
