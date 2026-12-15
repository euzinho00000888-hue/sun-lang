# Sun

Linguagem de programação em português (aceita palavras-chave em inglês também), feita em Python.

## Instalar

```bash
pip install git+https://github.com/euzinho00000888-hue/sun-lang.git
```

Precisa do Python 3.8+ e do `git`. Para atualizar depois: `sun atualizar`.

## Usar

```bash
sun                                 # abre o REPL
sun rodar arquivo.sun               # executa um programa  (atalho: sun arquivo.sun)
sun rodar arquivo.sun a b c         # args acessíveis no código com argumentos()
sun verificar arquivo.sun           # só checa a sintaxe
sun novo meuapp                     # cria um projeto com principal.sun
sun exemplos                        # lista exemplos embutidos (sun exemplos hello)
sun info                            # versão, Python e pastas
```

## Plugins

Plugins são código Python: instale só de quem você confia.

```bash
sun instalar plugin https://exemplo.com/meu_plugin.py
sun instalar plugin https://exemplo.com/meu_plugin.zip
sun instalar plugin github:usuario/repo            # zip do repositório (branch main)
sun instalar plugin github:usuario/repo@dev        # outra branch
sun listar plugins
sun atualizar plugin meu_plugin     # ou: sun atualizar plugin todos
sun remover plugin meu_plugin
```

Links `https://github.com/.../blob/main/x.py` também funcionam. Os plugins ficam em
`~/.sun/plugins` (mude com a variável `SUN_HOME`). Uma pasta `plugins/` ao lado do
seu programa também é lida. A Sun já traz dois plugins embutidos: `ola` e `HTTP`.

### Criar um plugin

```bash
sun novo plugin meu_plugin          # gera meu_plugin.py
```

```python
def register(sun):
    @sun.function()
    def saudar(nome):
        return "Olá, " + nome

    sun.constant("versao", "1.0")
```

Na Sun: `importar "meu_plugin"` e depois `meu_plugin.saudar("Ana")`.
Para publicar, suba o `.py` num repositório e compartilhe o link (ou o `github:usuario/repo`).

## Desenvolvimento

```bash
git clone https://github.com/euzinho00000888-hue/sun-lang.git && cd sun-lang
pip install -e .
python tests/testar.py
```
