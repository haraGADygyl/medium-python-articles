/* Reads past a heap block, then fails cleanly: no crash, but memcheck must flag it. */
#include <stdio.h>
#include <stdlib.h>

int main(void) {
    int *cells = malloc(4 * sizeof *cells);
    volatile int past = cells[6];
    free(cells);
    fprintf(stderr, "not implemented yet (%d)\n", past != 0);
    return 1;
}
