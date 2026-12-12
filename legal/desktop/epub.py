"""Leitura da ordem, dos capítulos e das imagens internas de um EPUB."""
from dataclasses import dataclass
from html import escape
from html.parser import HTMLParser
import posixpath
import re
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile


MAX_TEXT = 6 * 1024 * 1024
MAX_IMAGE = 8 * 1024 * 1024
IMG_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def target(reference, origin):
    """Resolve URL do livro dentro do ZIP. Os destinos externos ficam sem ação."""
    try:
        url = urlsplit(reference)
    except ValueError:
        return None
    if url.scheme or url.netloc or url.path.startswith("/"):
        return None
    path = posixpath.normpath(posixpath.join(posixpath.dirname(origin), unquote(url.path))) if url.path else origin
    if path in ("", ".", "..") or path.startswith("../") or "\\" in path or "\x00" in path:
        return None
    return path, unquote(url.fragment)


def reader_url(path, anchor):
    return f"ebook:/{quote(path, safe='/')}" + (f"#{quote(anchor)}" if anchor else "")


class ChapterMarkup(HTMLParser):
    BLOCKED = {"head", "script", "style", "iframe", "object", "svg", "math", "title", "video", "audio"}
    ALLOWED = {
        "h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "span", "blockquote", "pre", "code",
        "strong", "b", "em", "i", "u", "del", "sub", "sup", "ul", "ol", "li",
        "dl", "dt", "dd", "table", "tbody", "tr", "td", "th", "img", "a", "br", "hr",
    }
    VOID = {"img", "br", "hr"}

    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.output = []
        self.blocked = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCKED:
            self.blocked.append(tag)
        if self.blocked or tag not in self.ALLOWED:
            return
        values = dict(attrs)
        if anchor := (values.get("id") or values.get("name")):
            self.output.append(f'<a name="{escape(anchor, quote=True)}"></a>')
        if tag in {"img", "a"}:
            key = "src" if tag == "img" else "href"
            uri = target(values.get(key) or "", self.path) if values.get(key) else None
            if uri and (tag != "img" or posixpath.splitext(uri[0])[1].lower() in IMG_TYPES):
                self.output.append(f'<{tag} {key}="{reader_url(*uri)}">')
                return
            if tag == "img":
                self.output.append(escape(values.get("alt") or ""))
                return
        self.output.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if self.blocked:
            if tag == self.blocked[-1]:
                self.blocked.pop()
        elif tag in self.ALLOWED and tag not in self.VOID:
            self.output.append(f"</{tag}>")

    def handle_data(self, text):
        if not self.blocked:
            self.output.append(escape(text))


@dataclass(frozen=True)
class Chapter:
    index: int
    path: str
    title: str


class Epub:
    def __init__(self, source):
        self.zip = ZipFile(source)
        try:
            self._load()
        except BaseException:
            self.close()
            raise

    def close(self):
        self.zip.close()

    def read(self, path, limit):
        entry = self.zip.getinfo(path)
        if entry.file_size > limit:
            raise ValueError("Uma parte do EPUB excede o limite do leitor.")
        return self.zip.read(entry)

    def xml(self, path):
        return ET.fromstring(self.read(path, MAX_TEXT))

    def _load(self):
        root = self.xml("META-INF/container.xml")
        package_path = next((item.get("full-path") for item in root.iter() if local_name(item.tag) == "rootfile"), None)
        if not package_path:
            raise ValueError("O EPUB não informa o manifesto.")
        package = self.xml(package_path)
        manifest = next((node for node in package if local_name(node.tag) == "manifest"), None)
        spine = next((node for node in package if local_name(node.tag) == "spine"), None)
        if manifest is None or spine is None:
            raise ValueError("O EPUB não informa os capítulos.")
        self.spine_step = (list(package).index(spine) + 1) * 2
        items = {node.get("id"): node for node in manifest}
        labels = self._labels(manifest, items.get(spine.get("toc")), package_path)
        self.chapters = []
        for index, ref in enumerate(spine):
            item = items.get(ref.get("idref"))
            if item is None or item.get("media-type") not in {"application/xhtml+xml", "text/html"}:
                continue
            uri = target(item.get("href", ""), package_path)
            if uri and uri[0] != package_path and uri[0] in self.zip.NameToInfo:
                self.chapters.append(Chapter(index, uri[0], labels.get(uri[0], f"Capítulo {len(self.chapters) + 1}")))
        if not self.chapters:
            raise ValueError("Nenhum capítulo de texto foi encontrado neste EPUB.")

    def _labels(self, manifest, ncx, package):
        nav = next((node for node in manifest if "nav" in node.get("properties", "").split()), ncx)
        if nav is None or not (uri := target(nav.get("href", ""), package)):
            return {}
        path = uri[0]
        try:
            doc = self.xml(path)
        except (ET.ParseError, KeyError, ValueError):
            return {}
        toc = next((n for n in doc.iter() if local_name(n.tag) == "nav"
                    and "toc" in n.get("{http://www.idpf.org/2007/ops}type", "").split()), doc)
        labels = {}
        for node in toc.iter():
            name = local_name(node.tag)
            if name == "a":
                href, label = node.get("href"), "".join(node.itertext()).strip()
            elif name == "navPoint":
                content = next((c for c in node if local_name(c.tag) == "content"), None)
                text = next((c for c in node if local_name(c.tag) == "navLabel"), None)
                href = content.get("src") if content is not None else None
                label = "".join(text.itertext()).strip() if text is not None else ""
            else:
                continue
            if href and label and (destination := target(href, path)):
                labels.setdefault(destination[0], label)
        return labels

    def html(self, chapter):
        raw = self.read(chapter.path, MAX_TEXT)
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        reader = ChapterMarkup(chapter.path)
        reader.feed(raw.decode(encoding, errors="replace"))
        reader.close()
        return "".join(reader.output)

    def cfi(self, chapter):
        return f"epubcfi(/{self.spine_step}/{2 * (chapter.index + 1)}!/4)"

    def from_cfi(self, value):
        match = re.match(r"epubcfi\(/\d+(?:\[[^\]]*\])?/(\d+)", value or "")
        if match:
            spine_index = int(match[1]) // 2 - 1
            return next((i for i, chapter in enumerate(self.chapters) if chapter.index == spine_index), 0)
        return 0
