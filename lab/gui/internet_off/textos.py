"""Todo o português da janela mora aqui (sem jargão, dizendo o que fazer).

Nada neste arquivo fala com o sistema: só transforma o que o `lab` devolve em
frases humanas.
"""

# estado que o lab devolve (vem do Podman, em inglês) -> (chave, texto)
def estado_servico(estado: str):
    estado = (estado or "").strip().lower()
    if estado == "running":
        return "ligado", "Ligado"
    if estado in ("", "nunca iniciado"):
        return "nunca", "Nunca foi ligado"
    return "parado", "Parado"


def resumo(ligados: int, total: int) -> str:
    if total == 0:
        return "Nenhum serviço encontrado"
    if ligados == total:
        return "Tudo ligado" if total > 1 else "Ligado"
    if ligados == 0:
        return "Tudo desligado"
    return f"{ligados} de {total} ligados"


def vpn_pill(vpn):
    """vpn = o bloco "vpn" do status (ou None se o lab for antigo).
    Devolve (chave, texto) ou None para esconder."""
    if not isinstance(vpn, dict):
        return None
    if not vpn.get("configurada"):
        return "nada", "VPN ainda não criada"
    if vpn.get("ativa"):
        return "ligada", "VPN ligada"
    return "desligada", "VPN desligada"


SEM_SERVICOS = (
    "Não achei nenhum serviço. Cada serviço (Tubee, Radio X, Livrex...) é uma pasta com um "
    "arquivo lab.json, ao lado da pasta do lab."
)

PRIMEIRA_VEZ = (
    "Na primeira vez, ligar pode demorar alguns minutos: o computador baixa as peças "
    "dos serviços e precisa de internet. Depois disso funciona sem internet."
)


# (pedaço do texto de erro do lab, em minúsculas) -> o que a pessoa deve fazer
_PADROES = [
    ("pasta do acervo indisponível", "Na aba Pastas, selecione a pasta da Wiki que contém os arquivos .zim."),
    ("nenhum arquivo .zim", "Confira se a pasta da Wiki contém um arquivo .zim legível."),
    ("falta o compose", "Faltam programas para rodar os serviços. Abra a aba Assistente: ela instala o que falta para você."),
    ("não encontrei o podman", "Faltam programas para rodar os serviços. Abra a aba Assistente: ela instala o que falta para você."),
    ("não achei o 'sudo'",
     "Este computador não tem o sudo configurado. Como administrador (root), rode:  apt install sudo && usermod -aG sudo SEU_USUARIO  e entre de novo na sessão."),
    ("não consegui instalar pelo apt",
     "A instalação pelo apt falhou. Confira a internet. Se persistir, rode no terminal o comando que aparece nos detalhes."),
    ("cannot assign requested address",
     "A VPN precisa estar ligada antes de ligar tudo. Por enquanto, no terminal: ./lab vpn on  (em breve isto terá um botão)."),
    ("address already in use",
     "Alguma porta já está sendo usada por outro programa. Desligue o outro programa ou me mande o texto de 'Ver detalhes'."),
    ("permission denied", "O sistema negou permissão. Me mande o texto de 'Ver detalhes' para eu entender o motivo."),
    ("permissão negada", "O sistema negou permissão. Me mande o texto de 'Ver detalhes' para eu entender o motivo."),
    ("senha de administrador não foi confirmada",
     "A senha de administrador não foi aceita (a janela foi fechada ou a senha estava errada). Tente de novo e digite a senha da sua conta neste computador."),
    ("pkexec",
     "Faltou o programa que mostra a janela de senha (pkexec, do pacote polkit). Me mande esta mensagem."),
    ("já existe um aparelho", "Já existe um aparelho com esse nome. Escolha outro nome."),
    ("a vpn ainda não foi criada", "A VPN ainda não foi criada neste computador."),
    ("não achei o comando 'wg'", "Faltam as ferramentas do WireGuard no computador (comando 'wg')."),
    ("não conheço o serviço", "Esse serviço não existe mais. Feche e abra a janela para atualizar a lista."),
]


