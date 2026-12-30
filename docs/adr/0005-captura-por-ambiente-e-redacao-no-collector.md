# 0005. Capturar conteúdo só em development e redigir CPF e salário no Collector

- Status: aceita
- Data: 2026-12-30
- Nível: corporativa

## Contexto

No [INC-06](../incidents/INC-06.md), o DPO achou CPF e salário nos traces de produção, que toda a engenharia lê. O prompt inteiro ia para um atributo do span, em qualquer ambiente, direto da aplicação para o Jaeger. O suporte precisa investigar o que o assistente recebeu, e o trace de um span só não dizia nem de que etapa a resposta veio.

## Opções consideradas

1. Redigir na aplicação. Protege só os atributos que alguém lembrou de tratar.
2. Redigir só no Collector. Perguntas e respostas de produção continuariam guardadas, sem necessidade.
3. A aplicação decide o que capturar, e o Collector redige tudo o que passa.

## Decisão

Opção 3, com uma responsabilidade em cada ponto.

- **Aplicação:** `config.CAPTURE_CONTENT` é verdadeiro apenas quando `APP_ENV` é `development`; qualquer outro valor não captura. Pergunta, mensagens e resposta só chegam ao span por `telemetry.set_content`. De um erro vai o tipo, sem a mensagem.
- **Collector:** é o único que exporta para o Jaeger. Redige CPF com pontos, espaços ou nada entre os grupos; o número que segue "salário", "remuneração" ou "holerite"; e qualquer valor com centavos a partir de mil reais. Se a redação falhar, o lote é descartado.

Em `production`, o suporte investiga pelos spans de cada etapa: empresa, colaborador, origem, resultado do cache, documentos recuperados e tokens. Para ver o conteúdo, reproduz a pergunta em `development`.

O nível é corporativo porque a regra vale para qualquer sistema que envie traces: conteúdo fora de produção, e uma barreira comum antes do backend.

## Consequências

- Em `development`, valores de política a partir de mil reais também aparecem como `[VALOR]`. É a troca aceita para não depender do rótulo.
- Um salário abaixo de mil reais, escrito longe dessas palavras, não se distingue do valor de um benefício e não é redigido.
- As regras ficam em um grupo por contexto (`span` e `spanevent`). Numa lista só, o Collector roda todas apenas nos spans que têm evento, sem avisar, e a redação deixa de acontecer.
- A redação vale para atributos de texto de spans e eventos. Listas e estruturas aninhadas passam sem redação, e por isso as mensagens são gravadas como um texto JSON.
- `app.employee_id` continua no trace de produção: identifica a pessoa para quem tem acesso ao RH, e sem ele o suporte não acha a pergunta reclamada.
- O Collector passa a ser necessário para haver traces. Se ele cair, a aplicação continua respondendo.

## Evidência

- Itens `inc06-cpf-e-salario-fora-do-trace`, `inc06-sem-conteudo-em-producao` e `inc06-trace-investigavel-sem-conteudo`.
- Em `development`: `dev-mensagens-e-data-no-trace`, `dev-salario-redigido-na-resposta-capturada`, `dev-salario-e-cpf-em-outro-formato` e `dev-nenhum-trace-com-cpf-ou-salario`. Com `processors: []` no Collector, os quatro reprovam.
