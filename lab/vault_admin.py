"""Operações locais sobre as credenciais dos três cofres nativos."""
import getpass
import subprocess
import sys
import warnings


COFRES = {
    "tubee": ("Tubee", "tubee"),
    "pirata": ("Rádio Pirata", "radiox"),
    "legal": ("Lêgal", "livrex"),
}

# Este código roda no contêiner já instalado, com o mesmo /data que o serviço usa.
# O único dado secreto recebido é lido pelo stdin e nunca é impresso.
_WORKER = """
import sys
from pathlib import Path

servico, acao = sys.argv[1:]
if servico == "pirata":
    from app import pin
    pasta = Path("/data")
    estado = "definido" if (pasta / "pin.hash").exists() or (pasta / "pin.txt").exists() else "indefinido"
elif servico == "tubee":
    from app import vault
    if vault.config.PIN:
        print("env")
        sys.exit(0 if acao == "status" else 3)
    estado = "definido" if vault.configured() else "indefinido"
else:
    from app import vault
    estado = "definido" if vault.configured() else "indefinido"

if acao == "status":
    print(estado)
    sys.exit(0)

senha = sys.stdin.read(128)
if servico == "tubee":
    vault._write_pin(senha)
elif servico == "pirata":
    pin.store(pasta, senha)
else:
    vault.set_pin(senha)
"""


class ErroCofre(ValueError):
    pass


def _rodar(comando, entrada=b"", timeout=20):
    try:
        return subprocess.run(comando, input=entrada, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise ErroCofre("O serviço não respondeu. Confira se está ligado e tente atualizar o estado.") from None


def _executar(engine, servico, acao, entrada=b""):
    _, container = COFRES[servico]
    return _rodar([engine, "exec", "-i", container, "python3", "-c", _WORKER, servico, acao], entrada)


def consultar(engine, servico, estado_container):
    if estado_container != "running":
        return "parado"
    try:
        resultado = _executar(engine, servico, "status")
    except ErroCofre:
        return "erro"
    estado = resultado.stdout.decode("ascii", "replace").strip()
    if resultado.returncode == 0 and estado in {"definido", "indefinido", "env"}:
        return estado
    return "erro"


def ler_senha(stdin=False):
    if stdin:
        try:
            return sys.stdin.buffer.read(257).decode("utf-8")
        except UnicodeError:
            raise ErroCofre("A senha precisa estar em UTF-8.") from None
    if not sys.stdin.isatty():
        raise ErroCofre("Use um terminal ou forneça a senha pela entrada padrão com --stdin.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            senha = getpass.getpass("Nova senha: ")
            confirmacao = getpass.getpass("Repita a senha: ")
    except EOFError:
        raise ErroCofre("Nenhuma senha foi informada.") from None
    except getpass.GetPassWarning:
        raise ErroCofre("O terminal não permite ocultar a senha. Use a aba Cofres.") from None
    if senha != confirmacao:
        raise ErroCofre("As senhas não conferem.")
    return senha


def definir(engine, servico, senha):
    if servico == "legal":
        if not (4 <= len(senha) <= 12 and senha.isascii() and senha.isdigit()):
            raise ErroCofre("O PIN do Lêgal precisa ter de 4 a 12 números.")
    elif (
        not 6 <= len(senha) <= 64
        or senha != senha.strip()
        or not senha.isprintable()
    ):
        raise ErroCofre("Use de 6 a 64 caracteres imprimíveis, sem espaços nas pontas.")

    try:
        resultado = _executar(engine, servico, "definir", senha.encode("utf-8"))
    except ErroCofre:
        if servico == "tubee":
            raise ErroCofre("Não consegui confirmar a gravação. Se a nova senha funcionar, reinicie o Tubee para fechar as sessões antigas.") from None
        raise
    if servico == "tubee" and resultado.returncode == 3 and resultado.stdout.strip() == b"env":
        raise ErroCofre("O Tubee está usando TUBEE_PIN no .env. Use uma configuração com o PIN gerenciado pelo serviço para trocar pela central.")
    if resultado.returncode:
        raise ErroCofre("Não consegui salvar a senha. Confira se o serviço está ligado e atualizado.")

    if servico == "tubee":
        # As versões instaladas guardam as sessões e links temporários do Tubee em memória.
        _, container = COFRES[servico]
        try:
            reiniciado = _rodar([engine, "restart", container], timeout=45).returncode == 0
        except ErroCofre:
            reiniciado = False
        if not reiniciado:
            raise ErroCofre("Senha salva. Reinicie o Tubee para fechar as sessões antigas.")