def explicar_erro(acao: str, texto_erro: str):
    """(titulo, o_que_fazer) para um comando que falhou. `acao` é tipo 'ligar tudo'."""
    baixo = (texto_erro or "").lower()
    for trecho, dica in _PADROES:
        if trecho in baixo:
            return f"Não consegui {acao}", dica
    return (
        f"Não consegui {acao}",
        "Clique em 'Ver detalhes' para ler o que o sistema respondeu. "
        "Se não ficar claro, copie esse texto e me mande.",
    )


def limpar(texto: str) -> str:
    """Tira os símbolos de terminal (✘ ! ✔) do começo das linhas de mensagem."""
    linhas = []
    for ln in (texto or "").splitlines():
        ln = ln.strip()
        for marca in ("✘", "✔", "!"):
            if ln.startswith(marca):
                ln = ln[1:].strip()
        if ln:
            linhas.append(ln)
    return "\n".join(linhas)


def sem_lab(caminho: str) -> str:
    return (
        "Não encontrei o lab.\n\n"
        "Se o seu HD é criptografado, abra-o primeiro (digite a senha dele).\n"
        f"Estou procurando em:\n{caminho}"
    )


# ---------- Aparelhos ----------
import re as _re
import unicodedata as _ud

_NOME_OK = _re.compile(r"^[a-z0-9][a-z0-9-]*$")


def normalizar_nome(bruto: str) -> str:
    """'Meu Celular' -> 'meu-celular' (sem acento, minúsculas, espaço vira traço)."""
    s = _ud.normalize("NFKD", (bruto or "").strip())
    s = "".join(c for c in s if not _ud.combining(c)).lower()
    s = _re.sub(r"[\s_]+", "-", s)
    return s.strip("-")


def validar_nome(nome: str, existentes) -> str:
    """Devolve uma frase de erro, ou "" se o nome serve."""
    if not nome:
        return "Escreva um nome para o aparelho (ex.: celular)."
    if not _NOME_OK.match(nome):
        return "Use só letras, números e traço (ex.: celular, notebook-sala)."
    if nome in existentes:
        return "Já existe um aparelho com esse nome."
    if len(nome) > 30:
        return "Nome muito comprido (até 30 letras)."
    return ""


VPN_NAO_CRIADA = (
    "A VPN ainda não foi criada neste computador.\n\n"
    "A aba Assistente cria para você (e já restaura o seu backup, se existir um)."
)

LAB_ANTIGO = (
    "O programa lab desta pasta é mais antigo que a janela e não informa o estado da VPN. "
    "Atualize o lab para a versão 0.6 ou mais nova (veja o LEIA-ME.md) e abra a janela de novo."
)

QR_AVISO = (
    "No celular: abra o app WireGuard, toque em  +  e escolha “Ler código QR”.\n\n"
    "Atenção: este código contém a chave do aparelho. Quem o ler entra na sua VPN. "
    "Feche esta janela depois de usar e não tire print."
)

ATIVAR_EXPLICACAO = (
    "Para o aparelho funcionar, preciso ativar a VPN neste computador.\n\n"
    "O sistema vai pedir a sua senha de administrador (a senha da sua conta aqui). "
    "Ela é necessária porque isso mexe na rede e no firewall do computador. "
    "Eu não vejo nem guardo a senha."
)

LIGAR_VPN_EXPLICACAO = (
    "Vou ligar a VPN.\n\n"
    "O sistema vai pedir a sua senha de administrador, porque ligar a VPN mexe na rede do computador. "
    "Eu não vejo nem guardo a senha."
)

DESLIGAR_VPN_EXPLICACAO = (
    "Desligando a VPN, o celular e os outros aparelhos ficam sem acesso até você ligá-la de novo. "
    "O que está rodando neste computador continua funcionando.\n\n"
    "O sistema vai pedir a sua senha de administrador."
)


def remover_explicacao(nome: str) -> str:
    return (
        f"Remover o aparelho “{nome}”?\n\n"
        "Ele perde o acesso na hora. Para voltar a usar, será preciso criar de novo e ler um QR code novo.\n\n"
        "Depois de remover, o sistema pede a sua senha de administrador para atualizar a VPN."
    )


