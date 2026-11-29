/* Standalone read-only MTF2 symbol/base probe for ILCE-6400 service shell.
 * It loads the same Sony libraries in a separate process and prints the
 * dlsym/dladdr results that the UI gate uses. It never modifies camera state.
 */
typedef unsigned int u32;

#define SYS_exit 1
#define SYS_write 4

#define RTLD_NOW 2
#define RTLD_GLOBAL 0x100
#define RTLD_DEFAULT ((void *)0)

struct dl_info {
    const char *dli_fname;
    void *dli_fbase;
    const char *dli_sname;
    void *dli_saddr;
};

extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern int dladdr(const void *, struct dl_info *);
extern char *dlerror(void);

static long sys_write(int fd, const void *buffer, unsigned length) {
    register long r0 __asm__("r0") = fd;
    register long r1 __asm__("r1") = (long)buffer;
    register long r2 __asm__("r2") = length;
    register long r7 __asm__("r7") = SYS_write;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r1), "r"(r2) : "memory", "cc");
    return r0;
}

static void sys_exit(int status) {
    register long r0 __asm__("r0") = status;
    register long r7 __asm__("r7") = SYS_exit;
    __asm__ volatile("svc 0" : : "r"(r0), "r"(r7) : "memory");
    for (;;) {}
}

static unsigned slen(const char *s) {
    unsigned n = 0;
    while (s[n]) ++n;
    return n;
}

static void out(const char *s) {
    sys_write(1, s, slen(s));
}

static void hex(u32 value) {
    char b[11];
    static const char d[] = "0123456789abcdef";
    b[0] = '0'; b[1] = 'x';
    for (unsigned i = 0; i < 8; ++i)
        b[2 + i] = d[(value >> (28u - i * 4u)) & 15u];
    b[10] = 0;
    out(b);
}

static void line(const char *name, u32 value) {
    out(name); out("="); hex(value); out("\n");
}

static void symbol(const char *library, const char *name) {
    void *handle = dlopen(library, RTLD_NOW | RTLD_GLOBAL);
    line("HANDLE", (u32)handle);
    if (!handle) {
        char *e = dlerror();
        out("DlopenError=");
        out(e ? e : "unknown");
        out("\n");
        return;
    }
    void *sym = dlsym(RTLD_DEFAULT, name);
    line("SYMBOL", (u32)sym);
    if (sym) {
        struct dl_info info = {0};
        int ok = dladdr(sym, &info);
        line("DLADDR", (u32)ok);
        line("BASE", (u32)info.dli_fbase);
    }
}

static void byte8(const char *name, u32 address) {
    const volatile unsigned char *p = (const volatile unsigned char *)address;
    out(name); out("=");
    for (unsigned i = 0; i < 8; ++i) {
        char b[3];
        static const char d[] = "0123456789abcdef";
        b[0] = d[p[i] >> 4u];
        b[1] = d[p[i] & 15u];
        b[2] = 0;
        out(b);
        if (i != 7) out(" ");
    }
    out("\n");
}

void _start(void) {
    out("A6400_MTF2_RUNTIME_PROBE_BEGIN\n");
    symbol("/usr/lib/libObj.so",
           "_ZN2ux6wgtlay14WidgetLayouter9getWidgetEjjjRNS0_9ErrorCodeE");
    void *lookup = dlsym(RTLD_DEFAULT,
        "_ZN2ux6wgtlay14WidgetLayouter9getWidgetEjjjRNS0_9ErrorCodeE");
    void *ishit = dlsym(RTLD_DEFAULT,
        "_ZN2ux6wgtsys6Widget5isHitERKNS_4core7Vector2E");
    symbol("/usr/lib/viewUnified2.so", "ViewSettingMenuToInstance");
    void *vsm = dlsym(RTLD_DEFAULT, "ViewSettingMenuToInstance");

    struct dl_info oi = {0}, vi = {0}, ci = {0};
    int ok_o = lookup ? dladdr(lookup, &oi) : 0;
    int ok_v = vsm ? dladdr(vsm, &vi) : 0;
    line("OBJ_OK", (u32)ok_o);
    line("OBJ_BASE", (u32)oi.dli_fbase);
    line("VIEW_OK", (u32)ok_v);
    line("VIEW_BASE", (u32)vi.dli_fbase);
    line("ISHIT", (u32)ishit);

    void *cc = dlopen("/usr/lib/CautionConfig.so", RTLD_NOW | RTLD_GLOBAL);
    line("CAUTION_HANDLE", (u32)cc);
    if (cc && oi.dli_fbase) {
        u32 obj = (u32)oi.dli_fbase;
        byte8("EV_CTOR", obj + 0x000fce20u);
        byte8("OP_NEW", obj + 0x000fd974u);
        byte8("EV_PUSH", obj + 0x00100d5cu);
        byte8("INH_MODE", obj + 0x0060688cu);
    }
    if (cc && vi.dli_fbase) {
        u32 view = (u32)vi.dli_fbase;
        byte8("APPLY_POP", view + 0x00212ca4u);
        byte8("MAIN_ST", view + 0x005aa534u);
        byte8("BINDING", view + 0x005ab430u);
        byte8("REFRESH", view + 0x005ac110u);
        byte8("POP_OPEN", view + 0x005afb60u);
        byte8("SET_POP_ROW", view + 0x005b0f10u);
    }
    if (cc) {
        struct dl_info info = {0};
        int ok16 = dladdr((void *)((u32)cc + 0x007c6c16u), &info);
        line("CAUTION_DLADDR16", (u32)ok16);
        line("CAUTION_BASE16", (u32)info.dli_fbase);
        info.dli_fbase = 0;
        int ok17 = dladdr((void *)((u32)cc + 0x007c6c17u), &info);
        line("CAUTION_DLADDR17", (u32)ok17);
        line("CAUTION_BASE17", (u32)info.dli_fbase);
    }
    out("A6400_MTF2_RUNTIME_PROBE_END\n");
    sys_exit(0);
}
