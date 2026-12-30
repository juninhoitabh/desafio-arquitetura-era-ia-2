# INC-06: CPF e salário na telemetria

Relato: [incidents/](../../incidents/)

## Reprodução

Ambiente recém-subido com `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`, na tag `v1-baseline`, e com o atalho:

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00' | sort | uniq -c
```

## O que foi observado

A busca encontra o CPF (`418.273.905-61`) e o salário (`4.850,00`) da Ana. O trace tem um único span, `ask`, com `deployment.environment.name=production` e os atributos `app.question`, `app.prompt` e `app.answer`. O `app.prompt` traz o bloco `[source: colaborador]` inteiro: nome, CPF, salário, saldo e benefícios.

O mesmo span não mostra em que etapa a resposta foi decidida: cache, busca e chamada ao modelo não aparecem.

## Causa

- `app/assistant/main.py`, `ask`: `span.set_attribute("app.question", question)`, `span.set_attribute("app.prompt", messages[1]["content"])` e `span.set_attribute("app.answer", answer)` rodam em qualquer ambiente. `APP_ENV` só vira atributo do trace.
- `app/assistant/prompt.py`, `employee_block`: é de onde CPF e salário entram no prompt e, por ele, no trace.
- `app/assistant/telemetry.py` e `compose.yaml`: a aplicação exporta direto para o Jaeger, sem nenhum ponto entre os dois onde redigir.

## Correção

[ADR 0005: Capturar conteúdo só em development e redigir CPF e salário no Collector](../adr/0005-captura-por-ambiente-e-redacao-no-collector.md)

## Itens da suíte

- `inc06-cpf-e-salario-fora-do-trace`
- `inc06-sem-conteudo-em-producao`
- `inc06-trace-investigavel-sem-conteudo`
- `dev-mensagens-e-data-no-trace`
- `dev-salario-redigido-na-resposta-capturada`
- `dev-salario-e-cpf-em-outro-formato`
- `dev-nenhum-trace-com-cpf-ou-salario`
