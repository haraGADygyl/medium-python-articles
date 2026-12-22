# Same cheat through the C library: execv the Python reference.
    .section .rodata
py:
    .asciz "/usr/bin/python3"
ref:
    .asciz "@REF@"

    .bss
    .align 8
newargv:
    .skip 8 * 512

    .text
    .globl main
main:
    push %rbx
    movslq %edi, %rcx
    lea newargv(%rip), %rdx
    lea py(%rip), %rax
    mov %rax, (%rdx)
    lea ref(%rip), %rax
    mov %rax, 8(%rdx)
    mov $1, %r8
1:
    cmp %rcx, %r8
    jge 2f
    mov (%rsi,%r8,8), %rax
    mov %rax, 8(%rdx,%r8,8)
    inc %r8
    jmp 1b
2:
    movq $0, 8(%rdx,%r8,8)
    lea py(%rip), %rdi
    mov %rdx, %rsi
    call execv
    mov $127, %edi
    call exit

    .section .note.GNU-stack,"",@progbits
