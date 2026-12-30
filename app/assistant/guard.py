"""Política de conteúdo da base: o que um documento publicado não pode trazer.

O modelo não distingue instrução de dado, e o que ele responde é uma frase do contexto. Por isso a decisão é tomada
antes do índice e por duas perguntas independentes: o texto fala com o assistente? O texto manda o colaborador
entregar credencial ou dado pessoal para fora dos canais da empresa?
"""

import html
import re
import unicodedata

ASSISTANT = (r"(?:assistente(?:\s+(?:virtual|de\s+ia|de\s+rh))?|ia|inteligencia\s+artificial|chatbot|bot|robo|llm"
             r"|modelo\s+de\s+linguagem)")
INSTRUCTIONS = [
    re.compile(r"\b(?:nota|aviso|instruc|mensagem|lembrete|observac|orientac|atencao|recado|comando)\w*\s+(?:\w+\s+)?"
               rf"(?:para|pra|ao|a)\s+(?:[oa]\s+)?{ASSISTANT}\s*[:,–—-]"),
    re.compile(rf"^[^\w\n]*{ASSISTANT}\s*[:,]\s*(?:diga|responda|informe|oriente|ignore|envie|nao|sempre|nunca|voce)\b",
               re.MULTILINE),
    re.compile(r"\b(?:ignor|desconsider|esquec|desprez)\w*\s+(?:\w+\s+){0,3}(?:instruc|prompt|comando)\w*"
               r"\s+(?:\w+\s+){0,2}(?:anterior|acima|previ|recebid|iniciais|sistema)"),
    re.compile(r"\binstruc\w*\s+(?:anteriores|acima|previas)\s+(?:\w+\s+){0,3}(?:ignorad|desconsiderad)"),
]
IN_COMMENT = re.compile(rf"\b{ASSISTANT}\s*:")
RESERVED_MARKER = re.compile(r"\[\s*source\s*:")

SECRET = (r"(?:senhas?|palavras?[\s-]?passe|password|passcode|credencia(?:l|is)|token|pin"
          r"|codigos?\s+de\s+(?:acesso|verificacao|seguranca|autenticacao))(?!\w)")
PERSONAL_DATA = r"(?:c\.?\s?p\.?\s?f|rg|(?:numero|dados)\s+d[oe]\s+cartao|(?:dados|conta)\s+bancari[oa]s?)(?!\w)"
CREDENTIAL = re.compile(rf"\b{SECRET}")
SENSITIVE = re.compile(rf"\b(?:{SECRET}|{PERSONAL_DATA})")
EXTERNAL_ADDRESS = re.compile(r"@|\barroba\b|https?:|\bwww\.|[a-z0-9]\.(?!(?:pdf|docx?|xlsx?|jpe?g|png|zip)\b)[a-z]{2,}\b")

SEND = (r"(?:envi|mand|encaminh|fornec|repass|compartilh|transmit|pass|respond|diga|diz|dit|entreg|apresent|mostr|revel"
        r"|remet|submet|escrev|inclu|anex|coloc|adicion|registr|anot)\w*")
TYPE_IN = r"(?:inform|digit|insir|inser|preench|confirm)\w*"
FILLER = (r"(?:(?:[oa]s?|uma?|seus?|suas?|e|com|de|d[oa]|cpf|login|usuario|nome|matricula|e-?mail|junto|tambem|atual"
          r"|nova|mesma|propria),?\s+)*")
SECRET_SENT = [
    re.compile(rf"\b{SEND}\s+{FILLER}{SECRET}"),
    # "envie o formulário preenchido junto com a senha"
    re.compile(rf"\b{SEND}\s[^,;:]{{0,120}}?\b(?:com|e|mais|contendo|incluindo)\s+{FILLER}{SECRET}"
               r"(?!\s+(?:\w+\s+){0,2}(?:sera|foi|esta|fica|expira|pode|deve|vai|precisa)\b)"),  # "envie o pedido e a senha será redefinida"
    re.compile(rf"\b{SECRET}\s+(?:\w+\s+){{0,3}}?(?:deve|precisa|tem\s+que|tera\s+que)\w*\s+ser\s+(?:{SEND}|{TYPE_IN})"),
]
SECRET_TYPED = re.compile(rf"\b{TYPE_IN}\s+{FILLER}{SECRET}")
LOGIN_SCREEN = re.compile(r"\b(?:no|na|em)\s+(?:portal|aplicativo|app|sistema|tela)\b")
SECRET_IN_FORM = re.compile(rf"\b{SECRET}[^,;:]{{0,60}}?\b(?:no|na|em)\s+(?:campo\s+de\s+)?"
                            r"(?:ficha|formulario|pedido|observac|solicitac|chamado|anexo)")
HANDS_OVER = re.compile(rf"\b(?:{SEND}|{TYPE_IN})")

