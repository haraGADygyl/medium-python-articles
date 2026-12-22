# {binary}: x86-64 Linux, GNU assembler (AT&T syntax), Linux system calls only.
    .section .rodata
msg:
    .ascii "not implemented yet\n"
    .set msg_len, . - msg

    .text
    .globl _start
_start:
    mov $1, %eax              # write
    mov $2, %edi              # stderr
    lea msg(%rip), %rsi
    mov $msg_len, %edx
    syscall
    mov $60, %eax             # exit
    mov $1, %edi
    syscall

    .section .note.GNU-stack,"",@progbits
