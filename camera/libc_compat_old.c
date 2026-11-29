/* Compatibility for building freestanding camera tools with a modern host
 * cross-glibc. The target exports the classic strtol family, not the C23
 * __isoc23_* redirects introduced by newer headers. */

#include <stddef.h>
#include <stdarg.h>

extern long camera_strtol(const char *, char **, int) __asm__("strtol");
extern long long camera_strtoll(const char *, char **, int) __asm__("strtoll");
extern unsigned long camera_strtoul(const char *, char **, int) __asm__("strtoul");
extern unsigned long long camera_strtoull(const char *, char **, int)
    __asm__("strtoull");
extern int camera_vsscanf(const char *, const char *, va_list) __asm__("vsscanf");
extern int camera_fcntl(int, int, ...) __asm__("fcntl");

long __isoc23_strtol(const char *text, char **end, int base) {
    return camera_strtol(text, end, base);
}

long long __isoc23_strtoll(const char *text, char **end, int base) {
    return camera_strtoll(text, end, base);
}

unsigned long __isoc23_strtoul(const char *text, char **end, int base) {
    return camera_strtoul(text, end, base);
}

unsigned long long __isoc23_strtoull(const char *text, char **end, int base) {
    return camera_strtoull(text, end, base);
}

int __isoc23_sscanf(const char *text, const char *format, ...) {
    va_list args;
    va_start(args, format);
    int result = camera_vsscanf(text, format, args);
    va_end(args);
    return result;
}

int __fcntl_time64(int fd, int command, ...) {
    va_list args;
    va_start(args, command);
    void *argument = va_arg(args, void *);
    va_end(args);
    return camera_fcntl(fd, command, argument);
}
