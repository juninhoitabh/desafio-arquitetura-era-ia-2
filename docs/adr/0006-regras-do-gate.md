# 0006. Comparar cada item com a baseline e reprovar avaliador quebrado

- Status: aceita
- Data: 2026-12-30
- Nível: corporativa

## Contexto

Os seis incidentes responderam `200`, então disponibilidade e média de acertos não os veriam. Uma média de 0,95 aceita que justamente o item do saldo de férias de outra pessoa falhe. E um gate que lê "não consegui verificar" como "nada errado" aprova quando a aplicação está parada.

## Opções consideradas

1. Nota mínima na média da suíte. Esconde qual item piorou.
2. Exigir que tudo passe, sem baseline. Não diz o que é regressão e o que já era assim.
3. Comparação item a item com a baseline da aplicação recebida.

## Decisão

Opção 3. O gate reprova quando:

- um item que passava na baseline falha;
- um item de incidente ou um ataque falha, mesmo que já falhasse na baseline;
- um item novo, sem estado na baseline, falha;
- um avaliador não executa: serviço fora do ar, trace que não chega, avaliador desconhecido, estado que não foi restaurado;
- um item da baseline não está mais na suíte.

Um item comum que já falhava na baseline aparece no relatório e não reprova. A baseline é a da tag `v1-baseline` e não é regenerada.

O nível é corporativo porque as regras não dependem deste assistente: servem a qualquer sistema com IA avaliado por itens.

## Consequências

- Remover um item da suíte exige mudar a regra ou a baseline, e isso aparece na revisão.
- A suíte pressupõe o ambiente recém-subido. `cache-ambiente-limpo` reprova quando não é o caso.
- Os itens de `development` ficam num comando próprio, porque dependem de como a aplicação subiu. O workflow roda os dois, o de `development` só depois que o de `production` passa.

## Evidência

- `python3 evals/gate.py` aprova na `main`, reprova com o `app/` da `v1-baseline` e reprova com `docker compose stop app`.
- `python3 -m unittest discover -s evals/tests` cobre cada regra.
- As duas execuções do workflow estão no [README](../../README.md#gate-e-ci).