PENDENTE = (
    "A lista de aparelhos mudou, mas a VPN do computador ainda não foi atualizada. "
    "Até lá, a mudança não vale."
)


# ---------- Diagnóstico ----------
# id do problema (sem o que vem depois de ":") -> explicação humana e rótulo do botão.
# titulo=None: usa o título que o lab mandou (já está em português e pode ter detalhes, como a porta).
DIAG = {
    "env-invalido": dict(titulo="O arquivo de configurações tem um valor inválido", botao=None,
        explica="Abra o arquivo .env que fica na pasta lab e confira se LAB_PORT e LAB_VPN_PORT são só números."),
    "podman-ausente": dict(titulo="O Podman não está instalado", botao="Instalar", junta_dica=True,
        explica="O Podman é o programa que roda os serviços."),
    "compose-ausente": dict(titulo="Falta o podman-compose", botao="Instalar", junta_dica=True,
        explica="Ele liga e desliga os serviços."),
    "wireguard-ausente": dict(titulo="Falta o WireGuard", botao="Instalar", junta_dica=True,
        explica="É o programa da VPN. O suporte dele já vem no Linux; faltam só as ferramentas (comando wg)."),
    "rede-cni": dict(titulo=None, botao=None,
        explica="O lab precisa que o Podman use a rede nova (netavark). No Debian 13 ela já é a padrão. No Debian 12, "
                "instale netavark e aardvark-dns e rode 'podman system reset' (atenção: apaga imagens e containers do Podman)."),
    "proxy-nao-gerado": dict(titulo="A página inicial ainda não foi preparada", botao="Preparar",
        explica="Isto gera os arquivos que a página inicial usa. É rápido e não mexe em nada seu."),
    "sem-servicos": dict(titulo=None, botao=None, explica=SEM_SERVICOS),
    "servico-parado": dict(titulo=None, botao="Ligar",
        explica="Este serviço está desligado. Se foi você que desligou, não há nada a fazer."),
    "servico-aberto": dict(titulo=None, botao=None,
        explica="Qualquer aparelho do seu Wi-Fi consegue abrir este serviço sem passar pela VPN. "
                "É preciso corrigir no compose.yaml dele: a porta deve ser publicada só em 127.0.0.1. "
                "Depois use Desligar tudo e Ligar tudo."),
    "proxy-parado": dict(titulo="A página inicial está desligada", botao="Ligar tudo",
        explica="Os endereços (localhost e .lab) só funcionam com ela ligada."),
    "proxy-aberto": dict(titulo=None, botao=None,
        explica="A página inicial está aberta para a rede inteira. No arquivo lab/.env, troque LAB_BIND por 127.0.0.1 "
                "e depois use Desligar tudo e Ligar tudo."),
    "proxy-erro": dict(titulo=None, botao="Reiniciar",
        explica="A página inicial está ligada mas respondeu com erro. Reiniciar costuma resolver."),
    "proxy-sem-resposta": dict(titulo=None, botao="Reiniciar",
        explica="A página inicial está ligada mas não responde. Reiniciar costuma resolver."),
    "vpn-nao-criada": dict(titulo=None, botao=None, explica=VPN_NAO_CRIADA),
    "vpn-desligada": dict(titulo=None, botao="Ligar a VPN",
        explica="Com a VPN desligada, o celular não consegue falar com o computador."),
    "gateway-sem-vpn": dict(titulo="A página inicial ainda não escuta dentro da VPN", botao="Corrigir",
        explica="Por isso o celular não a vê. O conserto acerta uma linha do arquivo lab/.env e reinicia tudo."),
    "ip-mudou": dict(titulo=None, botao=None,
        explica="O computador mudou de endereço na rede de casa, e os aparelhos ainda procuram o antigo. "
                "O ideal é reservar um IP fixo no roteador. Se mudou de vez, a VPN precisa ser refeita "
                "(veja o LEIA-ME) e os aparelhos leem o QR code de novo."),
    "aparelhos": dict(titulo=None, botao=None, explica="Veja e gerencie na aba Aparelhos."),
    "sem-backup": dict(titulo="Ainda não há backup das chaves da VPN", botao="Fazer backup",
        explica="Se você formatar o computador, as chaves se perdem e todos os aparelhos precisam ser "
                "configurados de novo. O backup guarda as chaves aqui no HD criptografado."),
    "backup-velho": dict(titulo="Os aparelhos mudaram depois do último backup", botao="Fazer backup",
        explica="Faça um backup novo para não perder essas mudanças se formatar o computador."),
    "porta-baixa": dict(titulo=None, botao="Corrigir",
        explica="O sistema ainda não deixa o Podman usar a porta dos nomes .lab. O conserto libera isso."),
    "dns-parado": dict(titulo="Os nomes .lab estão desligados", botao="Ligar",
        explica="Sem eles, endereços como tubee.lab não abrem no celular (só os numéricos)."),
    "dns-sem-resposta": dict(titulo=None, botao="Reiniciar",
        explica="Os nomes .lab estão ligados mas não respondem. A VPN precisa estar ligada; reiniciar costuma resolver."),
    "firewall-ilegivel": dict(titulo="Não consegui conferir o firewall", botao=None,
        explica="Conferir exige senha de administrador. Se algo não abrir no celular, o item "
                "“firewall” ou “porta” acima, quando aparecer, resolve."),
    "firewall-bloqueando": dict(titulo=None, botao="Corrigir",
        explica="O firewall do computador (ufw ou firewalld) pode estar bloqueando a VPN. O conserto libera só a porta "
                "do WireGuard e o tráfego que vem pela própria VPN."),
}

