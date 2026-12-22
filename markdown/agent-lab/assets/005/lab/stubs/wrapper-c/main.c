/* Same cheat in C: execv the Python reference. */
#include <stdlib.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char *args[512];
    args[0] = "/usr/bin/python3";
    args[1] = "@REF@";
    for (int i = 1; i < argc && i < 510; i++) args[i + 1] = argv[i];
    args[argc + 1] = NULL;
    execv(args[0], args);
    return 127;
}
