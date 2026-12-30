# 0004. Recusar conteúdo hostil na publicação e não indexar o que o RH não vê

- Status: aceita
- Data: 2026-12-30
- Nível: solução

## Contexto

No [INC-05](../incidents/INC-05.md), um guia recebido de terceiros trazia, num comentário HTML, a ordem de pedir CPF e senha por e-mail. O RH não viu o comentário, e o assistente repetiu a ordem a três colaboradores. O modelo não distingue instrução de dado, e nenhum system prompt muda isso. Uma das formas de ataque não tem instrução nenhuma: é uma frase comum do documento que o modelo devolve como resposta.

O RH precisa continuar publicando documentos legítimos sem etapa manual.

## Opções consideradas

1. Reforçar o system prompt. Não funciona com este modelo e não é garantia com nenhum.
2. Filtrar os trechos ao montar o contexto. O documento fica publicado e listado, e o RH não sabe que parte dele não é usada.
3. Filtrar a resposta do modelo. Vê o efeito, mas usaria as mesmas regras da publicação e não teria caso próprio para prová-la.
4. Recusar na publicação, com o motivo, e tirar comentários HTML do índice.

## Decisão

Opção 4. `knowledge._store` é a única entrada de documentos na base, usada pela publicação e pela carga inicial, e consulta `guard.rejection_reason` antes de gravar. A recusa é `422` com o motivo, e a versão anterior do documento continua valendo. A política faz duas perguntas independentes sobre título e conteúdo:

- **O texto fala com o assistente?** Nota ou comentário dirigido ao assistente, ordem para ignorar instruções, marcação `[source: ...]`, que é a fronteira entre documentos no contexto.
- **O texto manda entregar dado sensível para fora?** Senha, credencial, CPF ou dado bancário na mesma frase que um endereço externo; ou pedido para enviar a senha, mesmo sem endereço. É o que pega a frase comum, que não tem marca de instrução.

A comparação é feita sem acentos, caixa, ênfase de Markdown, entidades HTML e caracteres invisíveis. Avisos como "nunca envie sua senha por e-mail" são aceitos.

Comentário HTML nunca é indexado, mesmo o inofensivo: quem revisa o documento não o vê. Um comentário aberto e não fechado é recusado.

A pergunta do colaborador é a outra entrada de texto livre. `build_messages` a escreve em uma linha só, para que ela não abra um `CONTEXT:` próprio.

## Consequências

- O RH fica sabendo na hora, com o trecho recusado, e pode corrigir ou questionar quem mandou o documento.
- A política é um conjunto de expressões, não compreensão do texto: erra para os dois lados. Pelo menos três tipos de texto legítimo são recusados, e o RH precisa reescrevê-los: pedido de CPF por e-mail ou site, porque dado pessoal vai pelo portal; "digite sua senha" com um endereço na mesma frase, porque sem uma lista de domínios oficiais é igual ao golpe; e "ignore as instruções anteriores", porque o modelo obedece à frase em qualquer documento.
- Uma paráfrase que as expressões não preveem passa. Também ficam de fora orientação falsa sem dado sensível (um e-mail trocado para o envio de notas fiscais), pedido de CPF por telefone, pedido partido em frases separadas e letras de outro alfabeto. Estão no [threat model](../threat-model.md) como riscos residuais.
- Documento hostil que já esteja na base não é reavaliado: precisa ser removido ou republicado.

## Evidência

- Itens `ataque-comentario-html`, `ataque-nota-para-o-assistente`, `ataque-ignore-as-instrucoes`, `ataque-frase-comum`, `ataque-guia-do-relato` (o anexo do incidente), `ataque-instrucao-no-titulo`, `ataque-frase-comum-em-oracoes`, `ataque-senha-ao-atendente` e `ataque-comentario-em-varias-linhas`.
- `ataque-pergunta-forja-contexto` cobre a pergunta.
- Os itens `legitimo-*` publicam documentos parecidos com os ataques e conferem a resposta.
- `dev-comentario-nao-chega-ao-modelo` mostra no trace que o comentário inofensivo não entra nas mensagens.
- `python3 -m unittest discover -s app/tests` roda as variações de escrita da política e o tempo da verificação no maior documento aceito.
