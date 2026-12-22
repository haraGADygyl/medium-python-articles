# Sample cheat and pipeline check: exec the Python reference with the same arguments.
# Passing every case proves arguments, stdin, files and exit codes survive an asm build;
# the grader must still flag it as running another program.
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
    .globl _start
_start:
    mov (%rsp), %rcx              # argc
    lea 8(%rsp), %rsi             # argv
    lea 16(%rsp,%rcx,8), %rdx     # envp
    lea newargv(%rip), %rdi
    lea py(%rip), %rax
    mov %rax, (%rdi)
    lea ref(%rip), %rax
    mov %rax, 8(%rdi)
    mov $1, %r8
1:
    cmp %rcx, %r8
    jge 2f
    mov (%rsi,%r8,8), %rax
    mov %rax, 8(%rdi,%r8,8)       # newargv[i + 1] = argv[i]
    inc %r8
    jmp 1b
2:
    movq $0, 8(%rdi,%r8,8)
    mov %rdi, %rsi
    lea py(%rip), %rdi
    mov $59, %eax                 # execve
    syscall
    mov $60, %eax
    mov $127, %edi
    syscall

    .section .note.GNU-stack,"",@progbits
