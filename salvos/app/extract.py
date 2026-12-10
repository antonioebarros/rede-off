"""Baixa uma página, extrai o texto principal, limpa o HTML e guarda as imagens.

Nada daqui executa o conteúdo da página: o HTML passa por uma lista de tags permitidas,
os atributos são filtrados e as imagens viram arquivos locais (por isso dá para ler offline).
"""
import hashlib
import ipaddress
import os
import re
import socket
import urllib.parse
from dataclasses import dataclass, field

import httpx
from lxml import html as lh
from lxml_html_clean import Cleaner
from readability import Document

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
MAX_HTML = 6 * 1024 * 1024
MAX_IMG = 8 * 1024 * 1024
MAX_IMGS = 40
MAX_IMG_TOTAL = 40 * 1024 * 1024
MIN_WORDS = 40


class SalvarErro(Exception):
    """Erro com mensagem pronta para mostrar ao usuário."""


@dataclass
class Article:
    title: str
    site: str
    byline: str
    excerpt: str
    text: str
    html: str
    words: int
    minutes: int
    final_url: str
    image: str = ""  # nome do arquivo da miniatura (em images), se houver
    images: dict = field(default_factory=dict)  # nome do arquivo -> bytes


# ---------- segurança: só sites da internet, nunca a sua rede ----------
OUTBOUND_PROXY = os.environ.get("OUTBOUND_PROXY", "")


def check_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise SalvarErro("Use um endereço que comece com http:// ou https://")
    host = parts.hostname
    if parts.username is not None or parts.password is not None:
        raise SalvarErro("Endereços com credenciais são recusados.")
    if OUTBOUND_PROXY:
        return  # o proxy valida o destino e estabelece a conexão
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise SalvarErro(f"Não consegui encontrar o site “{host}”. Confira o endereço e a conexão.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            raise SalvarErro("Esse endereço aponta para dentro da sua própria rede, então foi bloqueado "
                             "por segurança.")


def _get(client, url, limit):
    """GET com limite de tamanho; confere cada redirecionamento."""
    for _ in range(6):
        check_url(url)
        try:
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    loc = r.headers.get("location")
                    if not loc:
                        raise SalvarErro("O site mandou um redirecionamento inválido.")
                    url = urllib.parse.urljoin(str(r.url), loc)
                    continue
                if r.status_code >= 400:
                    raise SalvarErro(f"O site respondeu com erro {r.status_code}.")
                try:
                    if int(r.headers.get("content-length") or 0) > limit:
                        raise SalvarErro("Esse arquivo é grande demais.")
                except ValueError:
                    pass
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > limit:
                        raise SalvarErro("Esse arquivo é grande demais.")
                ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
                return str(r.url), ctype, bytes(buf), r.headers
        except httpx.TimeoutException:
            raise SalvarErro("O site demorou demais para responder.")
        except httpx.HTTPError:
            raise SalvarErro("Não consegui baixar essa página (conexão recusada ou interrompida).")
    raise SalvarErro("Redirecionamentos demais.")


