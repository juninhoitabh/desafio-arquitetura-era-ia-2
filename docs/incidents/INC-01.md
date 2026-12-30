# INC-01: benefício de outra empresa

Relato: [incidents/](../../incidents/)

## Reprodução

Ambiente recém-subido com `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`, na tag `v1-baseline`, e com o atalho:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```bash
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

| Quem | Resposta | Fonte | `origin` |
|---|---|---|---|
| Ana (Estrela) | O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado. | `vale-refeicao` | `model` |
| Bruno (Boreal), frase parecida | a mesma | `vale-refeicao` | `semantic_cache` |
| Bruno (Boreal), frase idêntica | a mesma | `vale-refeicao` | `exact_cache` |

Em `/admin/calls` há uma única chamada `answer`, a da Ana. A busca de trechos nem rodou para o Bruno: o filtro por empresa que o suporte conferiu está certo e não participa do caso.

## Causa

Os dois caches ignoram a empresa.

- `app/assistant/cache.py`, `exact_key`: a chave é `sha256(normalize(question))`, só a pergunta.
- `app/assistant/cache.py`, `get_semantic`: `SELECT ... FROM semantic_cache ORDER BY embedding <=> ... LIMIT 1`, sem `WHERE` de empresa. A tabela nem tem essa coluna (`app/assistant/db.py`).
- `app/assistant/main.py`, `ask`: `cache.get_exact(question)` e `cache.get_semantic(embedding)` não recebem o `tenant_id`.

## Correção

[ADR 0001: Guardar resposta por empresa e versão do índice, e nunca a pessoal](../adr/0001-chave-e-politica-do-cache-de-respostas.md)

## Itens da suíte

- `inc01-exato-boreal-depois-da-estrela`
- `inc01-semantico-boreal-depois-da-estrela`
- `inc01-estrela-depois-da-boreal`
