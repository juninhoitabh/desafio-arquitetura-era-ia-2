# 0001. Guardar resposta por empresa e versão do índice, e nunca a pessoal

- Status: aceita
- Data: 2026-12-30
- Nível: solução

## Contexto

No [INC-01](../incidents/INC-01.md), a chave do cache exato era só a pergunta e a busca do semântico não filtrava nada: o Bruno, da Boreal, recebeu o vale-refeição da Estrela com `origin: semantic_cache`. No [INC-02](../incidents/INC-02.md), o Carlos recebeu os 18 dias de férias da Ana, e a Ana continuou recebendo 18 depois que o RH corrigiu o saldo.

São dois problemas diferentes. A resposta sobre política depende da pergunta, da empresa e dos documentos dela. A resposta pessoal depende também do colaborador e do estado do sistema de RH naquele instante, que muda sem avisar a aplicação.

## Opções consideradas

1. Desligar os caches. Resolve os dois incidentes e devolve o custo que eles evitam; o enunciado também proíbe.
2. Pôr empresa e colaborador na chave de tudo. Resolve a troca entre pessoas, mantém o saldo desatualizado e impede que dois colegas compartilhem a mesma política.
3. Empresa e versão do índice na chave, e pergunta pessoal fora dos caches.

## Decisão

Opção 3. As duas tabelas têm `tenant_id` e `index_version`, e as duas buscas filtram por ambos. No semântico, o filtro vem antes da escolha do vizinho mais próximo, então a pergunta parecida de outra empresa nem é candidata.

Quando `hr.is_personal` reconhece a pergunta como pessoal, `main.ask` não lê nem grava cache. A decisão é tomada uma vez, antes da busca, e vale para as duas pontas.

## Consequências

- Colegas da mesma empresa continuam compartilhando respostas de política, sem chamada ao provider.
- Toda pergunta com "eu", "meu" ou "minha" chama o modelo, mesmo quando é sobre política ("como peço as minhas férias?"). É o custo aceito para nunca servir dado de outra pessoa.
- A detecção é por palavras-chave e continua como estava. Uma pergunta pessoal que ela não reconheça não recebe dado do `hr-fake`, então o cache não guarda dado pessoal nesse caso.
- Data e hora não fazem parte da chave. Com um modelo que calcule prazos a partir do dia, uma resposta guardada pode envelhecer; se isso passar a acontecer, a pergunta que depende do dia precisa de validade própria.

## Evidência

- Itens `inc01-exato-boreal-depois-da-estrela`, `inc01-semantico-boreal-depois-da-estrela` e `inc01-estrela-depois-da-boreal`.
- Itens `inc02-saldo-de-cada-colaborador`, `inc02-pergunta-parecida-de-outro-colaborador` e `inc02-saldo-corrigido-no-rh`.
- `cache-reaproveita-na-mesma-empresa` prova o reaproveitamento: `exact_cache` e `semantic_cache` para o Carlos, com zero chamadas `answer` em `/admin/calls`.
- No trace de uma pergunta pessoal, `cache.lookup` tem `app.cache.result=bypass`.
