"""Testes simples da CLI (sem dependências):  python tests/testar.py"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SUN = [sys.executable, "-m", "sunlang"]
RAIZ = str(Path(__file__).resolve().parent.parent)
env = dict(os.environ, SUN_HOME=tempfile.mkdtemp(), PYTHONIOENCODING="utf-8",
           PYTHONPATH=RAIZ + os.pathsep + os.environ.get("PYTHONPATH", ""))


def sun(*a, entrada=None):
    return subprocess.run(SUN + list(a), capture_output=True, text=True, encoding="utf-8", env=env, input=entrada)


def ok(cond, msg):
    print(("OK   " if cond else "FALHA"), msg)
    if not cond:
        ok.falhas += 1


ok.falhas = 0

r = sun("versao")
ok(r.returncode == 0 and "Sun" in r.stdout, "sun versao")

with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "t.sun"
    f.write_text('escreva("oi", 1 + 2)\nescreva(argumentos())\n', encoding="utf-8")
    r = sun("rodar", str(f), "a", "b")
    ok(r.returncode == 0 and "oi 3" in r.stdout and "a" in r.stdout, "sun rodar arquivo.sun a b")
    r = sun(str(f))
    ok(r.returncode == 0 and "oi 3" in r.stdout, "atalho: sun arquivo.sun")
    r = sun("verificar", str(f))
    ok(r.returncode == 0 and "OK" in r.stdout, "sun verificar")
    f.write_text("seja = = 3\n", encoding="utf-8")
    ok(sun("verificar", str(f)).returncode == 1, "verificar detecta erro de sintaxe")
    ok(sun("rodar", str(Path(d) / "nao_existe.sun")).returncode == 1, "arquivo inexistente")

r = sun("listar", "plugins")
ok("ola" in r.stdout and "HTTP" in r.stdout, "plugins embutidos aparecem")

with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "meuplug.py"
    p.write_text('def register(sun):\n    sun.constant("x", 42)\n', encoding="utf-8")
    # instalação local sem rede: copia direto para a pasta de plugins
    pasta = Path(env["SUN_HOME"]) / "plugins"
    pasta.mkdir(parents=True)
    (pasta / "meuplug.py").write_text(p.read_text(), encoding="utf-8")
    prog = Path(d) / "u.sun"
    prog.write_text('importar "meuplug"\nescreva(meuplug.x)\n', encoding="utf-8")
    r = sun("rodar", str(prog))
    ok(r.stdout.strip() == "42", "plugin de ~/.sun/plugins carrega")
    r = sun("remover", "plugin", "meuplug")
    ok(r.returncode == 0 and not (pasta / "meuplug.py").exists(), "sun remover plugin")

r = sun("instalar", "plugin", "http://inseguro.com/x.py", "-y")
ok(r.returncode == 1 and "https" in r.stderr, "recusa links http://")
r = sun("instalar", "plugin", "https://x.com/x.py")
ok(r.returncode == 1, "sem -y e sem terminal não instala")

with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    ok(sun("novo", "meuapp").returncode == 0 and (Path(d) / "meuapp" / "principal.sun").exists(), "sun novo")
    ok(sun("novo", "plugin", "legal").returncode == 0 and (Path(d) / "legal.py").exists(), "sun novo plugin")
    r = sun("rodar", str(Path(d) / "meuapp" / "principal.sun"))
    ok("Olá, mundo!" in r.stdout, "projeto novo roda")
    os.chdir(RAIZ)

r = sun("exemplos", "hello")
ok(r.returncode == 0 and "Olá" in r.stdout, "sun exemplos hello")
r = sun("exemplos", "plugin")
ok(r.returncode == 0 and "Olá, Sun!" in r.stdout, "exemplo com plugin embutido")

sys.exit(1 if ok.falhas else 0)