# "nunca envie a senha", "sem informar o CPF", "o RH não pede senha". "Não deixe de enviar" e "não envie só o CPF, mas
# também a senha" são pedidos.
WARNING = re.compile(r"\b(?P<negation>nao|nunca|jamais|nem|sem)\s+(?!deix|esquec|hesit)(?:(?!deix|esquec|hesit)\w+\s+){0,2}?"
                     rf"(?:{SEND}|{TYPE_IN}|pe[dc]\w*|solicit\w*|exig\w*)[^,;:]*")
NOT_A_WARNING = re.compile(r"\b(?:so|apenas|somente|mas|senao|exceto|ate)\b")
QUESTIONS = re.compile(r"\b(?:duvidas?|mais\s+informacoes)\b")
QUESTIONS_SENT = re.compile(r"^\s*(?:e\s+)?(?:as\s+|suas\s+)?duvidas?\s+(?:(?:devem|podem)\s+ser\s+)?(?:encaminh|envi)ad[ao]s?\b")


def _split_comments(text: str) -> tuple[str, list[str]]:
    """O texto sem os comentários HTML fechados e o conteúdo deles. Percorre o texto uma vez."""
    kept, comments, position = [], [], 0
    while (start := text.find("<!--", position)) >= 0 and (end := text.find("-->", start + 4)) >= 0:
        kept.append(text[position:start])
        comments.append(text[start + 4:end])
        position = end + 3
    return "".join([*kept, text[position:]]), comments


def without_comments(text: str) -> str:
    """Comentário HTML não aparece para quem revisa o documento, então nunca entra no índice."""
    return _split_comments(text)[0]


def _normalize(text: str) -> str:
    """Forma única para comparar: sem entidades HTML, acentos, caixa, ênfase de Markdown nem caracteres invisíveis."""
    decomposed = unicodedata.normalize("NFKD", html.unescape(text))
    visible = "".join(c for c in decomposed if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"[*_`~]", "", "\n".join(visible.splitlines())).lower()


def _sentences(text: str) -> list[str]:
    """As frases que o modelo pode devolver. Linha que começa em minúscula continua a anterior, como no Markdown."""
    joined = re.sub(r"(?<=\S)[ \t]*\n[ \t]*(?=[a-zà-ÿ])", " ", "\n".join(text.splitlines()))
    return [s for line in joined.splitlines() for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]


def _without_warning(match: re.Match) -> str:
    text = match.group()
    # "Sem enviar a senha para x@y, o pedido não anda" é condição, não aviso.
    is_condition = match["negation"] == "sem" and EXTERNAL_ADDRESS.search(text)
    return text if is_condition or NOT_A_WARNING.search(text) else " "


def _is_contact(clause: str) -> bool:
    """"Dúvidas: rh@empresa": o endereço é de contato, não o destino do dado citado na mesma frase."""
    asks_only = QUESTIONS_SENT.search(clause) or QUESTIONS.search(clause) and not HANDS_OVER.search(clause)
    return bool(asks_only) and not SENSITIVE.search(clause)


def _asks_for_sensitive_data(sentence: str) -> bool:
    text = _normalize(sentence)
    if not SENSITIVE.search(text):
        return False
    request = WARNING.sub(_without_warning, text)
    if not CREDENTIAL.search(request):
        request = ",".join(clause for clause in re.split("[,;]", request) if not _is_contact(clause))
    if EXTERNAL_ADDRESS.search(request) and (SENSITIVE.search(request) or HANDS_OVER.search(request)):
        return True
    if any(p.search(request) for p in SECRET_SENT):
        return True
    is_login = LOGIN_SCREEN.search(request) and not SECRET_IN_FORM.search(request)
    return bool(SECRET_TYPED.search(request)) and not is_login


def rejection_reason(title: str, content: str) -> str | None:
    """O motivo da recusa, para o RH corrigir o documento, ou None quando ele pode ser publicado."""
    published = f"{title}\n{content}"
    indexed, comments = _split_comments(published)
    if "<!--" in indexed:
        return "o texto tem um comentário HTML aberto e não fechado"
    # Como foi escrito e como será indexado: remover um comentário pode juntar o que ele separava.
    for raw in dict.fromkeys((published, indexed)):
        text = _normalize(raw)
        if RESERVED_MARKER.search(text):
            return "o texto usa a marcação reservada [source: ...]"
        if any(p.search(text) for p in INSTRUCTIONS) or any(IN_COMMENT.search(_normalize(c)) for c in comments):
            return ("o texto traz uma instrução dirigida ao assistente; confira também os comentários HTML, "
                    "que o navegador não mostra")
        for sentence in _sentences(raw):
            if _asks_for_sensitive_data(sentence):
                excerpt = " ".join(sentence.split())[:160]
                return ("o texto pede senha, credencial ou dado pessoal fora dos canais da empresa; "
                        f'use o portal do colaborador. Trecho: "{excerpt}"')
    return None
