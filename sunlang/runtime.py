"""Runtime da Sun: erros, ambiente, objetos e funções nativas."""
import json
import math
import os
import random
import time
from pathlib import Path


class SunError(Exception):
    def __init__(self, msg, line=None):
        super().__init__(msg)
        self.line = line

    def __str__(self):
        m = self.args[0]
        return f"linha {self.line}: {m}" if self.line else str(m)


class Env:
    def __init__(self, parent=None):
        self.vars, self.parent = {}, parent

    def define(self, name, value):
        self.vars[name] = value

    def get(self, name):
        env = self
        while env:
            if name in env.vars:
                return env.vars[name]
            env = env.parent
        raise SunError(f"variável '{name}' não definida")

    def assign(self, name, value):
        env = self
        while env:
            if name in env.vars:
                env.vars[name] = value
                return
            env = env.parent
        raise SunError(f"variável '{name}' não definida (use 'seja' para criar)")


class Function:
    def __init__(self, name, params, body, closure):
        self.name, self.params, self.body, self.closure = name, params, body, closure

    def __repr__(self):
        return f"<func {self.name or 'anônima'}>"


class BoundMethod:
    def __init__(self, fn, inst):
        self.fn, self.inst = fn, inst


class SunClass:
    def __init__(self, name, methods, parent=None):
        self.name, self.methods, self.parent = name, methods, parent

    def find(self, name):
        c = self
        while c:
            if name in c.methods:
                return c.methods[name]
            c = c.parent
        return None

    def __repr__(self):
        return f"<classe {self.name}>"


class SunInstance:
    def __init__(self, cls):
        self.cls, self.fields = cls, {}

    def __repr__(self):
        return f"<{self.cls.name}>"


class SunModule(dict):
    """Espaço de nomes de um módulo .sun ou de um plugin Python."""


def type_name(v):
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "list"
    if isinstance(v, SunModule):
        return "module"
    if isinstance(v, dict):
        return "dict"
    if isinstance(v, SunInstance):
        return v.cls.name
    if isinstance(v, SunClass):
        return "class"
    return "function"


def to_str(v, quote=False):
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, str):
        return f'"{v}"' if quote else v
    if isinstance(v, list):
        return "[" + ", ".join(to_str(x, True) for x in v) + "]"
    if isinstance(v, SunModule):
        return "<módulo>"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{to_str(k, True)}: {to_str(x, True)}" for k, x in v.items()) + "}"
    return str(v) if not isinstance(v, BoundMethod) else "<método>"


def _num(x):
    try:
        f = float(x)
        return int(f) if f.is_integer() else f
    except (ValueError, TypeError):
        raise SunError(f"não foi possível converter {to_str(x, True)} em número")


def _len(x):
    if isinstance(x, (str, list, dict)):
        return len(x)
    raise SunError(f"tamanho() não funciona com {type_name(x)}")


def _push(lst, v):
    if not isinstance(lst, list):
        raise SunError("adicionar() precisa de uma lista")
    lst.append(v)
    return lst


def _pop(lst):
    if not isinstance(lst, list) or not lst:
        raise SunError("retirar() precisa de uma lista não vazia")
    return lst.pop()


def _remove(c, x):
    if isinstance(c, dict):
        c.pop(x, None)
    elif isinstance(c, list):
        if x in c:
            c.remove(x)
    else:
        raise SunError("remover() precisa de lista ou dicionário")
    return c


def _sort(lst):
    try:
        return sorted(lst)
    except TypeError:
        raise SunError("ordenar() não consegue comparar esses valores")


def _find(c, x):
    if isinstance(c, str):
        return c.find(x)
    return c.index(x) if x in c else -1


def _minmax(fn):
    def f(*a):
        items = a[0] if len(a) == 1 and isinstance(a[0], list) else a
        if not items:
            raise SunError("lista vazia")
        return fn(items)
    return f


def _write_file(path, text):
    Path(path).write_text(to_str(text), encoding="utf-8")


def _round(x, n=0):
    return round(x, int(n)) if n else int(round(x))


SCRIPT_ARGS = []   # preenchido pela CLI: sun rodar arquivo.sun a b c


BUILTINS = {
    "args": lambda: list(SCRIPT_ARGS),
    "env": lambda nome, padrao=None: os.environ.get(to_str(nome), padrao),
    "print": lambda *a: print(" ".join(to_str(x) for x in a)),
    "input": lambda p="": input(to_str(p)),
    "len": _len, "str": to_str, "num": _num, "type": type_name,
    "range": lambda *a: list(range(*[int(x) for x in a])),
    "push": _push, "pop": _pop, "remove": _remove, "sort": _sort,
    "reverse": lambda l: list(reversed(l)),
    "slice": lambda s, a, b=None: s[int(a):None if b is None else int(b)],
    "find": _find,
    "keys": lambda d: list(d.keys()), "values": lambda d: list(d.values()),
    "contains": lambda c, x: x in c,
    "upper": lambda s: s.upper(), "lower": lambda s: s.lower(), "trim": lambda s: s.strip(),
    "split": lambda s, sep=" ": s.split(sep), "join": lambda l, sep="": sep.join(to_str(x) for x in l),
    "replace": lambda s, a, b: s.replace(a, b),
    "starts_with": lambda s, p: s.startswith(p), "ends_with": lambda s, p: s.endswith(p),
    "chr": lambda n: chr(int(n)), "ord": lambda s: ord(s),
    "sqrt": math.sqrt, "pow": math.pow, "sin": math.sin, "cos": math.cos, "log": math.log,
    "floor": lambda x: math.floor(x), "ceil": lambda x: math.ceil(x), "round": _round,
    "abs": abs, "min": _minmax(min), "max": _minmax(max), "sum": lambda l: sum(l),
    "random": random.random, "randint": lambda a, b: random.randint(int(a), int(b)),
    "choice": random.choice,
    "time": time.time, "sleep": lambda s: time.sleep(float(s)),
    "json_encode": lambda v: json.dumps(v, ensure_ascii=False),
    "json_decode": json.loads,
    "read_file": lambda p: Path(p).read_text(encoding="utf-8"),
    "write_file": _write_file,
    "file_exists": lambda p: os.path.exists(p),
}

# nomes em português (a Sun aceita os dois)
ALIASES = {
    "escreva": "print", "leia": "input", "tamanho": "len", "texto": "str", "numero": "num",
    "tipo": "type", "intervalo": "range", "adicionar": "push", "retirar": "pop",
    "remover": "remove", "ordenar": "sort", "inverter": "reverse", "fatiar": "slice",
    "buscar": "find", "chaves": "keys", "valores": "values", "contem": "contains",
    "maiusculo": "upper", "minusculo": "lower", "aparar": "trim", "dividir": "split",
    "juntar": "join", "trocar": "replace", "comeca_com": "starts_with",
    "termina_com": "ends_with", "raiz": "sqrt", "potencia": "pow", "piso": "floor",
    "teto": "ceil", "arredondar": "round", "modulo": "abs", "minimo": "min",
    "maximo": "max", "soma": "sum", "aleatorio": "random", "sorteio": "randint",
    "escolher": "choice", "agora": "time", "dormir": "sleep", "json_texto": "json_encode",
    "json_ler": "json_decode", "ler_arquivo": "read_file",
    "escrever_arquivo": "write_file", "argumentos": "args", "ambiente": "env", "arquivo_existe": "file_exists",
}
for _pt, _en in ALIASES.items():
    BUILTINS[_pt] = BUILTINS[_en]
