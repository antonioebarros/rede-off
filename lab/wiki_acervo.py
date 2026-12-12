"""Configuração e diagnóstico do acervo local do Wiki."""

import os
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

WIKI = Path(__file__).resolve().parents[1] / "wiki"


def configuracao(pasta: Path) -> dict[str, str]:
    valores = {}
    env_file = pasta / ".env"
    if env_file.is_file():
        for linha in env_file.read_text(encoding="utf-8").splitlines():
            chave, separador, valor = linha.partition("=")
            if not separador or chave.lstrip().startswith("#"):
                continue
            valor = valor.strip()
            if valor.startswith(("'", '"')):
                valor = valor[1:].partition(valor[0])[0]
            else:
                valor = re.split(r"\s+#", valor, maxsplit=1)[0].rstrip()
            valores[chave.strip()] = valor
    return {chave: os.environ.get(chave, valores.get(chave, "")) or padrao
            for chave, padrao in (("WIKI_DIR", "./acervo"), ("WIKI_PORT", "8150"),
                                  ("WIKI_BIND", "127.0.0.1"))}


def diretorio(pasta: Path) -> Path:
    caminho = pasta / configuracao(pasta)["WIKI_DIR"]
    if not caminho.is_dir():
        raise ValueError(f"Pasta do acervo indisponível: {caminho}. Monte o HD ou ajuste WIKI_DIR em wiki/.env.")
    return caminho


def arquivos(pasta: Path) -> list[Path]:
    caminho = diretorio(pasta)
    zim = sorted(p for p in caminho.glob("*.zim")
                 if p.is_file() and p.stat().st_size > 0 and os.access(p, os.R_OK))
    if not zim:
        raise ValueError(f"Nenhum arquivo .zim legível e não vazio em {caminho}. Confira o acervo em WIKI_DIR.")
    return zim


def resumo(pasta: Path) -> str:
    try:
        zim = arquivos(pasta)
    except (OSError, ValueError):
        return "Acervo indisponível"
    if len(zim) > 1:
        return f"{len(zim)} arquivos ZIM disponíveis"
    edicao = re.search(r"_(\d{4})-(0[1-9]|1[0-2])\.zim$", zim[0].name)
    if edicao:
        return f"Edição {edicao[2]}/{edicao[1]}"
    return zim[0].stem


def verificar_http(url: str) -> bool:
    try:
        with build_opener(ProxyHandler({})).open(url, timeout=2) as resposta:
            return resposta.status == 200
    except (OSError, URLError):
        return False


def url_local(pasta: Path) -> str:
    cfg = configuracao(pasta)
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(cfg["WIKI_BIND"], cfg["WIKI_BIND"])
    if ":" in host:
        host = f"[{host.strip('[]')}]"
    porta = cfg["WIKI_PORT"]
    if not porta.isascii() or not porta.isdecimal() or not 1 <= int(porta) <= 65535:
        raise ValueError(f"WIKI_PORT inválida: {porta}.")
    return f"http://{host}:{porta}/"


if __name__ == "__main__":
    try:
        acao = sys.argv[1]
        if acao == "pasta":
            print(diretorio(WIKI))
        else:
            zim = arquivos(WIKI)
            if acao == "acervo":
                for arquivo in zim:
                    print(arquivo.name)
    except (OSError, ValueError) as erro:
        sys.exit(str(erro))
