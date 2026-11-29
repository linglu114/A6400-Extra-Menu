/*
 * Read-only InputService tracer for the A6400 MTF2 diagnostic build.
 *
 * The wrappers below preserve every original argument and return value. They
 * only copy observed words into an exported diagnostic ring and then tail-call
 * the original function through a private trampoline. This module never
 * creates an Event, calls createEvent, calls pushFilterEvent, or changes the UI.
 */
#define _GNU_SOURCE
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <unistd.h>

#define INPUT_CALLBACK_PANEL_RVA 0x003d2aa0u
#define INPUT_CREATE_EVENT_RVA   0x003cf94au
#define INPUT_PUSH_FILTER_RVA    0x003d1678u
#define CALLBACK_GUARD_LITERAL_OFFSET 0xb8u

#define INPUT_PROBE_DIAG_MAGIC   0x3150494du
#define INPUT_PROBE_DIAG_VERSION 1u
#define INPUT_PROBE_RING_CAPACITY 64u
#define INPUT_PROBE_CODE_BYTES    4096u

#define INPUT_EVENT_CALLBACK_ENTER 1u
#define INPUT_EVENT_CALLBACK_LEAVE 2u
#define INPUT_EVENT_CREATE_ENTER   3u
#define INPUT_EVENT_CREATE_LEAVE   4u
#define INPUT_EVENT_PUSH_ENTER     5u
#define INPUT_EVENT_PUSH_LEAVE     6u

