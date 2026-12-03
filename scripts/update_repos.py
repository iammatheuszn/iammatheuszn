from __future__ import annotations

import json
import os
import sys
from urllib import error, request

API = "https://api.github.com"
OWNER = os.environ.get("GH_OWNER") or "iammatheuszn"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
README = os.environ.get("README_PATH") or "README.md"
START = "<!-- REPOS-PUBLICOS:START -->"
END = "<!-- REPOS-PUBLICOS:END -->"
EXCLUDE = {"iammatheuszn"}
SORT = (os.environ.get("SORT") or "created").strip().lower()
UA = "iammatheuszn-profile-readme"


def api(path):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": UA,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    req = request.Request(API + path, headers=headers)
    try:
        with request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:200]
        raise SystemExit(f"erro HTTP {exc.code} em {path}: {detail}")
    except (error.URLError, TimeoutError, OSError) as exc:
        raise SystemExit(f"erro de rede em {path}: {exc}")


def repos_publicos():
    itens = []
    pagina = 1
    while True:
        lote = api(f"/users/{OWNER}/repos?per_page=100&page={pagina}&type=owner")
        if not lote:
            break
        itens.extend(lote)
        if len(lote) < 100:
            break
        pagina += 1
    return [
        r for r in itens
        if not r.get("private")
        and not r.get("fork")
        and r.get("name", "").lower() not in {e.lower() for e in EXCLUDE}
    ]


def linguagem(repo):
    nome = repo.get("name")
    try:
        dados = api(f"/repos/{OWNER}/{nome}/languages")
    except SystemExit:
        dados = {}
    if dados:
        return max(dados.items(), key=lambda kv: kv[1])[0]
    return repo.get("language") or "-"


def chave(par):
    if SORT == "name":
        return par[0].lower()
    if SORT == "updated":
        return par[1].get("pushed_at") or ""
    return par[1].get("created_at") or ""


def bloco():
    repos = repos_publicos()
    ordenados = sorted(((r["name"], r) for r in repos), key=chave)
    if SORT != "name":
        ordenados = ordenados
    linhas = []
    for nome, repo in ordenados:
        linhas.append(
            f"- [{nome}](https://github.com/{OWNER}/{nome}) — {linguagem(repo)}"
        )
    return START + "\n" + "\n".join(linhas) + "\n" + END


def main() -> int:
    with open(README, "r", encoding="utf-8") as fh:
        texto = fh.read()
    if START not in texto or END not in texto:
        raise SystemExit(f"marcadores ausentes em {README}: {START} / {END}")
    inicio = texto.index(START)
    fim = texto.index(END) + len(END)
    novo = texto[:inicio] + bloco() + texto[fim:]
    if novo == texto:
        print("README ja esta atualizado.")
        return 0
    if "--dry-run" in sys.argv:
        print(novo[inicio:fim] if False else bloco())
        return 0
    with open(README, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(novo)
    print("README atualizado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
