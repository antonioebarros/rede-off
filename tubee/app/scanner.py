"""Lê a pasta de vídeos e monta a árvore de categorias.

Regra: cada pasta é uma categoria; pasta dentro de pasta é subcategoria.
Os IDs vêm de um hash do caminho relativo, então a URL nunca expõe caminhos
e o servidor só serve arquivos que apareceram no scan.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from . import config, subtitles


def natural_key(text: str) -> list:
    """'aula 2' vem antes de 'aula 10'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", text)]


def normalize(text: str) -> str:
    """Minúsculas e sem acento: 'Estruturas' == 'estruturas', 'ação' == 'acao'."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def make_id(kind: str, rel: str) -> str:
    return hashlib.sha1(f"{kind}:{rel}".encode()).hexdigest()[:12]


@dataclass
class Subtitle:
    id: str
    lang: str    # código para <track srclang>, '' se o arquivo não indica idioma
    label: str   # texto do menu de legendas
    path: Path


@dataclass
class Video:
    id: str
    title: str
    path: Path
    category_id: str
    subtitles: list[Subtitle] = field(default_factory=list)
    size_bytes: int = 0
    ext: str = ""
    temp: bool = False
    private: bool = False


@dataclass
class Category:
    id: str
    name: str
    parent_id: str | None
    videos: list[Video] = field(default_factory=list)
    children: list["Category"] = field(default_factory=list)
    hidden: bool = False  # marcada com .oculto (só existe na visão do cofre aberto)
    temp: bool = False    # vinda da pasta temporária/criptografada extra
    grid_path: Path | None = None
    banner_path: Path | None = None
    total_size_bytes: int = 0

    def total(self) -> int:
        return len(self.videos) + sum(c.total() for c in self.children)

    def all_videos(self) -> list[Video]:
        out = list(self.videos)
        for child in self.children:
            out.extend(child.all_videos())
        return out

    def first_video(self) -> "Video | None":
        """Primeiro vídeo da categoria (ou da primeira subcategoria que tiver um): vira a miniatura do cartão."""
        if self.videos:
            return self.videos[0]
        for child in self.children:
            found = child.first_video()
            if found:
                return found
        return None


_GRID_NAMES = ("grid", "poster", "cover")
_BANNER_NAMES = ("banner", "backdrop", "fanart")


class Library:
    def __init__(self, root: Path, include_hidden: bool = False, extra_root: Path | None = None):
        self.root = root
        self.extra_root = extra_root
        self.include_hidden = include_hidden
        self._lock = threading.Lock()
        self._loaded_at = 0.0
        self.root_cat = Category("root", "Início", None)
        self.categories: dict[str, Category] = {"root": self.root_cat}
        self.videos: dict[str, Video] = {}
        self.subtitles: dict[str, Subtitle] = {}

    def _scan(
        self, folder: Path, cat: Category, cats: dict, vids: dict, subs: dict,
        base_root: Path | None = None, temp: bool = False,
    ) -> None:
        base = base_root or self.root
        try:
            entries = sorted(folder.iterdir(), key=lambda p: natural_key(p.name))
        except OSError:
            return
        sub_files: list[Path] = []
        grid_candidates: dict[str, Path] = {}
        banner_candidates: dict[str, Path] = {}
        total_size = 0
        for p in entries:
            if p.name.startswith(".") or p.is_symlink():
                continue
            rel = p.relative_to(base).as_posix()
            rel_id = f"@extra/{rel}" if temp else rel
            if p.is_dir():
                marked = (p / config.HIDDEN_MARKER).exists()
                if marked and not self.include_hidden:
                    continue  # pasta oculta: nem entra no índice
                child = Category(make_id("d", rel_id), p.name, cat.id, hidden=cat.hidden or marked, temp=temp)
                cats[child.id] = child
                cat.children.append(child)
                self._scan(p, child, cats, vids, subs, base, temp)
                total_size += child.total_size_bytes
            elif p.is_file():
                suf = p.suffix.lower()
                if suf in config.VIDEO_EXTS:
                    try:
                        size_bytes = p.stat().st_size
                    except OSError:
                        size_bytes = 0
                    video = Video(
                        make_id("f", rel_id),
                        p.stem,
                        p,
                        cat.id,
                        size_bytes=size_bytes,
                        ext=suf.lstrip(".").upper(),
                        temp=temp,
                        private=cat.hidden or temp,
                    )
                    cat.videos.append(video)
                    vids[video.id] = video
                    total_size += size_bytes
                elif suf in subtitles.SUB_EXTS:
                    sub_files.append(p)
                elif suf in config.IMAGE_EXTS:
                    stem = p.stem.lower()
                    if stem in _GRID_NAMES and stem not in grid_candidates:
                        grid_candidates[stem] = p
                    elif stem in _BANNER_NAMES and stem not in banner_candidates:
                        banner_candidates[stem] = p

        for name in _GRID_NAMES:
            if name in grid_candidates:
                cat.grid_path = grid_candidates[name]
                break
        for name in _BANNER_NAMES:
            if name in banner_candidates:
                cat.banner_path = banner_candidates[name]
                break
        cat.total_size_bytes += total_size

        # legendas que ficam na mesma pasta, com o mesmo nome do vídeo
        for video in cat.videos:
            if video.temp != temp:
                continue
            for sub_path in sub_files:
                tag = subtitles.tag_for(video.path.stem, sub_path.stem)
                if tag is None:
                    continue
                lang, label = subtitles.describe(tag)
                rel = sub_path.relative_to(base).as_posix()
                rel_id = f"@extra/{rel}" if temp else rel
                sub = Subtitle(make_id("s", rel_id), lang, label, sub_path)
                video.subtitles.append(sub)
                subs[sub.id] = sub

    def refresh(self, force: bool = False) -> None:
        with self._lock:
            if not force and time.time() - self._loaded_at < config.SCAN_TTL:
                return
            root_cat = Category("root", "Início", None)
            cats: dict[str, Category] = {"root": root_cat}
            vids: dict[str, Video] = {}
            subs: dict[str, Subtitle] = {}
            self._scan(self.root, root_cat, cats, vids, subs, self.root, False)
            if self.extra_root and self.extra_root.is_dir():
                self._scan(self.extra_root, root_cat, cats, vids, subs, self.extra_root, True)
            self.root_cat, self.categories, self.videos = root_cat, cats, vids
            self.subtitles = subs
            self._loaded_at = time.time()

    # --- consultas -------------------------------------------------------
    def get_category(self, cat_id: str) -> Category | None:
        self.refresh()
        return self.categories.get(cat_id)

    def get_video(self, video_id: str) -> Video | None:
        self.refresh()
        return self.videos.get(video_id)

    def get_subtitle(self, sub_id: str) -> Subtitle | None:
        self.refresh()
        return self.subtitles.get(sub_id)

    def breadcrumb(self, cat_id: str) -> list[Category]:
        """Caminho da raiz até a categoria (sem a raiz)."""
        trail: list[Category] = []
        cat = self.categories.get(cat_id)
        while cat and cat.parent_id is not None:
            trail.append(cat)
            cat = self.categories.get(cat.parent_id)
        return list(reversed(trail))

    def neighbors(self, video: Video) -> tuple[Video | None, Video | None]:
        """Vídeo anterior e próximo dentro da mesma pasta."""
        siblings = self.categories[video.category_id].videos
        i = siblings.index(video)
        prev_v = siblings[i - 1] if i > 0 else None
        next_v = siblings[i + 1] if i + 1 < len(siblings) else None
        return prev_v, next_v

    def path_label(self, cat_id: str) -> str:
        """'Cursos de Python › Curso 1' (vazio para a raiz)."""
        return " › ".join(c.name for c in self.breadcrumb(cat_id))

    def search(self, query: str) -> tuple[list[Category], list[Video]]:
        """Todas as palavras precisam aparecer no nome (ou no caminho de pastas)."""
        self.refresh()
        terms = normalize(query).split()
        if not terms:
            return [], []

        def hit(*names: str) -> bool:
            haystack = normalize(" ".join(names))
            return all(t in haystack for t in terms)

        cats = [c for c in self.categories.values()
                if c.parent_id is not None and hit(self.path_label(c.parent_id), c.name)]
        vids = [v for v in self.videos.values()
                if hit(self.path_label(v.category_id), v.title)]
        cats.sort(key=lambda c: natural_key(c.name))
        vids.sort(key=lambda v: (natural_key(self.path_label(v.category_id)), natural_key(v.title)))
        return cats, vids