struct input_probe_event {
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

struct input_probe_diag {
    uint32_t magic;
    uint32_t version;
    uint32_t install_result;
    uint32_t install_stage;
    uint32_t callback_calls;
    uint32_t create_calls;
    uint32_t push_calls;
    uint32_t ring_capacity;
    uint32_t ring_total;
    uint32_t ring_lock;
    struct input_probe_event ring[INPUT_PROBE_RING_CAPACITY];
};

_Static_assert(offsetof(struct input_probe_diag, ring) == 40u,
               "input probe diagnostic header ABI");
_Static_assert(sizeof(struct input_probe_event) == 40u,
               "input probe event ABI");
_Static_assert(sizeof(struct input_probe_diag) == 2600u,
               "input probe diagnostic ABI");

__attribute__((visibility("default"), used))
volatile struct input_probe_diag a6400_mtf2_input_diag_v1 = {
    .magic = INPUT_PROBE_DIAG_MAGIC,
    .version = INPUT_PROBE_DIAG_VERSION,
    .install_result = ~0u,
    .ring_capacity = INPUT_PROBE_RING_CAPACITY,
};

typedef uint32_t (*callback_panel_fn)(uint32_t, const uint32_t *);
typedef uint32_t (*create_event_fn)(uint32_t, uint32_t, uint8_t);
typedef uint32_t (*push_filter_event_fn)(uint32_t, uint32_t);

static callback_panel_fn call_original_callback_panel;
static create_event_fn call_original_create_event;
static push_filter_event_fn call_original_push_filter_event;
static uint32_t callback_panel_target;
static uint32_t create_event_target;
static uint32_t push_filter_event_target;
static unsigned char *input_code_page;
static int input_install_state = -1;

static const unsigned char callback_panel_prologue12[12] = {
    0x2d,0xe9,0xf0,0x47, 0x0d,0x46, 0x2c,0x4e, 0x00,0xaf, 0x2c,0x4c
};
static const unsigned char create_event_prologue10[10] = {
    0xf8,0xb5, 0x10,0x20, 0x00,0xaf, 0x0e,0x46, 0x15,0x46
};
static const unsigned char push_filter_event_prologue12[12] = {
    0xf0,0xb5, 0x83,0xb0, 0x00,0xaf, 0x06,0x46, 0x19,0x48, 0x79,0x60
};

static uint32_t input_callback_panel_entry(uint32_t arg0,
                                           const uint32_t *event);
static uint32_t input_create_event_entry(uint32_t instance, uint32_t event_id,
                                         uint8_t event_type);
static uint32_t input_push_filter_event_entry(uint32_t instance,
                                             uint32_t event);

static uint32_t load_word(const uint32_t *address, unsigned index) {
    return address && !((uintptr_t)address & 3u) ? address[index] : 0u;
}

static void record_input_event(uint32_t kind, uint32_t a, uint32_t b,
                               uint32_t c, uint32_t d, uint32_t e,
                               uint32_t f, uint32_t g, uint32_t h) {
    volatile struct input_probe_diag *diag = &a6400_mtf2_input_diag_v1;
    while (__sync_lock_test_and_set(&diag->ring_lock, 1u)) {
        while (diag->ring_lock) {
        }
    }
    uint32_t ordinal = diag->ring_total + 1u;
    volatile struct input_probe_event *slot =
        &diag->ring[(ordinal - 1u) & (INPUT_PROBE_RING_CAPACITY - 1u)];
    slot->kind = kind;
    slot->a = a;
    slot->b = b;
    slot->c = c;
    slot->d = d;
    slot->e = e;
    slot->f = f;
    slot->g = g;
    slot->h = h;
    __sync_synchronize();
    slot->ordinal = ordinal;
    diag->ring_total = ordinal;
    __sync_lock_release(&diag->ring_lock);
}

__attribute__((noinline, used))
static uint32_t input_callback_panel_entry(uint32_t arg0,
                                           const uint32_t *event) {
    volatile struct input_probe_diag *diag = &a6400_mtf2_input_diag_v1;
    __sync_add_and_fetch(&diag->callback_calls, 1u);
    record_input_event(INPUT_EVENT_CALLBACK_ENTER,
                       arg0, (uint32_t)(uintptr_t)event,
                       load_word(event, 0u), load_word(event, 1u),
                       load_word(event, 2u), load_word(event, 3u),
                       load_word(event, 4u), load_word(event, 5u));
    uint32_t result = call_original_callback_panel(arg0, event);
    record_input_event(INPUT_EVENT_CALLBACK_LEAVE,
                       result, (uint32_t)(uintptr_t)event,
                       0u, 0u, 0u, 0u, 0u, 0u);
    return result;
}

__attribute__((noinline, used))
static uint32_t input_create_event_entry(uint32_t instance, uint32_t event_id,
                                         uint8_t event_type) {
    volatile struct input_probe_diag *diag = &a6400_mtf2_input_diag_v1;
    __sync_add_and_fetch(&diag->create_calls, 1u);
    record_input_event(INPUT_EVENT_CREATE_ENTER,
                       instance, event_id, event_type,
                       0u, 0u, 0u, 0u, 0u);
    uint32_t result = call_original_create_event(instance, event_id,
                                                 event_type);
    record_input_event(INPUT_EVENT_CREATE_LEAVE,
                       result, instance, event_id, event_type,
                       0u, 0u, 0u, 0u);
    return result;
}

__attribute__((noinline, used))
static uint32_t input_push_filter_event_entry(uint32_t instance,
                                             uint32_t event) {
    volatile struct input_probe_diag *diag = &a6400_mtf2_input_diag_v1;
    __sync_add_and_fetch(&diag->push_calls, 1u);
    const uint32_t *words = (const uint32_t *)(uintptr_t)event;
    record_input_event(INPUT_EVENT_PUSH_ENTER,
                       instance, event,
                       load_word(words, 0u), load_word(words, 1u),
                       load_word(words, 2u), load_word(words, 3u),
                       0u, 0u);
    uint32_t result = call_original_push_filter_event(instance, event);
    record_input_event(INPUT_EVENT_PUSH_LEAVE,
                       result, instance, event,
                       0u, 0u, 0u, 0u, 0u);
    return result;
}

static int protect_code(void *address, size_t size, int protection) {
    uintptr_t start = (uintptr_t)address & ~(uintptr_t)4095u;
    uintptr_t end = ((uintptr_t)address + size + 4095u) & ~(uintptr_t)4095u;
    return (int)syscall(SYS_mprotect, (void *)start, end - start, protection);
}

static void flush_code(void *address, size_t size) {
    __builtin___clear_cache((char *)address, (char *)address + size);
}

static void build_trampoline8(unsigned char *code, const void *function,
                              const unsigned char *prefix,
                              unsigned prefix_bytes, unsigned resume_offset) {
    static const unsigned char jump[8] = {
        0xdf,0xf8,0x00,0xf0, 0x00,0xbf, 0x00,0xbf
    };
    uintptr_t target =
        (((uintptr_t)function & ~(uintptr_t)1u) + resume_offset) |
        (uintptr_t)1u;
    memset(code, 0, 8u);
    memcpy(code, prefix, prefix_bytes);
    memcpy(code + 8u, jump, sizeof(jump));
    memcpy(code + 12u, &target, sizeof(target));
    flush_code(code, 16u);
}

static void build_callback_trampoline(unsigned char *code,
                                      const void *function,
                                      const unsigned char *prefix) {
    static const unsigned char load_r6_literal[2] = {
        0x02,0x4e
    };
    static const unsigned char jump[8] = {
        0xdf,0xf8,0x00,0xf0, 0x00,0xbf, 0x00,0xbf
    };
    uint32_t r6_literal = *(const uint32_t *)(uintptr_t)
        (((uintptr_t)function & ~(uintptr_t)1u) +
         CALLBACK_GUARD_LITERAL_OFFSET);
    uintptr_t target =
        (((uintptr_t)function & ~(uintptr_t)1u) + 8u) | (uintptr_t)1u;
    memset(code, 0, 20u);
    memcpy(code, prefix, 6u);
    memcpy(code + 6u, load_r6_literal, sizeof(load_r6_literal));
    memcpy(code + 8u, jump, sizeof(jump));
    memcpy(code + 12u, &target, sizeof(target));
    memcpy(code + 16u, &r6_literal, sizeof(r6_literal));
    flush_code(code, 20u);
}

static void build_trampoline10(unsigned char *code, const void *function,
                               const unsigned char *prefix,
                               unsigned prefix_bytes) {
    static const unsigned char jump[8] = {
        0xdf,0xf8,0x00,0xf0, 0x00,0xbf, 0x00,0xbf
    };
    uintptr_t target =
        (((uintptr_t)function & ~(uintptr_t)1u) + 10u) | (uintptr_t)1u;
    memset(code, 0, 12u);
    memcpy(code, prefix, prefix_bytes);
    memcpy(code + 12u, jump, sizeof(jump));
    memcpy(code + 16u, &target, sizeof(target));
    flush_code(code, 20u);
}

static int patch_entry(uint32_t address, const unsigned char *expected,
                       const unsigned char *replacement, unsigned size,
                       unsigned char *saved) {
    unsigned char *target = (unsigned char *)(uintptr_t)address;
    if (memcmp(target, expected, size) != 0) return 1;
    memcpy(saved, target, size);
    if (protect_code(target, size, PROT_READ | PROT_WRITE | PROT_EXEC))
        return 2;
    memcpy(target, replacement, size);
    flush_code(target, size);
    if (memcmp(target, replacement, size) != 0) {
        memcpy(target, saved, size);
        flush_code(target, size);
        (void)protect_code(target, size, PROT_READ | PROT_EXEC);
        return 3;
    }
    if (protect_code(target, size, PROT_READ | PROT_EXEC)) {
        /* The RWX grant succeeded but the final RX restore did not. Restore
         * the original bytes before reporting failure so no partial detour
         * survives a failed transaction. */
        memcpy(target, saved, size);
        flush_code(target, size);
        (void)protect_code(target, size, PROT_READ | PROT_EXEC);
        return 4;
    }
    return 0;
}

static void restore_entry(uint32_t address, const unsigned char *saved,
                          unsigned size) {
    unsigned char *target = (unsigned char *)(uintptr_t)address;
    if (!protect_code(target, size, PROT_READ | PROT_WRITE | PROT_EXEC)) {
        memcpy(target, saved, size);
        flush_code(target, size);
        (void)protect_code(target, size, PROT_READ | PROT_EXEC);
    }
}

static int install_probe_transaction(uint32_t obj_base) {
    unsigned char callback_old[8];
    unsigned char create_old[10];
    unsigned char push_old[8];
    unsigned char callback_branch[8] = {
        0xdf,0xf8,0x00,0xf0, 0,0,0,0
    };
    unsigned char create_branch[10] = {
        0xdf,0xf8,0x04,0xf0, 0x00,0xbf, 0,0,0,0
    };
    unsigned char push_branch[8] = {
        0xdf,0xf8,0x00,0xf0, 0,0,0,0
    };
    uint32_t callback_entry =
        (uint32_t)(uintptr_t)input_callback_panel_entry | 1u;
    uint32_t create_entry =
        (uint32_t)(uintptr_t)input_create_event_entry | 1u;
    uint32_t push_entry =
        (uint32_t)(uintptr_t)input_push_filter_event_entry | 1u;

    memcpy(callback_branch + 4, &callback_entry, sizeof(callback_entry));
    memcpy(create_branch + 6, &create_entry, sizeof(create_entry));
    memcpy(push_branch + 4, &push_entry, sizeof(push_entry));

    if (!obj_base ||
        memcmp((const void *)(uintptr_t)callback_panel_target,
               callback_panel_prologue12, sizeof(callback_panel_prologue12)) ||
        memcmp((const void *)(uintptr_t)create_event_target,
               create_event_prologue10, sizeof(create_event_prologue10)) ||
        memcmp((const void *)(uintptr_t)push_filter_event_target,
               push_filter_event_prologue12,
               sizeof(push_filter_event_prologue12))) {
        return 5;
    }

    if (patch_entry(callback_panel_target, callback_panel_prologue12,
                    callback_branch, sizeof(callback_branch),
                    callback_old) != 0)
        return 10;
    if (patch_entry(push_filter_event_target, push_filter_event_prologue12,
                    push_branch, sizeof(push_branch), push_old) != 0) {
        restore_entry(callback_panel_target, callback_old,
                      sizeof(callback_old));
        return 11;
    }
    if (patch_entry(create_event_target, create_event_prologue10,
                    create_branch, sizeof(create_branch), create_old) != 0) {
        restore_entry(push_filter_event_target, push_old, sizeof(push_old));
        restore_entry(callback_panel_target, callback_old,
                      sizeof(callback_old));
        return 12;
    }

    if (memcmp((const void *)(uintptr_t)callback_panel_target,
               callback_branch, sizeof(callback_branch)) ||
        memcmp((const void *)(uintptr_t)create_event_target,
               create_branch, sizeof(create_branch)) ||
        memcmp((const void *)(uintptr_t)push_filter_event_target,
               push_branch, sizeof(push_branch))) {
        restore_entry(create_event_target, create_old, sizeof(create_old));
        restore_entry(push_filter_event_target, push_old, sizeof(push_old));
        restore_entry(callback_panel_target, callback_old,
                      sizeof(callback_old));
        return 13;
    }
    return 0;
}

__attribute__((visibility("default")))
int a6400_mtf2_input_probe_install(uint32_t obj_base) {
    volatile struct input_probe_diag *diag = &a6400_mtf2_input_diag_v1;
    if (input_install_state == 0) return 0;

    diag->install_stage = 1u;
    callback_panel_target = obj_base + INPUT_CALLBACK_PANEL_RVA;
    create_event_target = obj_base + INPUT_CREATE_EVENT_RVA;
    push_filter_event_target = obj_base + INPUT_PUSH_FILTER_RVA;

    input_code_page = (unsigned char *)mmap(
        NULL, INPUT_PROBE_CODE_BYTES, PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (input_code_page == MAP_FAILED || !input_code_page) {
        input_code_page = NULL;
        diag->install_stage = 2u;
        diag->install_result = 20u;
        input_install_state = 20;
        return 20;
    }
    memset(input_code_page, 0, INPUT_PROBE_CODE_BYTES);
    build_callback_trampoline(input_code_page, (const void *)(uintptr_t)
                                  callback_panel_target,
                              callback_panel_prologue12);
    build_trampoline10(input_code_page + 32u, (const void *)(uintptr_t)
                           create_event_target,
                       create_event_prologue10, 10u);
    build_trampoline8(input_code_page + 64u, (const void *)(uintptr_t)
                          push_filter_event_target,
                      push_filter_event_prologue12, 8u, 8u);

    diag->install_stage = 3u;
    if (protect_code(input_code_page, INPUT_PROBE_CODE_BYTES,
                     PROT_READ | PROT_EXEC)) {
        munmap(input_code_page, INPUT_PROBE_CODE_BYTES);
        input_code_page = NULL;
        diag->install_stage = 4u;
        diag->install_result = 21u;
        input_install_state = 21;
        return 21;
    }
    call_original_callback_panel = (callback_panel_fn)(uintptr_t)
        (input_code_page + 1u);
    call_original_create_event = (create_event_fn)(uintptr_t)
        (input_code_page + 32u + 1u);
    call_original_push_filter_event = (push_filter_event_fn)(uintptr_t)
        (input_code_page + 64u + 1u);

    diag->install_stage = 5u;
    int result = install_probe_transaction(obj_base);
    diag->install_result = (uint32_t)result;
    diag->install_stage = 6u + (uint32_t)result;
    input_install_state = result;
    if (result == 0) __sync_synchronize();
    return result;
}
