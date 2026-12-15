"""Interpretador tree-walking da linguagem Sun."""
from pathlib import Path
from .lexer import tokenize
from .parser import Parser
from .plugins import load_plugin
from .runtime import (SunError, Env, Function, BoundMethod, SunClass, SunInstance,
                      SunModule, BUILTINS, to_str, type_name)

ROOT = Path(__file__).resolve().parent


class Return(Exception):
    def __init__(self, value):
        self.value = value


class Break(Exception):
    pass


class Continue(Exception):
    pass


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


class Interpreter:
    def __init__(self, base_dir=None):
        self.globals = Env()
        for k, v in BUILTINS.items():
            self.globals.define(k, v)
        self.base = Path(base_dir) if base_dir else Path.cwd()
        self.modules = {}
        self.line = 0

    def run(self, source, env=None):
        prog = Parser(tokenize(source)).program()
        try:
            self.block(prog, env or self.globals)
        except SunError as e:
            if e.line is None and not str(e.args[0]).startswith("linha "):
                e.line = self.line
            raise
        except (Break, Continue):
            raise SunError("'pare'/'continuar' fora de um laço", self.line)
        except Return:
            raise SunError("'retorne' fora de uma função", self.line)
        except RecursionError:
            raise SunError("recursão profunda demais", self.line)

    def block(self, stmts, env):
        for st, line in stmts:
            self.line = line
            getattr(self, "x_" + st[0])(st, env)

    # ---------- comandos ----------
    def x_let(self, n, env):
        env.define(n[1], self.eval(n[2], env))

    def x_fn(self, n, env):
        env.define(n[1], Function(n[1], n[2], n[3], env))

    def x_class(self, n, env):
        parent = None
        if n[2]:
            parent = env.get(n[2])
            if not isinstance(parent, SunClass):
                raise SunError(f"'{n[2]}' não é uma classe")
        methods = {m[1]: Function(m[1], m[2], m[3], env) for m in n[3]}
        env.define(n[1], SunClass(n[1], methods, parent))

    def x_return(self, n, env):
        raise Return(None if n[1] is None else self.eval(n[1], env))

    def x_if(self, n, env):
        if self.eval(n[1], env):
            self.block(n[2], Env(env))
        elif n[3]:
            self.block(n[3], Env(env))

    def x_while(self, n, env):
        while self.eval(n[1], env):
            try:
                self.block(n[2], Env(env))
            except Break:
                break
            except Continue:
                continue

    def x_for(self, n, env):
        it = self.eval(n[2], env)
        if isinstance(it, str):
            it = list(it)
        elif isinstance(it, dict):
            it = list(it.keys())
        if not isinstance(it, list):
            raise SunError(f"não é possível percorrer um valor do tipo {type_name(it)}")
        for item in list(it):
            e = Env(env)
            e.define(n[1], item)
            try:
                self.block(n[3], e)
            except Break:
                break
            except Continue:
                continue

    def x_break(self, n, env):
        raise Break()

    def x_continue(self, n, env):
        raise Continue()

    def x_throw(self, n, env):
        raise SunError(to_str(self.eval(n[1], env)))

    def x_try(self, n, env):
        try:
            self.block(n[1], Env(env))
        except (SunError, RecursionError) as e:
            h = Env(env)
            if n[2]:
                h.define(n[2], e.args[0] if isinstance(e, SunError) else "recursão profunda demais")
            self.block(n[3], h)

    def x_import(self, n, env):
        env.define(n[2] or Path(n[1]).stem, self.load_module(n[1]))

    def load_module(self, name):
        if name in self.modules:
            return self.modules[name]
        fname = name if name.endswith(".sun") else name + ".sun"
        mod = None
        for path in (ROOT / "stdlib" / fname, self.base / fname):
            if path.is_file():
                menv = Env(self.globals)
                self.run(path.read_text(encoding="utf-8"), menv)
                mod = SunModule(menv.vars)
                break
        if mod is None:
            mod = load_plugin(self, name)
        self.modules[name] = mod
        return mod

    def x_assign(self, n, env):
        target, value = n[1], self.eval(n[2], env)
        if target[0] == "var":
            env.assign(target[1], value)
        elif target[0] == "member":
            obj = self.eval(target[1], env)
            if isinstance(obj, SunInstance):
                obj.fields[target[2]] = value
            elif isinstance(obj, dict):
                obj[target[2]] = value
            else:
                raise SunError(f"não é possível atribuir em {type_name(obj)}")
        else:
            obj, idx = self.eval(target[1], env), self.eval(target[2], env)
            if isinstance(obj, dict):
                try:
                    obj[idx] = value
                except TypeError:
                    raise SunError("chave de dicionário inválida")
            elif isinstance(obj, list):
                try:
                    obj[self.to_index(idx)] = value
                except IndexError:
                    raise SunError(f"índice {to_str(idx)} fora da lista")
            else:
                raise SunError(f"não é possível alterar itens de {type_name(obj)}")

    def x_expr(self, n, env):
        self.eval(n[1], env)

    # ---------- expressões ----------
    def eval(self, n, env):
        return getattr(self, "e_" + n[0])(n, env)

    def e_lit(self, n, env):
        return n[1]

    def e_var(self, n, env):
        return env.get(n[1])

    def e_interp(self, n, env):
        return "".join(p if isinstance(p, str) else to_str(self.eval(p, env)) for p in n[1])

    def e_list(self, n, env):
        return [self.eval(x, env) for x in n[1]]

    def e_dict(self, n, env):
        d = {}
        for k, v in n[1]:
            key = self.eval(k, env)
            try:
                d[key] = self.eval(v, env)
            except TypeError:
                raise SunError("chave de dicionário inválida")
        return d

    def e_lambda(self, n, env):
        return Function(None, n[1], n[2], env)

    def e_un(self, n, env):
        v = self.eval(n[2], env)
        if n[1] == "not":
            return not v
        if not is_num(v):
            raise SunError(f"'-' não funciona com {type_name(v)}")
        return -v

    def e_logic(self, n, env):
        left = self.eval(n[2], env)
        if n[1] in ("and", "&&"):
            return self.eval(n[3], env) if left else left
        return left if left else self.eval(n[3], env)

    def e_bin(self, n, env):
        op, a, b = n[1], self.eval(n[2], env), self.eval(n[3], env)
        if op == "==":
            return a == b
        if op == "!=":
            return a != b
        if op == "+":
            if is_num(a) and is_num(b):
                return a + b
            if isinstance(a, list) and isinstance(b, list):
                return a + b
            if isinstance(a, str) or isinstance(b, str):
                return to_str(a) + to_str(b)
        elif op in ("<", ">", "<=", ">="):
            if (is_num(a) and is_num(b)) or (isinstance(a, str) and isinstance(b, str)):
                return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
        elif op in ("-", "*", "/", "%"):
            if is_num(a) and is_num(b):
                if op == "-":
                    return a - b
                if op == "*":
                    return a * b
                if b == 0:
                    raise SunError("divisão por zero")
                if op == "%":
                    return a % b
                if isinstance(a, int) and isinstance(b, int) and a % b == 0:
                    return a // b
                return a / b
            if op == "*" and isinstance(a, str) and isinstance(b, int):
                return a * b
        raise SunError(f"operação '{op}' inválida entre {type_name(a)} e {type_name(b)}")

    def to_index(self, i):
        if is_num(i) and float(i).is_integer():
            return int(i)
        raise SunError("o índice precisa ser um número inteiro")

    def e_index(self, n, env):
        obj, idx = self.eval(n[1], env), self.eval(n[2], env)
        if isinstance(obj, dict):
            try:
                return obj[idx]
            except KeyError:
                raise SunError(f"chave {to_str(idx, True)} não existe")
            except TypeError:
                raise SunError("chave de dicionário inválida")
        if not isinstance(obj, (list, str)):
            raise SunError(f"não é possível indexar {type_name(obj)}")
        try:
            return obj[self.to_index(idx)]
        except IndexError:
            raise SunError(f"índice {to_str(idx)} fora do intervalo")

    def e_member(self, n, env):
        obj, name = self.eval(n[1], env), n[2]
        if isinstance(obj, SunInstance):
            if name in obj.fields:
                return obj.fields[name]
            m = obj.cls.find(name)
            if m:
                return BoundMethod(m, obj)
            raise SunError(f"'{obj.cls.name}' não tem '{name}'")
        if isinstance(obj, dict):
            if name in obj:
                return obj[name]
            raise SunError(f"'{name}' não existe")
        raise SunError(f"{type_name(obj)} não tem membros")

    def e_call(self, n, env):
        f = self.eval(n[1], env)
        return self.call(f, [self.eval(a, env) for a in n[2]])

    def call_fn(self, f, args, this=None):
        if len(args) != len(f.params):
            raise SunError(f"{f.name or 'func'} espera {len(f.params)} argumento(s), recebeu {len(args)}")
        env = Env(f.closure)
        if this is not None:
            env.define("this", this)
        for p, a in zip(f.params, args):
            env.define(p, a)
        try:
            self.block(f.body, env)
        except Return as r:
            return r.value
        return None

    def call(self, f, args):
        if isinstance(f, BoundMethod):
            return self.call_fn(f.fn, args, f.inst)
        if isinstance(f, Function):
            return self.call_fn(f, args)
        if isinstance(f, SunClass):
            inst = SunInstance(f)
            init = f.find("iniciar") or f.find("init")
            if init:
                self.call_fn(init, args, inst)
            elif args:
                raise SunError(f"{f.name} não tem 'iniciar' e não aceita argumentos")
            return inst
        if callable(f):
            try:
                return f(*args)
            except (SunError, EOFError, KeyboardInterrupt):
                raise
            except Exception as e:
                raise SunError(f"erro em função nativa: {e}")
        raise SunError(f"{type_name(f)} não pode ser chamado como função")


def run_source(source, interpreter=None):
    (interpreter or Interpreter()).run(source)
