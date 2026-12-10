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
LINHA = re.compile(
    r"^- \[(?P<nome>[^\]]+)\]\((?P<url>https://github\.com/[^)]+)\)"
    r"\s*[\u2014\u2013-]\s*(?P<lang>.+?)\s*$"
)


def api(path: str, *, soft: bool = False):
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
        if soft and exc.code == 404:
            return None
        raise SystemExit(f"erro HTTP {exc.code} em {path}: {detail}")
    except (error.URLError, TimeoutError, OSError) as exc:
        raise SystemExit(f"erro de rede em {path}: {exc}")


def api_optional(path: str):
    """(dados, erro). dados None + erro None significa 404 (nao existe/nao publico)."""
    try:
        return api(path, soft=True), None
    except SystemExit as exc:
        return None, str(exc)


def repos_publicos() -> list[dict]:
    itens: list[dict] = []
    pagina = 1
    while True:
        lote = api(f"/users/{OWNER}/repos?per_page=100&page={pagina}&type=owner")
        if not isinstance(lote, list):
            raise SystemExit(
                "abortado: a API nao devolveu uma lista de repositorios. Nada foi gravado."
            )
        itens.extend(lote)
        if len(lote) < 100:
            break
        pagina += 1
    excluidos = {e.lower() for e in EXCLUDE}
    return [
        r
        for r in itens
        if not r.get("private")
        and not r.get("fork")
        and r.get("name", "").lower() not in excluidos
    ]


def linguagem(repo: dict, anterior: str | None) -> str:
    atual = (repo.get("language") or "").strip()
    if atual:
        return atual
    try:
        dados = api(f"/repos/{OWNER}/{repo['name']}/languages")
    except SystemExit:
        return anterior or "-"
    if isinstance(dados, dict) and dados:
        return max(dados.items(), key=lambda kv: kv[1])[0]
    return anterior or "-"


def chave(repo: dict):
    if SORT == "name":
        return repo.get("name", "").lower()
    if SORT == "updated":
        return repo.get("pushed_at") or ""
    return repo.get("created_at") or ""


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


def flag(nome: str, env: str) -> bool:
    return f"--{nome}" in sys.argv or os.environ.get(env) == "1"


def conferir(texto, origem):
    if flag("allow-mojibake", "ALLOW_MOJIBAKE"):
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


def ler_bloco(texto: str) -> list[tuple[str, str, str]]:
    """Le as entradas que ja estao no README: (nome, url, linguagem)."""
    ini = texto.index(START) + len(START)
    fim = texto.index(END)
    entradas = []
    for linha in texto[ini:fim].splitlines():
        m = LINHA.match(linha.strip())
        if m:
            entradas.append((m.group("nome"), m.group("url"), m.group("lang")))
    return entradas


def verificar(antigas, atuais: dict[str, str], relatorio: list[str]) -> set[str]:
    """Confere cada entrada do README contra o estado atual da conta."""
    renomeados: set[str] = set()
    for nome, _url, lang in antigas:
        if nome in atuais:
            if atuais[nome] != lang:
                relatorio.append(f"linguagem: {nome} — {lang} → {atuais[nome]}")
            continue
        info, erro = api_optional(f"/repos/{OWNER}/{nome}")
        if erro:
            relatorio.append(f"nao verificado: {nome} ({erro})")
            continue
        if info is None:
            relatorio.append(f"removido: {nome} (nao existe mais ou deixou de ser publico)")
            continue
        if info.get("private") or info.get("fork"):
            relatorio.append(f"removido: {nome} (virou privado ou fork)")
            continue
        novo_nome = info.get("name") or ""
        if novo_nome and novo_nome != nome:
            relatorio.append(f"renomeado: {nome} → {novo_nome}")
            renomeados.add(novo_nome)
        else:
            relatorio.append(f"removido: {nome} (fora dos repositorios proprios)")
    return renomeados


def bloco(repos: list[dict], atuais: dict[str, str]) -> str:
    linhas = [
        f"- [{r['name']}](https://github.com/{OWNER}/{r['name']}) — {atuais[r['name']]}"
        for r in repos
    ]
    return "\n".join([START, *linhas, END])


def publicar(relatorio: list[str], total: int, mudou: bool) -> None:
    for linha in relatorio:
        print(linha)
    print(f"{total} repositorio(s) publico(s) na lista.")
    caminho = os.environ.get("GITHUB_STEP_SUMMARY")
    if not caminho:
        return
    with open(caminho, "a", encoding="utf-8") as fh:
        fh.write("### repos públicos\n\n")
        if relatorio:
            for linha in relatorio:
                fh.write(f"- {linha}\n")
        else:
            fh.write("- nenhuma mudanca\n")
        fh.write(f"\n{total} repositorio(s) na lista.")
        fh.write(" README atualizado." if mudou else " README ja estava atualizado.")
        fh.write("\n")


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

    antigas = ler_bloco(texto)
    repos = repos_publicos()
    if not repos and antigas and not flag("allow-empty", "ALLOW_EMPTY"):
        raise SystemExit(
            "abortado: a API devolveu 0 repositorios publicos, mas o README tem "
            f"{len(antigas)} entrada(s). Isso normalmente e falha/lentidao da API, "
            "entao nada foi gravado. Use --allow-empty se a conta estiver mesmo vazia."
        )

    langs_antigas = {nome: lang for nome, _url, lang in antigas}
    atuais = {r["name"]: linguagem(r, langs_antigas.get(r["name"])) for r in repos}

    relatorio: list[str] = []
    renomeados = verificar(antigas, atuais, relatorio)
    for nome in sorted((n for n in atuais if n not in langs_antigas), key=str.lower):
        if nome not in renomeados:
            relatorio.append(f"adicionado: {nome} ({atuais[nome]})")

    ordenados = sorted(repos, key=lambda r: (chave(r), r["name"].lower()))
    novo_bloco = bloco(ordenados, atuais)
    conferir(novo_bloco, "bloco gerado")

    inicio = texto.index(START)
    fim = texto.index(END) + len(END)
    novo = texto[:inicio] + novo_bloco + texto[fim:]

    if "--dry-run" in sys.argv:
        print(novo_bloco)
        publicar(relatorio, len(atuais), False)
        return 0

    if novo == texto:
        publicar(relatorio, len(atuais), False)
        return 0

    with open(README, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(novo)
    publicar(relatorio, len(atuais), True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
