"""Configuração via variáveis de ambiente (definidas no Containerfile/compose)."""
import os
from pathlib import Path



def _env(name: str, default: str = "") -> str:
    """Lê uma variável de ambiente. Texto que o compose não expandiu, como '${NOME:-x}', é ignorado."""
    value = os.environ.get(name, "").strip()
    return default if not value or value.startswith("${") else value


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


VIDEOS_DIR = Path(os.environ.get("TUBEE_VIDEOS_DIR", "/videos"))
VIDEOS_EXTRA_DIR = Path(os.environ.get("TUBEE_VIDEOS_EXTRA_DIR", "/videos-extra"))
DATA_DIR = Path(os.environ.get("TUBEE_DATA_DIR", "/data"))
CACHE_DIR = DATA_DIR / "cache"
ART_DIR = DATA_DIR / "art"
DB_PATH = DATA_DIR / "tubee.db"

# Fuso horário do letreiro (ex.: America/Sao_Paulo). Vazio = usa o fuso do navegador.
# O ./tubee preenche isto sozinho com o fuso do seu computador.
TIMEZONE = _env("TUBEE_TZ")

# Segundos que o resultado do scan das pastas fica em memória
SCAN_TTL = _env_int("TUBEE_SCAN_TTL", 30)

# Tocam direto no navegador (MP4 com H.264 + AAC é o caso comum)
DIRECT_EXTS = {".mp4", ".m4v", ".webm"}
# Precisam de remux (troca de "embalagem" para MP4, sem recodificar o vídeo)
REMUX_EXTS = {".mkv"}
# Formatos extras tocados nativamente pelo Tubee Player (libmpv) ou players externos
NATIVE_EXTS = {".avi", ".mov", ".flv", ".wmv", ".ts", ".m2ts", ".mpg", ".mpeg", ".ogv"}
VIDEO_EXTS = DIRECT_EXTS | REMUX_EXTS | NATIVE_EXTS
# Imagens aceitas como capa (grid) e fundo (banner) dentro de cada pasta
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# --- Cofre (vídeos ocultos) ---
# PIN do cofre. Opcional: se ficar vazio, o PIN é criado pela própria tela (e salvo em <data>/pin.txt)
PIN = _env("TUBEE_PIN")
# Pasta que contém um arquivo com este nome some do Tubee (junto com tudo dentro dela)
HIDDEN_MARKER = ".oculto"
# Quanto tempo o cofre fica aberto depois de digitar o PIN
VAULT_TTL = _env_int("TUBEE_VAULT_MINUTES", 60) * 60
