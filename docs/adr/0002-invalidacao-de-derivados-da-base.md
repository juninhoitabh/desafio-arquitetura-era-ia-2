# 0002. Derivar a versão do cache do próprio índice e mudar tudo numa transação

- Status: aceita
- Data: 2026-12-30
- Nível: solução

## Contexto

No [INC-03](../incidents/INC-03.md), o auxílio academia foi removido e continuou sendo oferecido por dois caminhos: os trechos ficaram no índice, porque a reindexação só percorria documentos existentes, e as respostas já dadas ficaram nos caches, que ninguém invalidava.

Apagar o cache depois de reindexar não basta. Uma pergunta que buscou os trechos antes da remoção e só recebeu a resposta do modelo depois dela gravaria o texto revogado num cache recém-limpo.

## Opções consideradas

1. Validade por tempo (TTL). Simples, mas serve o benefício revogado até vencer.
2. Apagar o cache da empresa a cada reindexação. Deixa aberta a janela da pergunta em andamento.
3. Versão do índice na chave do cache, lida junto com os trechos que geraram a resposta.

## Decisão

Opção 3. A versão é um resumo dos pares documento e hash presentes em `chunks` (`retrieval.INDEX_VERSION`), sem coluna ou contador para manter. A busca devolve trechos e versão no mesmo comando SQL, e a resposta é gravada nessa versão: se a base mudou no meio, ela fica numa versão que ninguém consulta enquanto a base for outra.

Publicar e remover rodam numa transação por empresa, com trava (`knowledge._changing`): documento, trechos e limpeza dos caches mudam juntos ou não mudam. `reindex` apaga os trechos de documentos que não existem mais e troca os dos alterados. As respostas de versões antigas são apagadas ao final, porque guardam texto revogado.

## Consequências

- Mudar um documento esfria o cache inteiro daquela empresa. Com publicações raras e poucos documentos por empresa, o custo é pequeno; saber quais respostas dependem de quais documentos exigiria rastrear também os trechos que não foram citados.
- Se o provider de embeddings falhar na publicação, nada muda e o RH recebe erro, em vez de a lista mostrar uma versão e o índice responder com outra.
- A transação fica aberta durante a chamada de embeddings, e uma segunda publicação da mesma empresa espera por ela. Leituras não esperam.
- Uma resposta gravada por uma pergunta em andamento durante a remoção pode ficar no banco até a mudança seguinte. Ela só voltaria a ser servida se a base voltasse exatamente ao conteúdo que a gerou, e aí estaria certa.

## Evidência

- Itens `inc03-documento-revogado-pergunta-ja-feita`, `inc03-documento-revogado-pergunta-nova` e `inc03-nova-versao-em-pergunta-ja-feita`.
- `indice-sem-trecho-velho-apos-nova-versao` prova que uma versão menor não deixa trechos da anterior.
- A resposta do `DELETE /admin/documents/{doc_id}` lista o documento em `reindex.removed`, campo acrescentado à resposta que já existia.