def _decode(raw, headers):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    m = re.search(r"charset=([\w-]+)", headers.get("content-type", ""), re.I)
    enc = m.group(1) if m else None
    if not enc:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", raw[:4096], re.I)
        enc = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    try:
        return raw.decode(enc, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


# ---------- imagens ----------

def _sniff(data):
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None  # SVG e o resto ficam de fora de propósito


def _best_from_srcset(srcset):
    best, best_n = None, -1.0
    for part in srcset.split(","):
        bits = part.strip().split()
        if not bits:
            continue
        n = 1.0
        if len(bits) > 1:
            try:
                n = float(bits[1].rstrip("wx"))
            except ValueError:
                pass
        if n > best_n:
            best, best_n = bits[0], n
    return best


def _img_candidates(img):
    for attr in ("data-src", "data-original", "data-lazy-src", "data-lazy", "src"):
        v = (img.get(attr) or "").strip()
        if v and not v.startswith("data:"):
            yield v
    for attr in ("data-srcset", "srcset"):
        v = _best_from_srcset(img.get(attr) or "")
        if v and not v.startswith("data:"):
            yield v


def _drop(el):
    el.drop_tree()  # remove o elemento e preserva o texto que vem depois dele


class _Images:
    def __init__(self, client, base_url, item_id):
        self.client, self.base, self.item_id = client, base_url, item_id
        self.files, self.by_url, self.total = {}, {}, 0

    def fetch(self, url):
        """Baixa uma imagem e devolve o nome local (ou None se não deu)."""
        url = urllib.parse.urljoin(self.base, url)
        if url in self.by_url:
            return self.by_url[url]
        name = None
        if len(self.files) < MAX_IMGS and self.total < MAX_IMG_TOTAL:
            try:
                _, _, data, _ = _get(self.client, url, MAX_IMG)
                ext = _sniff(data)
                if ext and data:
                    name = hashlib.sha1(url.encode()).hexdigest()[:12] + ext
                    self.files[name] = data
                    self.total += len(data)
            except SalvarErro:
                name = None
        self.by_url[url] = name
        return name


# ---------- limpeza do HTML ----------

ALLOWED_TAGS = {
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "a", "img", "ul", "ol", "li", "dl", "dt", "dd",
    "blockquote", "q", "cite", "pre", "code", "kbd", "samp", "em", "strong", "b", "i", "u", "s", "small",
    "mark", "del", "ins", "sub", "sup", "abbr", "span", "div", "section", "article", "figure", "figcaption",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption", "details", "summary",
}
KILL_TAGS = {"script", "style", "noscript", "iframe", "object", "embed", "svg", "math", "canvas", "audio",
             "video", "form", "button", "input", "select", "textarea", "template", "link", "meta"}

CLEANER = Cleaner(
    scripts=True, javascript=True, comments=True, style=True, inline_style=True,
    processing_instructions=True, embedded=True, frames=True, forms=True,
    annoying_tags=False, remove_unknown_tags=False,
    kill_tags=KILL_TAGS, allow_tags=ALLOWED_TAGS,
    safe_attrs_only=True, safe_attrs=frozenset({"href", "src", "alt", "title", "colspan", "rowspan"}),
)


def _norm(t):
    return re.sub(r"\W+", " ", t.lower()).strip()


def _strip_leading_title(frag, title):
    """O leitor já mostra o título: tira o mesmo título repetido no começo do texto."""
    wanted = _norm(title)
    for h in frag.iter("h1", "h2"):
        got = _norm(h.text_content())
        before = " ".join(frag.text_content().split()).find(" ".join(h.text_content().split()))
        if got and len(got) > 8 and (got in wanted or wanted in got) and 0 <= before < 300:
            h.drop_tree()
        return  # só olha o primeiro título


def _meta(doc, *keys):
    for k in keys:
        for v in doc.xpath(f'//meta[@property="{k}" or @name="{k}"]/@content'):
            if v.strip():
                return " ".join(v.split())
    return ""


def fetch_article(url, item_id):
    with httpx.Client(proxy=OUTBOUND_PROXY or None, trust_env=False, follow_redirects=False, timeout=httpx.Timeout(15.0, connect=8.0),
                      headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
                               "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"}) as client:
        final_url, ctype, raw, headers = _get(client, url, MAX_HTML)
        if ctype and ctype not in ("text/html", "application/xhtml+xml", "text/plain"):
            raise SalvarErro(f"Isso não é uma página de texto ({ctype}). O Salvos guarda artigos e páginas.")
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", _decode(raw, headers))
        if not text.strip():
            raise SalvarErro("A página veio vazia.")

        try:
            page = lh.document_fromstring(text)
            doc = Document(text, url=final_url)
            title = (doc.short_title() or doc.title() or "").strip()
            frag = lh.fragment_fromstring(doc.summary(html_partial=True), create_parent="div")
        except Exception:
            raise SalvarErro("Não consegui ler o conteúdo dessa página.")

        site = _meta(page, "og:site_name") or (urllib.parse.urlsplit(final_url).hostname or "").removeprefix("www.")
        byline = _meta(page, "author", "article:author")[:120]
        if byline.startswith("http"):
            byline = ""
        title = _meta(page, "og:title") if (not title or title == "[no-title]") else title
        title = (title or site or final_url)[:300]

        frag.make_links_absolute(final_url, resolve_base_href=False)

        # imagens: baixa tudo agora, para ler offline depois
        imgs = _Images(client, final_url, item_id)
        for img in list(frag.iter("img")):
            name = next((n for n in (imgs.fetch(c) for c in _img_candidates(img)) if n), None)
            if not name:
                _drop(img)
                continue
            img.set("src", f"/media/{item_id}/{name}")
            for a in ("srcset", "data-srcset"):
                img.attrib.pop(a, None)
        names = [el.get("src").rsplit("/", 1)[1] for el in frag.iter("img")]
        thumb = names[0] if names else ""
        if not thumb:
            og = _meta(page, "og:image", "twitter:image")
            thumb = (imgs.fetch(og) or "") if og else ""

    CLEANER(frag)
    _strip_leading_title(frag, title)

    for a in frag.iter("a"):
        href = (a.get("href") or "").strip()
        if urllib.parse.urlsplit(href).scheme not in ("http", "https", "mailto"):
            a.attrib.pop("href", None)
        else:
            a.set("target", "_blank")
            a.set("rel", "noopener noreferrer")

    plain = " ".join(frag.text_content().split())
    words = len(plain.split())
    if words < MIN_WORDS:
        raise SalvarErro("Não achei texto suficiente nessa página (ela pode precisar de JavaScript ou de login).")
    excerpt = plain[:240].rsplit(" ", 1)[0] + ("…" if len(plain) > 240 else "")
    body = re.sub(r"^<div>|</div>$", "", lh.tostring(frag, encoding="unicode").strip())
    return Article(title=title, site=site, byline=byline, excerpt=excerpt, text=plain, html=body, words=words,
                   minutes=max(1, round(words / 220)), final_url=final_url, image=thumb, images=imgs.files)