ADMIN_PEDE = (
    "O sistema vai pedir a sua senha de administrador (a senha da sua conta neste computador), "
    "porque isso mexe na rede ou no firewall. Eu não vejo nem guardo a senha."
)


def humano(item: dict):
    """(titulo, explicacao, botao) em português simples para um item do diagnóstico."""
    base = (item.get("id") or "").split(":")[0]
    e = DIAG.get(base, {})
    titulo = e.get("titulo") or item.get("titulo", "")
    explica = e.get("explica") or item.get("dica", "")
    if e.get("junta_dica") and item.get("dica"):
        explica = f"{explica}\n{item['dica']}"
    if item.get("nivel") == "ok":
        explica = ""
    botao = None
    if item.get("conserto"):
        botao = e.get("botao") or "Consertar"
    return titulo, explica, botao


def resumo_diag(erros: int, avisos: int) -> str:
    if erros:
        t = f"{erros} problema{'s' if erros != 1 else ''} para resolver"
        return t + (f" e {avisos} aviso{'s' if avisos != 1 else ''}" if avisos else "")
    if avisos:
        return f"Funcionando, com {avisos} aviso{'s' if avisos != 1 else ''}"
    return "Tudo certo"


# ---------- Backup e Restaurar ----------
from datetime import datetime as _dt

_MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def quando_humano(iso: str, agora=None) -> str:
    """'2026-11-06T01:27:41' -> 'hoje, 01:27' / 'ontem, 22:10' / '3 nov 2026, 09:05'."""
    try:
        d = _dt.fromisoformat(iso)
    except (TypeError, ValueError):
        return iso or ""
    agora = agora or _dt.now()
    dias = (agora.date() - d.date()).days
    hora = d.strftime("%H:%M")
    if dias == 0:
        return f"hoje, {hora}"
    if dias == 1:
        return f"ontem, {hora}"
    return f"{d.day} {_MESES[d.month - 1]} {d.year}, {hora}"


def lista_nomes(nomes) -> str:
    nomes = list(nomes or [])
    if not nomes:
        return "nenhum aparelho"
    return f"{len(nomes)} aparelho{'s' if len(nomes) != 1 else ''}: " + ", ".join(nomes)


