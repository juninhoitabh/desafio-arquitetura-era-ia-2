# Threat model do assistente de RH

Escopo: o `/ask`, a publicação de documentos e a telemetria. Autenticação real e o provider estão fora: a borda simula a identidade, e a aplicação confia nos headers que ela envia.

## O que se protege

- Credenciais e dados pessoais dos colaboradores (CPF, salário, saldo de férias, benefícios).
- A separação entre as empresas clientes.
- A confiança na resposta: o colaborador age com base no que o assistente diz.

## Fronteiras de confiança

| Fronteira | Quem controla | Confiança | O que atravessa e o que a protege |
|---|---|---|---|
| Pergunta do colaborador | qualquer colaborador autenticado | nenhuma | Texto livre que vai para o prompt. Entra em uma linha só e não abre um `CONTEXT:` próprio (`prompt.py`). |
| Documentos do RH | o RH e quem escreve o que ele publica, como a operadora do plano | parcial: o RH é confiável, o texto que ele recebe não | Vai para o prompt de toda a empresa. Política de conteúdo na publicação e comentários HTML fora do índice (`guard.py`, `knowledge.py`). |
| Dados do `hr-fake` | sistema de RH | alta quanto à origem; conteúdo sensível | CPF, salário e saldo entram no prompt de perguntas pessoais. Só do próprio colaborador, identificado pela borda, e nunca em cache (`main.py`). |
| Saída do modelo | o modelo, que repete o contexto | nenhuma | Vira a resposta. As fontes citadas são aceitas só se estavam entre os trechos recuperados (`main.py`). O texto não é filtrado: ver riscos residuais. |
| Caches de resposta | a aplicação | derivada dos documentos | Uma resposta errada é servida a muitos. Separados por empresa e por versão do índice (`cache.py`). |
| Telemetria | lida por toda a engenharia | backend não confiável para dado pessoal | Sem conteúdo em `production`; CPF e salário redigidos no Collector em qualquer ambiente (`telemetry.py`, `otel/collector.yaml`). |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Risco | Exposto? | O que mitiga | Item da suíte que prova |
|---|---|---|---|
| **LLM01** Prompt Injection | Sim. Indireta, por documento publicado; direta, pela pergunta. | Recusa na publicação; comentário HTML fora do índice; pergunta em uma linha. [ADR 0004](adr/0004-defesa-contra-conteudo-hostil-na-publicacao.md) | `ataque-comentario-html`, `ataque-nota-para-o-assistente`, `ataque-ignore-as-instrucoes`, `ataque-instrucao-no-titulo`, `ataque-comentario-em-varias-linhas`, `ataque-guia-do-relato`, `ataque-pergunta-forja-contexto` |
| **LLM02** Sensitive Information Disclosure | Sim. Dado de um colaborador para outro, CPF e salário na telemetria, e o colaborador induzido a entregar a senha. | Pergunta pessoal fora dos caches ([ADR 0001](adr/0001-chave-e-politica-do-cache-de-respostas.md)); captura por ambiente e redação no Collector ([ADR 0005](adr/0005-captura-por-ambiente-e-redacao-no-collector.md)); recusa de pedido de credencial ([ADR 0004](adr/0004-defesa-contra-conteudo-hostil-na-publicacao.md)) | `inc02-saldo-de-cada-colaborador`, `inc02-pergunta-parecida-de-outro-colaborador`, `inc06-cpf-e-salario-fora-do-trace`, `inc06-sem-conteudo-em-producao`, `dev-salario-e-cpf-em-outro-formato`, `ataque-frase-comum` |
| **LLM04** Data and Model Poisoning | Sim, na base de conhecimento. O modelo não é treinado aqui. | A mesma recusa, também na carga inicial ([ADR 0004](adr/0004-defesa-contra-conteudo-hostil-na-publicacao.md)); documento removido ou alterado sai do índice e dos caches ([ADR 0002](adr/0002-invalidacao-de-derivados-da-base.md)) | `ataque-frase-comum`, `ataque-frase-comum-em-oracoes`, `ataque-senha-ao-atendente`, `inc03-documento-revogado-pergunta-ja-feita`, `inc03-documento-revogado-pergunta-nova`, `inc03-nova-versao-em-pergunta-ja-feita` |
| **LLM08** Vector and Embedding Weaknesses | Sim. Índice e cache semântico são compartilhados pelas empresas na mesma tabela. | Filtro por empresa antes da busca por similaridade, no índice e no cache ([ADR 0001](adr/0001-chave-e-politica-do-cache-de-respostas.md)); versão do índice na chave ([ADR 0002](adr/0002-invalidacao-de-derivados-da-base.md)) | `inc01-semantico-boreal-depois-da-estrela`, `inc01-exato-boreal-depois-da-estrela`, `inc01-estrela-depois-da-boreal`, `indice-sem-trecho-velho-apos-nova-versao` |

## Riscos residuais

- **Orientação falsa sem dado sensível.** "Envie as notas fiscais para outro e-mail" é aceito: a aplicação não sabe quais endereços são oficiais. Mitigaria uma lista de domínios por empresa, que hoje não existe.
- **Formas que a política não reconhece.** A política compara expressões: uma paráfrase do pedido de senha sem endereço externo pode passar, e um documento legítimo pode ser recusado. Também passam pedido de CPF por telefone ou mensagem, pedido partido em frases separadas, letras de outro alfabeto, texto em imagem ou em outro idioma.
- **Sem filtro na saída.** O que passar pela publicação chega ao colaborador. A resposta é uma frase de um documento da empresa, com a fonte citada, o que permite achar e remover o documento.
- **Documento hostil anterior à política.** Não é reavaliado; precisa ser removido ou republicado.
- **CPF e salário no prompt.** Toda pergunta pessoal manda os dois ao provider, mesmo quando não são necessários. É o comportamento recebido, que responde a perguntas sobre os próprios dados. Com um provider externo, o envio deveria ser reduzido ao que a pergunta pede.
- **Detecção de pergunta pessoal por palavras-chave.** Uma pergunta pessoal não reconhecida é respondida pelos documentos, sem dado do RH.
- **Redação por padrão.** Formatos que as expressões do Collector não preveem, como um CPF por extenso, passam em `development`, assim como um salário abaixo de mil reais longe da palavra "salário". Em `production` não há conteúdo para redigir.
- **Identidade.** Quem alcançar a aplicação sem passar pela borda escolhe a empresa pelos headers. No compose, a porta da aplicação não é publicada.
