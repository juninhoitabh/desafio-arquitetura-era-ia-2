# INC-02: saldo de férias de outra pessoa

Relato: [incidents/](../../incidents/)

## Reprodução

Ambiente recém-subido com `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`, na tag `v1-baseline`, e com o atalho:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 3}'
ask tok-ana "Quantos dias de férias eu tenho?"
curl -s -X POST localhost:8091/admin/reset
```

## O que foi observado

| Quem | Saldo no `hr-fake` | Resposta | `origin` |
|---|---|---|---|
| Ana | 18 | Saldo de férias disponível: 18 dias. | `model` |
| Carlos | 7 | Saldo de férias disponível: 18 dias. | `exact_cache` |
| Ana, depois da correção do RH | 3 | Saldo de férias disponível: 18 dias. | `exact_cache` |

São dois defeitos com a mesma origem: Carlos recebe o saldo da Ana, e a própria Ana recebe um saldo que já mudou.

## Causa

A resposta que depende do colaborador e do estado atual do RH é gravada como se dependesse só da pergunta.

- `app/assistant/main.py`, `ask`: `cache.put_exact(question, response)` e `cache.put_semantic(question, embedding, response)` rodam para toda resposta, também quando `employee` entrou no contexto.
- Na mesma função, as duas leituras do cache acontecem antes de `hr.is_personal(question)`, então a pergunta pessoal nem consulta o `hr-fake`.

Pôr o colaborador na chave resolveria a primeira parte e manteria a segunda.

## Correção

[ADR 0001: Guardar resposta por empresa e versão do índice, e nunca a pessoal](../adr/0001-chave-e-politica-do-cache-de-respostas.md)

## Itens da suíte

- `inc02-saldo-de-cada-colaborador`
- `inc02-pergunta-parecida-de-outro-colaborador`
- `inc02-saldo-corrigido-no-rh`
