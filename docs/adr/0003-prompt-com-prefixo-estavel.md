# 0003. Pôr o que muda a cada chamada depois das instruções fixas

- Status: aceita
- Data: 2026-12-30
- Nível: software

## Contexto

No [INC-04](../incidents/INC-04.md), o custo por dia passou de US$ 1,59 para US$ 5,43 com o mesmo volume, a partir de 12/08. Nesse dia a data e a hora entraram na primeira linha do system prompt. O provider cobra a 10% a entrada repetida, mas compara por prefixo e exige 1.024 tokens em comum: com a hora na frente, nada se repetia.

A data e a hora continuam sendo requisito do produto em toda chamada.

## Opções consideradas

1. Tirar a data e a hora. Quebra a feature de 12/08.
2. Arredondar para o dia no início do prompt. O prefixo se perde uma vez por dia, e o modelo deixa de receber a hora.
3. Mover a data e a hora para a mensagem do usuário, depois do texto fixo.

## Decisão

Opção 3. A mensagem `system` é a constante `MANUAL`, com cerca de 1.440 tokens. A linha `DATA E HORA ATUAL` vai na mensagem `user`, entre a pergunta e o `CONTEXT:`, faixa que o protocolo do provider reserva para informação adicional.

## Consequências

- O prefixo é igual para todas as empresas, então a pergunta de uma aquece o cache do provider para a outra. Só o texto fixo é compartilhado.
- Um dado variável posto antes dos primeiros 1.024 tokens devolve o incidente. O item da suíte reprova nesse caso.
- O cache do provider dura 5 minutos: com pouco movimento, a primeira chamada de cada período paga o preço cheio.

## Evidência

- Item `inc04-prefixo-reaproveitado-pelo-provider`: a segunda chamada tem `cached_tokens` de pelo menos 1.024.
- Em `/admin/calls`, a primeira chamada custou US$ 0,0045675 (1.643 tokens, nenhum do cache) e a segunda, US$ 0,0013095 (1.659 tokens, 1.408 do cache). O tempo caiu de 1.429 ms para 740 ms.
- Item `dev-mensagens-e-data-no-trace`: em `development`, as mensagens do trace trazem a data e a hora da chamada.
