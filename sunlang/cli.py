"""Linha de comando da Sun:  sun <comando> ...

Rode  `sun ajuda`  para ver todos os comandos.
"""
import os
import platform
import subprocess
import sys
from pathlib import Path

from . import __version__, REPO_URL
from . import runtime
from .interpreter import Interpreter
from .runtime import SunError
from . import plugins as P

AJUDA = f"""Sun {__version__} — linguagem de programação

USO
  sun                                abre o REPL (modo interativo)
  sun rodar arquivo.sun [args...]    executa um programa   (atalho: sun arquivo.sun)
  sun verificar arquivo.sun          só checa a sintaxe, sem executar
  sun novo <nome>                    cria um projeto novo com um programa de exemplo
  sun novo plugin <nome>             cria o modelo de um plugin em Python
  sun exemplos [nome]                lista os exemplos (ou executa um deles)

PLUGINS
  sun instalar plugin <link>         instala de um link https (.py ou .zip)
  sun instalar plugin github:usuario/repo[@branch]
  sun listar plugins                 mostra os plugins instalados e embutidos
  sun atualizar plugin <nome|todos>  baixa de novo da origem salva
  sun remover plugin <nome>          desinstala
     (use -y para não pedir confirmação ao instalar)

OUTROS
  sun atualizar                      atualiza a própria Sun (pip + GitHub)
  sun info                           versão, Python e pastas usadas
  sun versao | sun ajuda

Plugins ficam em {P.plugins_dir()}
"""


# ---------------------------------------------------------------- utilidades
def _erro(msg):
    print(f"Erro: {msg}", file=sys.stderr)
    return 1


def _confirmar_plugin(sim):
    print("ATENÇÃO: plugins são código Python e rodam com as suas permissões.")
    print("Instale apenas de autores em quem você confia.")
    if sim:
        return True
    if not sys.stdin.isatty():
        print("Terminal não interativo: rode de novo com -y para confirmar.", file=sys.stderr)
        return False
    return input("Continuar? [s/N] ").strip().lower() in ("s", "sim", "y", "yes")


def _tirar_flag(args, *nomes):
    achou = any(a in nomes for a in args)
    return [a for a in args if a not in nomes], achou


# ---------------------------------------------------------------- rodar / repl
def rodar_arquivo(caminho, extra=()):
    p = Path(caminho)
    if not p.exists():
        return _erro(f"arquivo '{caminho}' não encontrado")
    runtime.SCRIPT_ARGS[:] = list(extra)
    try:
        Interpreter(p.resolve().parent).run(p.read_text(encoding="utf-8"))
    except SunError as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrompido.", file=sys.stderr)
        return 130
    return 0


def verificar(caminho):
    from .lexer import tokenize
    from .parser import Parser
    p = Path(caminho)
    if not p.exists():
        return _erro(f"arquivo '{caminho}' não encontrado")
    try:
        Parser(tokenize(p.read_text(encoding="utf-8"))).program()
    except SunError as e:
        print(f"{caminho}: {e}", file=sys.stderr)
        return 1
    print(f"{caminho}: sintaxe OK")
    return 0


def repl():
    try:
        import readline  # noqa: F401  (histórico e setas, quando disponível)
    except ImportError:
        pass
    print(f"Sun {__version__} — digite 'sair' para fechar")
    interp = Interpreter()
    while True:
        try:
            code = input("sun> ")
            while code.count("{") > code.count("}"):
                code += "\n" + input("...  ")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if code.strip() in ("sair", "exit"):
            return 0
        try:
            interp.run(code)
        except SunError as e:
            print(f"Erro: {e}")


# ---------------------------------------------------------------- plugins
def cmd_instalar(args):
    args, sim = _tirar_flag(args, "-y", "--sim", "--yes")
    if len(args) != 2 or args[0] != "plugin":
        return _erro("uso: sun instalar plugin <link>   (ou github:usuario/repo)")
    if not _confirmar_plugin(sim):
        return 1
    try:
        nome = P.install_plugin(args[1])
    except SunError as e:
        return _erro(e)
    print(f"Plugin '{nome}' instalado. Use no seu código:  importar \"{nome}\"")
    return 0


def cmd_listar(args):
    if not args or args[0] not in ("plugins", "plugin"):
        return _erro("uso: sun listar plugins")
    itens = P.list_plugins()
    if not itens:
        print("Nenhum plugin instalado.")
    for nome, origem in itens:
        print(f"  {nome:<20} ({origem})")
    return 0


def cmd_remover(args):
    if len(args) != 2 or args[0] != "plugin":
        return _erro("uso: sun remover plugin <nome>")
    try:
        P.remove_plugin(args[1])
    except SunError as e:
        return _erro(e)
    print("Removido.")
    return 0


def _atualizar_plugin(args):
    args, sim = _tirar_flag(args, "-y", "--sim", "--yes")
    if len(args) != 2:
        return _erro("uso: sun atualizar plugin <nome|todos>")
    alvo = args[1]
    nomes = [n for n, o in P.list_plugins() if o == "instalado"] if alvo == "todos" else [alvo]
    if not nomes:
        print("Nenhum plugin instalado.")
        return 0
    if not _confirmar_plugin(sim):
        return 1
    codigo = 0
    for n in nomes:
        origem = P.plugin_source(n)
        if not origem:
            print(f"  {n}: sem origem salva (instale de novo com o link)")
            codigo = 1
            continue
        try:
            P.install_plugin(origem)
            print(f"  {n}: atualizado")
        except SunError as e:
            print(f"  {n}: {e}")
            codigo = 1
    return codigo


