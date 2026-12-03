from __future__ import annotations

import json
import os
import re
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
MOJIBAKE = re.compile(r"[\u00c2-\u00f4][\u0080-\u00bf]")
ALLOW_MOJIBAKE = "--allow-mojibake" in sys.argv or os.environ.get("ALLOW_MOJIBAKE") == "1"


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


def mojibake(texto):
    achados = []
    for m in MOJIBAKE.finditer(texto):
        par = m.group(0)
        try:
            if len(par.encode("latin-1").decode("utf-8")) != 1:
                continue
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        achados.append(par)
    return achados


def conferir(texto, origem):
    if ALLOW_MOJIBAKE:
        return
    achados = mojibake(texto)
    if not achados:
        return
    amostra = ", ".join(sorted(set(achados))[:6])
    raise SystemExit(
        f"abortado: {origem} tem {len(achados)} sequencia(s) de mojibake "
        f"(ex: {amostra}). O arquivo precisa estar em UTF-8. "
        "Nada foi gravado. Use --allow-mojibake se for proposital."
    )


def bloco(repos):
    ordenados = sorted(((r["name"], r) for r in repos), key=chave)
    linhas = []
    for nome, repo in ordenados:
        linhas.append(
            f"- [{nome}](https://github.com/{OWNER}/{nome}) — {linguagem(repo)}"
        )
    return START + "\n" + "\n".join(linhas) + "\n" + END


def main() -> int:
    try:
        with open(README, "rb") as fh:
            cru = fh.read()
    except OSError as exc:
        raise SystemExit(f"erro ao ler {README}: {exc}")
    try:
        texto = cru.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"abortado: {README} nao e UTF-8 valido ({exc}). Nada foi gravado.")

    if START not in texto or END not in texto:
        raise SystemExit(f"marcadores ausentes em {README}: {START} / {END}")

    conferir(texto, README)
    novo_bloco = bloco(repos_publicos())
    conferir(novo_bloco, "bloco gerado")

    inicio = texto.index(START)
    fim = texto.index(END) + len(END)
    novo = texto[:inicio] + novo_bloco + texto[fim:]

    if novo == texto:
        print("README ja esta atualizado.")
        return 0
    if "--dry-run" in sys.argv:
        print(novo_bloco)
        return 0
    with open(README, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(novo)
    print("README atualizado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
