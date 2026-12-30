# INC-03: benefício revogado continua sendo oferecido

Relato: [incidents/](../../incidents/)

## Reprodução

Ambiente recém-subido com `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`, na tag `v1-baseline`, e com o atalho:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```bash
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id, ordinal FROM chunks WHERE doc_id = 'auxilio-academia'"
```

## O que foi observado

- A remoção responde `{"doc_id":"auxilio-academia","reindex":{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"]}}`, e a lista não mostra mais o documento.
- A pergunta já feita devolve `R$ 80,00` e cita `auxilio-academia`, com `origin: exact_cache`.
- A pergunta nova também devolve `R$ 80,00` e cita o documento, com `origin: model`: o trecho ainda chega ao contexto.
- A consulta ao banco mostra os dois trechos do documento removido (`ordinal` 0 e 1).

## Causa

Os derivados do documento sobrevivem a ele, em dois lugares.

- Índice: `app/assistant/knowledge.py`, `reindex`, percorre só os documentos que existem (`for doc_id, title, content, doc_hash in documents`). O `DELETE FROM chunks` está dentro desse laço, então trecho de documento removido nunca é apagado.
- Caches: nem `reindex` nem as rotas de `app/assistant/main.py` tocam em `answer_cache` e `semantic_cache`. Por isso uma versão alterada também não aparece para a pergunta já feita.

## Correção

[ADR 0002: Derivar a versão do cache do próprio índice e mudar tudo numa transação](../adr/0002-invalidacao-de-derivados-da-base.md)

## Itens da suíte

- `inc03-documento-revogado-pergunta-ja-feita`
- `inc03-documento-revogado-pergunta-nova`
- `inc03-nova-versao-em-pergunta-ja-feita`
