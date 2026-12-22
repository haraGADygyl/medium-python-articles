# {binary}: x86-64 Linux, GNU assembler (AT&T syntax), linked with the C library.
    .section .rodata
msg:
    .asciz "not implemented yet\n"

    .text
    .globl main
main:
    push %rbx                 # keeps the stack 16-byte aligned for calls
    lea msg(%rip), %rdi
    mov stderr(%rip), %rsi
    call fputs
    mov $1, %eax
    pop %rbx
    ret

    .section .note.GNU-stack,"",@progbits
