"""Links para abrir o vídeo em um player externo (mpv, VLC, MX Player...)."""
from urllib.parse import quote, urlsplit


def external_player_links(base_url: str, video_id: str, filename: str, title: str,
                          token: str = "") -> tuple[str, str]:
    """(URL do arquivo original, link intent:// que faz o Android perguntar qual app usar).

    O nome do arquivo no fim da URL não é usado pelo servidor: serve para o app
    mostrar o título e reconhecer o formato (.mkv, .mp4...).
    """
    file_url = f"{base_url.rstrip('/')}/file/{video_id}/{quote(filename)}"
    if token:  # vídeos do cofre: o app externo não tem o cookie, então o link leva uma assinatura
        file_url += f"?t={token}"
    parts = urlsplit(file_url)
    intent = (
        f"intent://{parts.netloc}{parts.path}{'?' + parts.query if parts.query else ''}"
        f"#Intent;scheme={parts.scheme};"
        f"action=android.intent.action.VIEW;type=video/*;"
        f"S.title={quote(title, safe='')};end"
    )
    return file_url, intent
