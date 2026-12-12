"""Cliente assíncrono do Lêgal, com sessão em memória e sem cache em disco."""
import json
import os
from pathlib import Path
from urllib.parse import quote, urlencode

from PySide6.QtCore import QByteArray, QObject, QSettings, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkCookieJar, QNetworkProxy, QNetworkReply, QNetworkRequest


MAX_BOOK = 160 * 1024 * 1024
MAX_COVER = 4 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024


def default_server():
    env = Path(os.environ.get("LEGAL_DESKTOP_SERVICE_ENV", Path(__file__).resolve().parents[1] / ".env"))
    try:
        for line in env.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "LIVREX_PORT":
                port = value.strip().strip("'\"")
                if port.isascii() and port.isdecimal() and 1 <= int(port) <= 65535:
                    return f"http://127.0.0.1:{port}"
    except OSError:
        pass
    return "http://127.0.0.1:8100"


class SessionCookies(QNetworkCookieJar):
    def clear(self):
        self.setAllCookies([])


class Client(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self.cookies = SessionCookies(self.network)
        self.network.setCookieJar(self.cookies)
        self.url = ""
        self.pending = set()
        try:
            self.set_server(QSettings().value("server", default_server(), type=str))
        except ValueError:
            self.set_server(default_server())

    @staticmethod
    def validate_server(value):
        url = QUrl(value.strip())
        if (url.scheme() not in {"http", "https"} or not url.host() or url.userInfo()
                or url.path() not in {"", "/"} or url.hasQuery() or url.hasFragment()):
            raise ValueError("Informe o endereço do servidor, por exemplo http://legal.lab.")
        url.setPath("")
        return url.toString()

    def set_server(self, value):
        address = self.validate_server(value)
        for reply in self.pending.copy():
            reply.abort()
        self.cookies.clear()
        self.url = address
        return self.url

    def request(self, path, callback, *, method="GET", body=None, limit=MAX_JSON, raw=False):
        request = QNetworkRequest(QUrl.fromEncoded((self.url + path).encode("utf-8")))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(15_000 if limit == MAX_BOOK else 7_000)
        if body is not None:
            request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        payload = QByteArray(json.dumps(body).encode("utf-8")) if body is not None else QByteArray()
        reply = self.network.sendCustomRequest(request, method.encode("ascii"), payload)
        reply.setReadBufferSize(512 * 1024)
        self.pending.add(reply)
        data = QByteArray()
        exceeded = False

        def read():
            nonlocal exceeded
            if not reply.bytesAvailable():
                return
            chunk = reply.readAll()
            if data.size() + chunk.size() > limit:
                exceeded = True
                reply.abort()
            elif not exceeded:
                data.append(chunk)

        def finished():
            read()
            self.pending.discard(reply)
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            network_error = reply.error()
            reply.deleteLater()
            if exceeded:
                callback(None, "O arquivo excede o limite desta visualização.", status)
                return
            if status in (401, 403, 404, 409, 429):
                try:
                    detail = json.loads(bytes(data)).get("detail")
                except (ValueError, AttributeError):
                    detail = None
                callback(None, detail if isinstance(detail, str) else "Item indisponível no servidor.", status)
                return
            if network_error != QNetworkReply.NetworkError.NoError or not status or not 200 <= status < 300:
                callback(None, "Não foi possível acessar o Lêgal. Confira se o servidor está ligado.", status)
                return
            try:
                value = data if raw else json.loads(bytes(data))
            except (ValueError, UnicodeError):
                callback(None, "O servidor retornou uma resposta inválida.", status)
                return
            callback(value, None, status)

        reply.readyRead.connect(read)
        reply.finished.connect(finished)
        return reply

    def json(self, path, callback, *, query=None, method="GET", body=None):
        return self.request(path + ("?" + urlencode(query) if query else ""), callback, method=method, body=body)

    def cover(self, path, callback):
        return self.request("/covers/" + quote(path, safe="/"), callback, raw=True, limit=MAX_COVER)

    def book(self, path, callback):
        return self.request("/files/" + quote(path, safe="/"), callback, raw=True, limit=MAX_BOOK)
