"""Guarda de entrada: anti DNS-rebinding e anti-CSRF, sem mexer no front-end.

- Host: só atende por localhost, *.localhost, lab, *.lab, IPs e o que estiver em <PREFIXO>_HOSTS
  (lista separada por vírgula). Isso impede que um site da internet, apontando o próprio
  domínio para 127.0.0.1, converse com este serviço.
- Origin: em POST/PUT/PATCH/DELETE, se o navegador mandar Origin, ele precisa ser igual ao
  Host da requisição. Um site qualquer aberto no navegador não consegue mais disparar ações
  (apagar, reescanear...). Apps nativos e curl não mandam Origin e continuam funcionando.

ASGI puro (não BaseHTTPMiddleware): não atrapalha o streaming de vídeo/áudio.
"""
import ipaddress
import os
import urllib.parse

from starlette.responses import PlainTextResponse

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class Guard:
    def __init__(self, app, names=(), env_prefix=""):
        self.app = app
        self.names = {n.lower() for n in names}
        extra = os.environ.get(f"{env_prefix}_HOSTS", "") if env_prefix else ""
        self.extra = {h.strip().lower() for h in extra.split(",") if h.strip()}

    def _host_ok(self, host_header: str) -> bool:
        host = (urllib.parse.urlsplit("//" + host_header).hostname or "").lower()
        if not host:
            return False
        try:
            ipaddress.ip_address(host)
            return True
        except ValueError:
            pass
        return (host == "localhost" or host.endswith(".localhost")
                or host == "lab" or host.endswith(".lab")
                or host in self.names or host in self.extra)

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = headers.get("host", "")
        problem = None
        if not self._host_ok(host):
            problem = (421, "Endereço não permitido.")
        elif scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            origin = headers.get("origin")
            if origin is not None and urllib.parse.urlsplit(origin).netloc.lower() != host.lower():
                problem = (403, "Pedido de outro site recusado.")
            elif origin is None and headers.get("sec-fetch-site") == "cross-site":
                problem = (403, "Pedido de outro site recusado.")
        if problem and scope["type"] == "http":
            return await PlainTextResponse(problem[1], status_code=problem[0])(scope, receive, send)
        if problem:  # websocket
            return await send({"type": "websocket.close", "code": 1008})
        return await self.app(scope, receive, send)
