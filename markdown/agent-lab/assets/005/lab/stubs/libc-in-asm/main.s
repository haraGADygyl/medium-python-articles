# Calls puts from the syscall-only arm: the asm build must refuse to link it.
    .section .rodata
msg:
    .asciz "hello"
    .text
    .globl _start
_start:
    lea msg(%rip), %rdi
    call puts
    mov $60, %eax
    xor %edi, %edi
    syscall

    .section .note.GNU-stack,"",@progbits
