"""Higienização de imagens para remoção de metadados EXIF (GPS, modelo do aparelho, etc)."""
import io
from PIL import Image, ImageOps

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# Limite de pixels (proteção contra "bomba de descompressão"). 100 MP cobre qualquer câmera de celular.
Image.MAX_IMAGE_PIXELS = 100_000_000


def sanitizar_imagem(conteudo_bytes: bytes, extensao: str) -> bytes:
    """Devolve a imagem sem nenhum metadado (EXIF, GPS, ICC, texto).

    Levanta ValueError se não conseguir: quem chama decide recusar o arquivo. Antes, uma falha
    devolvia a foto ORIGINAL (com o GPS) sem avisar ninguém.
    """
    if extensao.lower() not in IMAGE_EXTENSIONS:
        return conteudo_bytes
    try:
        with Image.open(io.BytesIO(conteudo_bytes)) as img:
            formato = "JPEG" if extensao.lower() in {".jpg", ".jpeg"} else (img.format or "PNG")
            # Gira conforme o EXIF antes de descartá-lo, para a foto não ficar deitada.
            img = ImageOps.exif_transpose(img)
            if img.mode == "P":
                img = img.convert("RGBA" if "transparency" in img.info else "RGB")

            # Recria a imagem só com os pixels. Era list(img.getdata()): uma foto de 12 MP virava
            # ~12 milhões de tuplas Python (mais de 1 GB de memória e vários segundos).
            limpa = Image.frombytes(img.mode, img.size, img.tobytes())

            saida = io.BytesIO()
            if formato == "JPEG":
                limpa.convert("RGB").save(saida, format="JPEG", quality=95, optimize=True)
            else:
                limpa.save(saida, format=formato, optimize=True)
            return saida.getvalue()
    except Exception as exc:  # noqa: BLE001 - Pillow levanta vários tipos
        raise ValueError(f"não consegui limpar a imagem: {exc}") from exc
