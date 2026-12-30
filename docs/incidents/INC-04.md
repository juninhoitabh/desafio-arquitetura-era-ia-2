# INC-04: o custo mais que triplicou, sem nenhum erro

Relato: [incidents/](../../incidents/)

## Reprodução

Ambiente recém-subido com `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`, na tag `v1-baseline`, e com o atalho:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```bash
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

| Chamada `answer` | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| primeira | 1.657 | 0 | 0,0044925 | 1.313 |
| segunda | 1.643 | 0 | 0,0045175 | 1.368 |

As duas chamadas compartilham cerca de 1.440 tokens de instruções fixas, e nenhum foi lido do cache do provider. O custo por chamada bate com o relato: US$ 5,43 por 1.210 chamadas dá US$ 0,0045.

## Causa

`app/assistant/prompt.py`, `system_prompt`: `return f"Data e hora atual: {now}\n\n{MANUAL}"`.

O cache do provider é por prefixo, e a data com microssegundos é o primeiro conteúdo da entrada: o prefixo muda em toda chamada e fica abaixo do mínimo de 1.024 tokens. É a mudança de 2026-08-12 do `app/CHANGELOG.md`, o mesmo dia em que o custo sobe na tabela do relato.

## Correção

[ADR 0003: Pôr o que muda a cada chamada depois das instruções fixas](../adr/0003-prompt-com-prefixo-estavel.md)

## Itens da suíte

- `inc04-prefixo-reaproveitado-pelo-provider`
