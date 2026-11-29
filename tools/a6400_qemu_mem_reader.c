/* Read bounded virtual-memory windows from a guest PID for QEMU diagnostics. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr,
                "usage: %s PID HEX_ADDRESS [HEX_ADDRESS ...]\n"
                "       %s PID --dump HEX_ADDRESS BYTE_COUNT\n"
                "       %s PID --find START LENGTH VALUE\n",
                argv[0], argv[0], argv[0]);
        return 2;
    }

    char path[64];
    snprintf(path, sizeof(path), "/proc/%s/mem", argv[1]);
    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        fprintf(stderr, "open %s: %s\n", path, strerror(errno));
        return 1;
    }

    if (argc == 5 && strcmp(argv[2], "--dump") == 0) {
        char *address_end = NULL, *length_end = NULL;
        unsigned long address = strtoul(argv[3], &address_end, 0);
        unsigned long length = strtoul(argv[4], &length_end, 0);
        if (!address_end || *address_end || !length_end || *length_end ||
            !length || length > 4096u) {
            fprintf(stderr, "invalid --dump arguments\n");
            close(fd);
            return 2;
        }
        unsigned char data[4096];
        ssize_t count = pread(fd, data, length, (off_t)address);
        if (count < 0) {
            fprintf(stderr, "%s: %s\n", argv[3], strerror(errno));
            close(fd);
            return 1;
        }
        for (ssize_t offset = 0; offset < count; ++offset) {
            if ((offset & 15u) == 0u)
                printf("%08lx:", address + (unsigned long)offset);
            printf(" %02x", data[offset]);
            if ((offset & 15u) == 15u || offset + 1 == count)
                putchar('\n');
        }
        close(fd);
        return 0;
    }

    if (argc == 6 && strcmp(argv[2], "--find") == 0) {
        char *start_end = NULL, *length_end = NULL, *value_end = NULL;
        unsigned long start = strtoul(argv[3], &start_end, 0);
        unsigned long length = strtoul(argv[4], &length_end, 0);
        unsigned long value = strtoul(argv[5], &value_end, 0);
        if (!start_end || *start_end || !length_end || *length_end ||
            !value_end || *value_end || !length || length > 16u * 1024u * 1024u) {
            fprintf(stderr, "invalid --find arguments\n");
            close(fd);
            return 2;
        }
        unsigned char buffer[16384];
        unsigned long found = 0;
        for (unsigned long offset = 0; offset < length;) {
            size_t request = length - offset;
            if (request > sizeof(buffer))
                request = sizeof(buffer);
            ssize_t count = pread(fd, buffer, request, (off_t)(start + offset));
            if (count <= 0)
                break;
            for (ssize_t at = 0; at + 4 <= count; at += 4) {
                unsigned word = (unsigned)buffer[at] |
                                (unsigned)buffer[at + 1] << 8 |
                                (unsigned)buffer[at + 2] << 16 |
                                (unsigned)buffer[at + 3] << 24;
                if (word == value) {
                    printf("FOUND 0x%08lx\n", start + offset + (unsigned long)at);
                    ++found;
                }
            }
            offset += (unsigned long)count;
        }
        printf("MATCHES %lu\n", found);
        close(fd);
        return 0;
    }

    for (int index = 2; index < argc; ++index) {
        char *end = NULL;
        errno = 0;
        unsigned long address = strtoul(argv[index], &end, 0);
        if (errno || !end || *end) {
            fprintf(stderr, "invalid address: %s\n", argv[index]);
            close(fd);
            return 2;
        }
        unsigned char data[16];
        ssize_t count = pread(fd, data, sizeof(data), (off_t)address);
        if (count < 0) {
            fprintf(stderr, "%s: %s\n", argv[index], strerror(errno));
            close(fd);
            return 1;
        }
        printf("%s:", argv[index]);
        for (ssize_t offset = 0; offset < count; ++offset)
            printf(" %02x", data[offset]);
        putchar('\n');
    }
    close(fd);
    return 0;
}
