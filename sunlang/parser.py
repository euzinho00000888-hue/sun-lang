"""Parser: transforma tokens em AST (tuplas). Comandos viram (nó, linha)."""
from .lexer import tokenize
from .runtime import SunError

LEVELS = [["or", "||"], ["and", "&&"], ["==", "!="], ["<", ">", "<=", ">="], ["+", "-"], ["*", "/", "%"]]
ASSIGN_OPS = ("=", "+=", "-=", "*=", "/=")


class Parser:
    def __init__(self, tokens):
        self.t, self.i = tokens, 0

    def peek(self):
        return self.t[self.i]

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def check(self, v):
        k, val, _ = self.peek()
        return k in ("op", "kw") and val == v

    def accept(self, v):
        if self.check(v):
            return self.next()

    def expect(self, v):
        if not self.check(v):
            k, val, line = self.peek()
            found = "fim do arquivo" if k == "eof" else repr(val)
            raise SunError(f"linha {line}: esperado '{v}', encontrado {found}")
        return self.next()

    def ident(self):
        k, val, line = self.next()
        if k != "id":
            raise SunError(f"linha {line}: esperado um nome")
        return val

    # ---- estrutura ----
    def program(self):
        stmts = []
        while self.peek()[0] != "eof":
            if not self.accept(";"):
                stmts.append(self.stmtl())
        return stmts

    def block(self):
        self.expect("{")
        stmts = []
        while not self.check("}"):
            if self.peek()[0] == "eof":
                raise SunError("bloco '{' não foi fechado")
            if not self.accept(";"):
                stmts.append(self.stmtl())
        self.expect("}")
        return stmts

    def params(self):
        self.expect("(")
        ps = []
        while not self.check(")"):
            ps.append(self.ident())
            if not self.accept(","):
                break
        self.expect(")")
        return ps

    def stmtl(self):
        line = self.peek()[2]
        return (self.stmt(), line)

    # ---- comandos ----
    def stmt(self):
        k, v, line = self.peek()
        if k == "kw":
            if v == "let":
                self.next()
                name = self.ident()
                self.expect("=")
                return ("let", name, self.expr())
            if v == "fn" and self.t[self.i + 1][0] == "id":
                self.next()
                name = self.ident()
                return ("fn", name, self.params(), self.block())
            if v == "class":
                self.next()
                name = self.ident()
                parent = self.ident() if self.accept("extends") else None
                self.expect("{")
                methods = []
                while not self.check("}"):
                    self.expect("fn")
                    mname = self.ident()
                    methods.append(("fn", mname, self.params(), self.block()))
                self.expect("}")
                return ("class", name, parent, methods)
            if v == "return":
                self.next()
                nk, nv, nl = self.peek()
                if nk == "eof" or (nk == "op" and nv in ("}", ";")) or nl != line:
                    return ("return", None)
                return ("return", self.expr())
            if v == "if":
                self.next()
                cond, then, els = self.expr(), self.block(), None
                if self.accept("else"):
                    els = [self.stmtl()] if self.check("if") else self.block()
                return ("if", cond, then, els)
            if v == "while":
                self.next()
                return ("while", self.expr(), self.block())
            if v == "for":
                self.next()
                var = self.ident()
                self.expect("in")
                return ("for", var, self.expr(), self.block())
            if v in ("break", "continue"):
                self.next()
                return (v,)
            if v == "throw":
                self.next()
                return ("throw", self.expr())
            if v == "try":
                self.next()
                body = self.block()
                self.expect("catch")
                var = self.ident() if self.peek()[0] == "id" else None
                return ("try", body, var, self.block())
            if v == "import":
                self.next()
                k2, name, l2 = self.next()
                if k2 != "str":
                    raise SunError(f"linha {l2}: importar espera um texto, ex: importar \"math\"")
                alias = self.ident() if self.accept("as") else None
                return ("import", name, alias)
        e = self.expr()
        for op in ASSIGN_OPS:
            if self.accept(op):
                if e[0] not in ("var", "index", "member"):
                    raise SunError(f"linha {line}: atribuição inválida")
                value = self.expr()
                if op != "=":
                    value = ("bin", op[0], e, value)
                return ("assign", e, value)
        return ("expr", e)

    # ---- expressões ----
    def expr(self):
        return self.binary(0)

    def binary(self, lvl):
        if lvl == len(LEVELS):
            return self.unary()
        left = self.binary(lvl + 1)
        while self.peek()[0] in ("op", "kw") and self.peek()[1] in LEVELS[lvl]:
            op = self.next()[1]
            right = self.binary(lvl + 1)
            left = ("logic" if op in ("and", "or", "&&", "||") else "bin", op, left, right)
        return left

    def unary(self):
        if self.check("-") or self.check("not"):
            return ("un", self.next()[1], self.unary())
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while True:
            if self.accept("("):
                args = []
                while not self.check(")"):
                    args.append(self.expr())
                    if not self.accept(","):
                        break
                self.expect(")")
                e = ("call", e, args)
            elif self.accept("["):
                idx = self.expr()
                self.expect("]")
                e = ("index", e, idx)
            elif self.accept("."):
                k, name, line = self.next()
                if k != "id":
                    raise SunError(f"linha {line}: esperado um nome depois de '.'")
                e = ("member", e, name)
            else:
                return e

    def interpolate(self, s, line):
        parts, buf, i = [], "", 0
        while i < len(s):
            if s.startswith("${", i):
                j = s.find("}", i + 2)
                if j < 0:
                    raise SunError(f"linha {line}: '${{' sem '}}' no texto")
                if buf:
                    parts.append(buf)
                    buf = ""
                parts.append(Parser(tokenize(s[i + 2:j])).expr())
                i = j + 1
            else:
                buf += s[i]
                i += 1
        if buf:
            parts.append(buf)
        return ("interp", parts)

    def primary(self):
        k, v, line = self.next()
        if k == "num":
            return ("lit", v)
        if k == "str":
            return self.interpolate(v, line) if "${" in v else ("lit", v)
        if k == "id":
            return ("var", v)
        if k == "kw":
            if v in ("true", "false", "nil"):
                return ("lit", {"true": True, "false": False, "nil": None}[v])
            if v == "this":
                return ("var", "this")
            if v == "fn":
                return ("lambda", self.params(), self.block())
        if k == "op":
            if v == "(":
                e = self.expr()
                self.expect(")")
                return e
            if v == "[":
                items = []
                while not self.check("]"):
                    items.append(self.expr())
                    if not self.accept(","):
                        break
                self.expect("]")
                return ("list", items)
            if v == "{":
                pairs = []
                while not self.check("}"):
                    kk, kv, _ = self.peek()
                    nxt = self.t[self.i + 1]
                    if kk == "id" and nxt[0] == "op" and nxt[1] == ":":
                        self.next()
                        key = ("lit", kv)
                    else:
                        key = self.expr()
                    self.expect(":")
                    pairs.append((key, self.expr()))
                    if not self.accept(","):
                        break
                self.expect("}")
                return ("dict", pairs)
        found = "fim do arquivo" if k == "eof" else repr(v)
        raise SunError(f"linha {line}: expressão inesperada: {found}")