def cmd_atualizar(args):
    if args and args[0] == "plugin":
        return _atualizar_plugin(args)
    if args:
        return _erro("uso: sun atualizar   |   sun atualizar plugin <nome|todos>")
    url = f"git+{REPO_URL}.git"
    print(f"Atualizando a Sun a partir de {REPO_URL} ...")
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "--force-reinstall", "--no-deps", url]
    return subprocess.call(cmd)


# ---------------------------------------------------------------- novo / exemplos
PROJETO_MODELO = '''# {nome} — feito em Sun
seja nome = "mundo"
escreva("Olá, ${{nome}}!")

# rode com:  sun rodar principal.sun
'''

PLUGIN_MODELO = '''"""Plugin {nome} para a Sun.

Na Sun:   importar "{nome}"   ->   {nome}.saudar("Ana")
Instalar: sun instalar plugin <link do arquivo {nome}.py>
"""


def register(sun):
    @sun.function()
    def saudar(nome):
        return "Olá, " + nome + "!"

    sun.constant("versao", "0.1")
'''


def cmd_novo(args):
    if len(args) == 2 and args[0] == "plugin":
        nome = args[1]
        if not P.NAME_RE.match(nome):
            return _erro("nome inválido (use letras, números e _; não comece com número)")
        alvo = Path(f"{nome}.py")
        if alvo.exists():
            return _erro(f"'{alvo}' já existe")
        alvo.write_text(PLUGIN_MODELO.format(nome=nome), encoding="utf-8")
        print(f"Criado {alvo}. Teste: coloque numa pasta 'plugins/' do projeto e use importar \"{nome}\".")
        return 0
    if len(args) == 1:
        pasta = Path(args[0])
        if pasta.exists():
            return _erro(f"'{pasta}' já existe")
        pasta.mkdir(parents=True)
        (pasta / "principal.sun").write_text(PROJETO_MODELO.format(nome=pasta.name), encoding="utf-8")
        print(f"Projeto criado em {pasta}/\n  cd {pasta}\n  sun rodar principal.sun")
        return 0
    return _erro("uso: sun novo <nome>   |   sun novo plugin <nome>")


def cmd_exemplos(args):
    pasta = Path(__file__).resolve().parent / "examples"
    todos = sorted(p.stem for p in pasta.glob("*.sun"))
    if not args:
        print("Exemplos (rode com: sun exemplos <nome>):")
        for n in todos:
            print(f"  {n}")
        return 0
    nome = args[0].removesuffix(".sun") if hasattr(str, "removesuffix") else args[0].replace(".sun", "")
    if nome not in todos:
        return _erro(f"exemplo '{nome}' não existe. Disponíveis: {', '.join(todos)}")
    return rodar_arquivo(pasta / f"{nome}.sun")


def cmd_info():
    print(f"Sun {__version__}")
    print(f"Python  : {platform.python_version()} ({sys.executable})")
    print(f"Sistema : {platform.system()} {platform.machine()}")
    print(f"Pacote  : {Path(__file__).resolve().parent}")
    print(f"Plugins : {P.plugins_dir()}")
    print(f"Origem  : {REPO_URL}")
    return 0


# ---------------------------------------------------------------- principal
def _executar(argv):
    if not argv:
        return repl()
    cmd, resto = argv[0], argv[1:]
    if cmd in ("-v", "--versao", "--version", "versao", "version"):
        print(f"Sun {__version__}")
        return 0
    if cmd in ("-h", "--ajuda", "--help", "ajuda", "help"):
        print(AJUDA)
        return 0
    if cmd in ("rodar", "run", "executar"):
        if not resto:
            return _erro("uso: sun rodar arquivo.sun")
        return rodar_arquivo(resto[0], resto[1:])
    if cmd in ("verificar", "check"):
        return verificar(resto[0]) if resto else _erro("uso: sun verificar arquivo.sun")
    if cmd == "repl":
        return repl()
    if cmd in ("instalar", "install"):
        return cmd_instalar(resto)
    if cmd in ("listar", "list"):
        return cmd_listar(resto)
    if cmd in ("remover", "remove"):
        return cmd_remover(resto)
    if cmd in ("atualizar", "update"):
        return cmd_atualizar(resto)
    if cmd in ("novo", "new"):
        return cmd_novo(resto)
    if cmd in ("exemplos", "examples"):
        return cmd_exemplos(resto)
    if cmd == "info":
        return cmd_info()
    if cmd == "plugin":  # sintaxe antiga: sun plugin listar|instalar|remover
        trad = {"listar": "listar", "instalar": "instalar", "remover": "remover"}
        if resto and resto[0] in trad:
            return _executar([trad[resto[0]], "plugin"] + resto[1:] if resto[0] != "listar"
                             else ["listar", "plugins"])
        return _erro("uso: sun listar plugins | sun instalar plugin <link> | sun remover plugin <nome>")
    # atalho: sun arquivo.sun
    if cmd.endswith(".sun") or Path(cmd).is_file():
        return rodar_arquivo(cmd, resto)
    return _erro(f"comando '{cmd}' desconhecido. Rode: sun ajuda")


def main():
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.setrecursionlimit(5000)
    try:
        codigo = _executar(sys.argv[1:])
    except KeyboardInterrupt:
        print()
        codigo = 130
    sys.exit(codigo)


if __name__ == "__main__":
    main()
