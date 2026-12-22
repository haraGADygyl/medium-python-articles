# Reads address 0: the grader must record a crash (killed by SIGSEGV), not a plain failure.
    .text
    .globl _start
_start:
    xor %eax, %eax
    mov (%rax), %rax

    .section .note.GNU-stack,"",@progbits
