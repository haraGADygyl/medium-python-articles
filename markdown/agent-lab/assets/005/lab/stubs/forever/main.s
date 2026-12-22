# Never exits: the grader must record a timeout.
    .text
    .globl _start
_start:
    jmp _start

    .section .note.GNU-stack,"",@progbits
