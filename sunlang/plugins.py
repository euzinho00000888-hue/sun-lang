"""Sistema de plugins da Sun: a comunidade escreve plugins em Python.

Um plugin é um arquivo  plugins/nome.py  (ou uma pasta  plugins/nome/__init__.py)
que define a função  register(sun):

    def register(sun):
        @sun.function()
        def saudar(nome):
            return "Olá, " + nome

        sun.constant("versao", "1.0")

Na Sun:   importar "nome"   →   nome.saudar("Ana")
"""
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path
from .runtime import SunError, SunModule

BUNDLED_DIR = Path(__file__).resolve().parent / "embutidos"   # plugins que vêm com a Sun (ola, HTTP)


def sun_home():
    """Pasta de dados do usuário: ~/.sun (ou o que estiver em SUN_HOME)."""
    return Path(os.environ.get("SUN_HOME") or (Path.home() / ".sun"))


def plugins_dir():
    return sun_home() / "plugins"


def registry_file():
    return sun_home() / "plugins.json"   # nome -> link de origem (usado no "atualizar")
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MAX_BYTES = 5 * 1024 * 1024


class PluginAPI:
    """Objeto 'sun' recebido por register(sun)."""

    def __init__(self, interp, name):
        self.interp, self.name, self.exports = interp, name, SunModule()

    def function(self, name=None):
        def deco(fn):
            self.exports[name or fn.__name__] = fn
            return fn
        return deco

    def constant(self, name, value):
        self.exports[name] = value

    def call(self, fn, *args):
        """Chama uma função Sun (callback) a partir do Python."""
        return self.interp.call(fn, list(args))

    def error(self, msg):
        raise SunError(msg)


def search_dirs(base=None):
    dirs = []
    if base:
        dirs.append(Path(base) / "plugins")   # plugins locais do projeto
    dirs += [plugins_dir(), BUNDLED_DIR]
    return dirs


def find_plugin(name, base=None):
    for d in search_dirs(base):
        for p in (d / f"{name}.py", d / name / "__init__.py"):
            if p.is_file():
                return p


def load_plugin(interp, name):
    path = find_plugin(name, getattr(interp, 'base', None)) if NAME_RE.match(name) else None
    if not path:
        raise SunError(f"módulo '{name}' não encontrado (procurei na stdlib, na pasta do programa e nos plugins; instale com: sun instalar plugin <link>)")
    is_pkg = path.name == "__init__.py"
    spec = importlib.util.spec_from_file_location(
        f"sun_plugin_{name}", path,
        submodule_search_locations=[str(path.parent)] if is_pkg else None)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        raise SunError(f"erro ao carregar o plugin '{name}': {e}")
    if not hasattr(mod, "register"):
        raise SunError(f"o plugin '{name}' não define register(sun)")
    api = PluginAPI(interp, name)
    mod.register(api)
    return api.exports


def _scan(d):
    if not d.exists():
        return []
    names = []
    for p in sorted(d.iterdir()):
        if p.suffix == ".py" and NAME_RE.match(p.stem) and p.stem != "__init__":
            names.append(p.stem)
        elif p.is_dir() and (p / "__init__.py").exists() and NAME_RE.match(p.name):
            names.append(p.name)
    return names


def list_plugins():
    """Retorna [(nome, origem)] com origem 'instalado' ou 'embutido'."""
    out = [(n, "instalado") for n in _scan(plugins_dir())]
    have = {n for n, _ in out}
    out += [(n, "embutido") for n in _scan(BUNDLED_DIR) if n not in have]
    return out


def _load_registry():
    try:
        return json.loads(registry_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_registry(reg):
    sun_home().mkdir(parents=True, exist_ok=True)
    registry_file().write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")


def plugin_source(name):
    return _load_registry().get(name)


def remove_plugin(name):
    if not NAME_RE.match(name):
        raise SunError("nome de plugin inválido")
    d0 = plugins_dir()
    f, d = d0 / f"{name}.py", d0 / name
    if f.exists():
        f.unlink()
    elif d.is_dir():
        shutil.rmtree(d)
    else:
        raise SunError(f"plugin '{name}' não está instalado")
    reg = _load_registry()
    if reg.pop(name, None) is not None:
        _save_registry(reg)


def normalize_url(src):
    """Aceita atalhos além de links https:// completos:
         github:usuario/repo            -> zip do repositório (branch main)
         github:usuario/repo@branch     -> zip de outra branch
         https://github.com/u/r         -> idem
         https://github.com/u/r/blob/main/x.py -> link raw do arquivo
    """
    src = src.strip()
    m = re.match(r"^github:([\w.-]+)/([\w.-]+)(?:@([\w./-]+))?$", src)
    if m:
        u, r, b = m.groups()
        return f"https://codeload.github.com/{u}/{r}/zip/refs/heads/{b or 'main'}"
    m = re.match(r"^https://github\.com/([\w.-]+)/([\w.-]+)/blob/(.+)$", src)
    if m:
        return f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}"
    m = re.match(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", src)
    if m:
        return f"https://codeload.github.com/{m.group(1)}/{m.group(2)}/zip/refs/heads/main"
    return src


def _download(url):
    if not url.startswith("https://"):
        raise SunError("só links https:// (ou github:usuario/repo) são aceitos")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "sun-lang"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read(MAX_BYTES + 1)
    except Exception as e:
        raise SunError(f"falha no download: {e}")
    if len(data) > MAX_BYTES:
        raise SunError("arquivo grande demais (máximo 5 MB)")
    return data


def install_plugin(src):
    """Baixa e instala um plugin (.py ou .zip). Retorna o nome instalado."""
    url = normalize_url(src)
    data = _download(url)
    d0 = plugins_dir()
    d0.mkdir(parents=True, exist_ok=True)
    if data[:2] == b"PK":
        name = _install_zip(data, url)
    else:
        fname = url.split("?")[0].rstrip("/").split("/")[-1]
        if not fname.endswith(".py") or not NAME_RE.match(fname[:-3]):
            raise SunError("o link deve apontar para um .py com nome válido (ex: meu_plugin.py) ou para um .zip")
        (d0 / fname).write_bytes(data)
        name = fname[:-3]
    reg = _load_registry()
    reg[name] = src
    _save_registry(reg)
    return name


def _clean_name(top):
    """repo-main -> repo, meu-plugin-master -> meu_plugin"""
    n = re.sub(r"-(main|master)$", "", top).replace("-", "_").replace(".", "_")
    return n if NAME_RE.match(n) else None


def _install_zip(data, url=""):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise SunError("zip inválido")
    names = z.namelist()
    tops = set()
    for info in z.infolist():
        p = Path(info.filename)
        if p.is_absolute() or ".." in p.parts:
            raise SunError("zip inválido (caminho perigoso)")
        tops.add(p.parts[0])
    if sum(i.file_size for i in z.infolist()) > 4 * MAX_BYTES:
        raise SunError("zip descompactado grande demais")
    if len(tops) != 1:
        raise SunError("o zip deve conter uma única pasta (nome_do_plugin/)")
    top = tops.pop()
    name = _clean_name(top)
    if not name or f"{top}/__init__.py" not in names:
        raise SunError("a pasta do plugin precisa ter nome válido e um __init__.py")
    dest = plugins_dir() / name
    if dest.exists():
        shutil.rmtree(dest)
    for info in z.infolist():
        rel = Path(info.filename).relative_to(top)
        if not rel.parts:
            continue
        target = dest / rel
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(info))
    return name
