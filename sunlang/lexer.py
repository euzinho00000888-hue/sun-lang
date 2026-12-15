"""Lexer: transforma o código-fonte em tokens (tipo, valor, linha)."""
import re
from .runtime import SunError

# Palavras-chave canônicas (em inglês) e seus nomes em português.
CANON = {"let", "fn", "return", "if", "else", "while", "for", "in", "break", "continue",
         "true", "false", "nil", "and", "or", "not", "import", "as", "class", "extends",
         "try", "catch", "throw", "this"}
PT = {"seja": "let", "var": "let", "func": "fn", "funcao": "fn", "retorne": "return",
      "se": "if", "senao": "else", "enquanto": "while", "para": "for", "em": "in",
      "pare": "break", "continuar": "continue", "verdadeiro": "true", "falso": "false",
      "nulo": "nil", "ou": "or", "nao": "not", "importar": "import",
      "como": "as", "classe": "class", "herda": "extends", "tente": "try",
      "capture": "catch", "lance": "throw", "isto": "this"}

TOKEN_RE = re.compile(r'''
    (?P<ws>[ \t\r]+)
  | (?P<nl>\n)
  | (?P<comment>\#[^\n]*)
  | (?P<num>\d+(?:\.\d+)?)
  | (?P<str>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')
  | (?P<id>[A-Za-z_\u00C0-\u00FF][A-Za-z_0-9\u00C0-\u00FF]*)
  | (?P<op>==|!=|<=|>=|\+=|-=|\*=|/=|&&|\|\||[-+*/%<>=(){}\[\],;:.])
''', re.X)

ESCAPES = {"n": "\n", "t": "\t", '"': '"', "'": "'", "\\": "\\"}


def unescape(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            out.append(ESCAPES.get(s[i + 1], s[i + 1]))
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def tokenize(src):
    tokens, pos, line = [], 0, 1
    while pos < len(src):
        m = TOKEN_RE.match(src, pos)
        if not m:
            raise SunError(f"linha {line}: caractere inesperado {src[pos]!r}")
        kind, text = m.lastgroup, m.group()
        pos = m.end()
        if kind == "nl":
            line += 1
        elif kind == "num":
            tokens.append(("num", float(text) if "." in text else int(text), line))
        elif kind == "str":
            tokens.append(("str", unescape(text[1:-1]), line))
            line += text.count("\n")
        elif kind == "id":
            if text in CANON:
                tokens.append(("kw", text, line))
            elif text in PT:
                tokens.append(("kw", PT[text], line))
            else:
                tokens.append(("id", text, line))
        elif kind == "op":
            tokens.append(("op", text, line))
    tokens.append(("eof", None, line))
    return tokens
