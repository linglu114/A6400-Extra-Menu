/* Write a bounded byte sequence into a guest PID for disposable QEMU tests. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 5) {
        fprintf(stderr, "usage: %s PID HEX_ADDRESS HEX_BYTES LABEL\n", argv[0]);
        return 2;
    }

    char *address_end = NULL;
    unsigned long address = strtoul(argv[2], &address_end, 0);
    if (!address_end || *address_end) {
        fprintf(stderr, "invalid address: %s\n", argv[2]);
        return 2;
    }

    const char *hex = argv[3];
    size_t hex_length = strlen(hex);
    if (!hex_length || (hex_length & 1u) || hex_length > 128u) {
        fprintf(stderr, "invalid hex byte sequence\n");
        return 2;
    }

    unsigned char data[64];
    size_t length = hex_length / 2u;
    for (size_t index = 0; index < length; ++index) {
        char pair[3] = {hex[index * 2u], hex[index * 2u + 1u], '\0'};
        char *pair_end = NULL;
        unsigned long value = strtoul(pair, &pair_end, 16);
        if (!pair_end || *pair_end || value > 0xffu) {
            fprintf(stderr, "invalid hex byte at index %zu\n", index);
            return 2;
        }
        data[index] = (unsigned char)value;
    }

    char path[64];
    snprintf(path, sizeof(path), "/proc/%s/mem", argv[1]);
    int fd = open(path, O_RDWR);
    if (fd < 0) {
        fprintf(stderr, "open %s: %s\n", path, strerror(errno));
        return 1;
    }

    ssize_t written = pwrite(fd, data, length, (off_t)address);
    if (written != (ssize_t)length) {
        fprintf(stderr, "pwrite %s: %s\n", argv[2],
                written < 0 ? strerror(errno) : "short write");
        close(fd);
        return 1;
    }
    close(fd);
    printf("POKE %s 0x%08lx %s %zu\n", argv[4], address, argv[3], length);
    return 0;
}