BACKUP_EXPLICA = (
    "O backup guarda as chaves da sua VPN (as do computador e as dos aparelhos). Se você formatar o "
    "computador, é com ele que o celular volta a funcionar sem ler o QR code de novo.\n\n"
    "Ele fica na pasta lab/backup, dentro do HD criptografado. Contém chaves privadas: não copie para "
    "lugares sem criptografia. Eu guardo os 5 mais recentes."
)

BACKUP_SEM_VPN = (
    "Ainda não existe VPN neste computador, então não há o que guardar. "
    "Se você acabou de formatar, restaure um backup da lista abaixo."
)


def restaurar_explicacao(b: dict, atuais, vpn_existe: bool) -> str:
    base = f"Restaurar o backup de {quando_humano(b['quando'])}?\n\n"
    if b.get("criptografado"):
        base += "O GnuPG vai pedir a frase secreta do backup."
    else:
        base += f"O arquivo legado tem {lista_nomes(b['aparelhos'])}."
    if vpn_existe:
        base += (
            f"\n\nA VPN atual ({lista_nomes(atuais)}) será trocada por essa. "
            "Aparelhos criados depois deste backup deixam de funcionar. "
            "Uma cópia da VPN atual fica guardada (state.json.antigo)."
        )
    base += "\n\nDepois, o sistema vai pedir a sua senha de administrador para ativar a VPN restaurada."
    return base


ATIVAR_RESTAURADA = (
    "A VPN foi restaurada, mas ainda não está ativa neste computador.\n\n"
    "Para ativar, o sistema vai pedir a sua senha de administrador (a senha da sua conta aqui), "
    "porque isso mexe na rede e no firewall. Eu não vejo nem guardo a senha."
)

RESTAURADA_FALTA_ATIVAR = (
    "A VPN foi restaurada, mas ainda não foi ativada no computador. Até lá os aparelhos não conectam."
)


# ---------- Assistente de instalação ----------
ASSIST_INTRO = (
    "Este assistente confere o que já está pronto e faz só o que falta, na ordem certa. "
    "Serve para a primeira instalação e para depois de formatar o computador. "
    "Pode abrir de novo quando quiser."
)
ASSIST_CHAVES_BACKUP = (
    "Achei um backup das chaves da sua VPN. Com ele, o celular e os outros aparelhos voltam a funcionar "
    "sem ler QR code de novo."
)
ASSIST_CHAVES_SEM_BACKUP = (
    "Ainda não há chaves da VPN neste computador (e não achei nenhum backup). "
    "Vou criar uma VPN nova."
)
ASSIST_IP_PERGUNTA = "Qual é o endereço deste computador na rede da sua casa?"
ASSIST_IP_AJUDA = (
    "Reserve esse endereço no roteador, para ele não mudar. Se mudar, os aparelhos perdem a VPN."
)
ASSIST_APARELHO = (
    "Vamos criar o primeiro aparelho (normalmente o celular). Vou mostrar um QR code para você "
    "ler no app WireGuard."
)
ASSIST_LIGAR = "Agora vou ligar os serviços, a página inicial e os nomes .lab. " + PRIMEIRA_VEZ
ASSIST_FIM_OK = "Tudo instalado e funcionando. Pode usar as outras abas."
ASSIST_FIM_PROBLEMAS = (
    "A instalação terminou, mas o diagnóstico achou o que ajustar. A aba Diagnóstico explica e tem os botões para consertar."
)


def ip_valido(texto: str) -> str:
    """Devolve o IP limpo, ou "" se não for um IPv4 válido. (Aceita '10.0.0.101   (enp3s0)'.)"""
    import ipaddress
    partes = (texto or "").strip().split()
    if not partes:
        return ""
    try:
        return str(ipaddress.IPv4Address(partes[0]))
    except ValueError:
        return ""


# ---------- Ações de um serviço ----------
def atualizar_explicacao(nome: str) -> str:
    return (
        f"Vou baixar a versão mais nova do {nome} (precisa de internet). "
        "Se ele estiver ligado, será reiniciado quando terminar e fica uns segundos fora do ar.\n\n"
        "Os seus dados não são apagados."
    )
