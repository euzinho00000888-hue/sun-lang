#!/usr/bin/env bash
# Cria o repositório público "sun" no seu GitHub e envia tudo.
# Requer: git e gh (GitHub CLI). Rode:  bash publicar.sh
set -e
cd "$(dirname "$0")"

command -v git >/dev/null || { echo "Instale o git primeiro."; exit 1; }
command -v gh  >/dev/null || { echo "Instale o gh (GitHub CLI) primeiro."; exit 1; }

gh auth status >/dev/null 2>&1 || gh auth login

USUARIO="$(gh api user -q .login)"
echo "Usuário do GitHub: $USUARIO"

# troca o USUARIO pelo seu nome de usuário real
sed -i.bak "s/USUARIO/$USUARIO/g" pyproject.toml README.md sunlang/__init__.py
rm -f pyproject.toml.bak README.md.bak sunlang/__init__.py.bak

[ -d .git ] || git init -b main
git add -A
git commit -m "Sun: pacote pip e comando sun" || true

if git remote get-url origin >/dev/null 2>&1; then
  git push -u origin main
else
  gh repo create sun-lang --public --source=. --remote=origin --push
fi

echo
echo "Pronto! Instale com:"
echo "  pip install git+https://github.com/$USUARIO/sun-lang.git"
