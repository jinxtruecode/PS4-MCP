/* crt: _start precisa ficar no INICIO do segmento .text (o payloader do
 * GoldHEN salta para o inicio da secao, nao para o e_entry). A secao
 * .text.startup garante essa posicao no linker script padrao. */
.section .text.startup,"ax"
.globl _start
_start:
    jmp main

.section .note.GNU-stack,"",@progbits
