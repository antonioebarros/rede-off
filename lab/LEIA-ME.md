# lab: a central da sua internet off

Um comando só (ou uma janela) para ligar, desligar e ver o estado do Tubee, do Radio X, do Livrex e de
qualquer serviço que você criar depois. Mais uma página inicial privada, que funciona como a
porta de entrada da sua "internet pessoal".

| No computador                  | Pela VPN (celular, notebook) | O que abre     |
| ------------------------------ | ---------------------------- | -------------- |
| `http://localhost:8080`        | `http://lab`                 | página inicial |
| `http://tubee.localhost:8080`  | `http://tubee.lab`           | Tubee          |
| `http://radiox.localhost:8080` | `http://radiox.lab`          | Radio X        |
| `http://livrex.localhost:8080` | `http://livrex.lab`          | Livrex         |

`*.localhost` funciona neste computador sem configurar nada. Os endereços `.lab` só existem
para aparelhos conectados à VPN.

## Rotina do dia a dia

1. Ligue o computador e **abra o HD criptografado** (o lab, os serviços e os seus arquivos
   ficam nele; nada sobe sozinho sem você).
2. Abra o app **internet_** (menu de aplicativos) e clique em **Ligar tudo**.
   Ou, no terminal: `cd lab` e `./lab up`.
3. No celular, ligue o túnel no app WireGuard (no Wi-Fi de casa) e abra `http://lab`.

Para encerrar: **Desligar tudo** na janela, ou `./lab down`. Para fechar o acesso pela VPN
também: `./lab vpn off` (ou o botão "Desligar VPN" na aba Aparelhos).

## Em qual Linux funciona

O `lab` é um programa em Python que usa **Podman** (sem root), **WireGuard** e o `systemctl`. Foi feito
no **Bazzite** (Fedora Atômico) e, a partir da versão 0.7, também é suportado no **Debian/Ubuntu**
(recomendado: **Debian 13**). A diferença está só em como instalar o que falta e em qual firewall liberar.

### Debian / Ubuntu

O jeito mais fácil: abra a janela, aba **Assistente**, e clique em "Instalar o que falta" (ela pede a senha
de administrador uma vez). Ou, no terminal:

```bash
sudo apt install podman podman-compose wireguard-tools
```

- **WireGuard:** o pacote é o `wireguard-tools` (traz os comandos `wg` e `wg-quick`). O suporte dentro do
  Linux já vem no kernel do Debian: não precisa instalar módulo nenhum.
- **Podman 5 / netavark:** o `lab` descobre o DNS dos containers pelo formato de rede do `netavark`. O Debian 13
  já usa o `netavark`. No Debian 12 o padrão pode ser a rede antiga (CNI): o diagnóstico avisa ("rede antiga")
  e a saída é instalar `netavark` e `aardvark-dns` e rodar `podman system reset` (apaga imagens e containers).
  Confira com: `podman info --format '{{.Host.NetworkBackend}}'` (deve mostrar `netavark`).
- **SELinux:** não existe no Debian (ele usa AppArmor). A linha `security_opt: label=disable` do `compose.yaml`
  fica sem efeito e pode continuar lá.
- **Firewall:** o `./lab vpn apply` libera a porta UDP do WireGuard na interface de entrada e restringe
  DNS e a porta do portal à interface `wglab`. No firewalld, essas portas ficam na zona `lab-wireguard`.
  Em instalações antigas, revise e retire as regras amplas anteriores de DNS/HTTP da zona padrão
  ou a antiga regra UFW que liberava toda a interface `wglab`, caso ainda existam. Com **nftables/iptables escritos à mão**, libere você mesmo:
  a porta UDP da VPN (veja com `./lab vpn list`) e o tráfego que entra pela interface `wglab`.
- **sudo:** se, na instalação do Debian, você definiu senha para o `root`, o `sudo` não vem instalado. Como root:
  `apt install sudo && usermod -aG sudo SEU_USUARIO` (e entre de novo na sessão). A janela não depende dele: usa o `pkexec`.
- **Janela de senha (`pkexec`):** `sudo apt install pkexec polkitd` (Debian 13) ou `policykit-1` (Debian 12). KDE e GNOME
  já trazem o agente que mostra a janela de senha; em XFCE/LXQt confira que há um agente de polkit em execução.
- **A janela (Qt):** `sudo apt install python3-venv libxcb-cursor0 libxkbcommon-x11-0 libegl1 libgl1`
  (sem a `libxcb-cursor0` ela não abre em X11). O `instalar-gui.sh` avisa o que estiver faltando.
- **Pasta do HD:** o Debian monta discos em `/media/USUARIO/...` (o Bazzite usa `/run/media/...`). O `lab` não se
  importa, e a janela procura automaticamente nos discos montados caso o caminho mude (ou deixa você escolher a pasta).
- **Podman sem root:** instale sem `--no-install-recommends`, para vir o `uidmap` e o resto que ele usa.

## A janela gráfica (opcional)

O `lab` funciona sozinho, pelo terminal. A janela **internet_** é só uma camada por cima: ela não
tem lógica própria, apenas chama os comandos do `lab` e mostra o resultado em português simples.
Se você apagar a janela, nada muda no `lab`.

**Instalar** (uma vez; precisa de internet só nesta hora):

```bash
cd lab/gui
bash instalar-gui.sh
```

Isso cria um ambiente do Python na sua pasta pessoal (`~/.local/share/internet-off`), o atalho
"internet_" no menu e nada mais. Não usa sudo e não usa Flatpak. Para reinstalar sem internet
(por exemplo, depois de formatar), rode antes, com internet, `bash instalar-gui.sh --guardar-pacotes`:
ele guarda os pacotes em `gui/wheels/`, e as próximas instalações os usam. Para tirar:
`bash instalar-gui.sh --remover` (não mexe no lab nem no HD).

Se o HD estiver fechado quando você abrir o atalho, aparece uma janelinha que espera você
abri-lo e continua sozinha.

**As abas:**

| Aba          | Para que serve |
| ------------ | -------------- |
| Início       | Ligar/desligar tudo, ver cada serviço (luz verde/amarela/cinza), abrir, ligar um só, **Configurar** e o menu **⋯** de cada serviço (reiniciar, ver registros, atualizar e as ações dele) |
| Aparelhos    | Adicionar aparelho (com o QR code na janela), mostrar o QR de novo, remover, ligar/desligar a VPN |
| Diagnóstico  | O resultado do `doctor` em português, com um botão de consertar em cada problema que tem conserto |
| Backup       | Guardar as chaves da VPN e restaurar um backup |
| Assistente   | A instalação passo a passo (primeira vez ou depois de formatar) |
| ⚙ Configurações | Ficar na bandeja ao fechar, abrir minimizado, abrir com o computador, ligar tudo ao abrir |

Quando uma ação precisa de senha de administrador (ativar a VPN, firewall), a janela **explica o
motivo antes** e só então o sistema mostra a janela de senha dele (`pkexec`). A janela nunca vê nem
guarda a senha.

Preferências do app: `~/.config/internet-off/config.json`.

## Como a privacidade funciona

- Os serviços (Tubee, Radio X, Livrex) **só aceitam conexões deste computador**. Nenhum deles
  aparece na rede.
- A única entrada é o proxy `lab-gateway`, e ele só responde em dois endereços: o do próprio
  computador e o `10.8.0.1`, que existe **somente dentro da VPN**.
- A VPN é o **WireGuard**, sem conta, sem nuvem e sem depender de internet. Cada aparelho
  tem uma chave própria; quem está no seu Wi-Fi sem a chave não vê nem a página inicial.
- Os nomes `.lab` vêm de um servidor de nomes (dnsmasq) que roda aqui, no container `lab-dns`.
- As chaves da VPN ficam em `~/.config/lab/vpn/` (no disco do computador, pasta só sua),
  **nunca** no HD externo. (Os backups que você pede ficam em `lab/backup/`, dentro do HD criptografado.)
- A janela mostra o QR code de um aparelho só quando você pede, e a configuração dele (que
  contém a chave) nunca vai para o painel "Ver detalhes".

## Primeira configuração da VPN

O jeito mais fácil: abra o app e use a aba **Assistente**. Ele pergunta o IP do computador,
cria o primeiro aparelho (QR code na janela) e ativa tudo, pedindo a senha de administrador
uma vez só.

Pelo terminal (faça uma vez, na pasta `lab`):

```bash
./lab vpn init 10.0.0.101     # use o IP do computador na sua rede (deve ser FIXO)
./lab vpn add celular         # mostra o QR code
./lab vpn apply               # ativa no computador (pede a senha de administrador)
```

Depois coloque no `.env` (copie de `.env.example` se ainda não existir):

```
LAB_VPN_BIND=10.8.0.1
LAB_VPN_PORT=80
```

e rode `./lab down && ./lab up`. (O Assistente e o `./lab consertar` já fazem isso.)

No celular: app **WireGuard** → `+` → ler QR code. Para ver o QR code de novo: aba Aparelhos →
"Mostrar QR", ou `./lab vpn show celular` (no terminal precisa do `qrencode`: `sudo apt install qrencode`, ou `brew install qrencode` no Bazzite).

Outros comandos: `./lab vpn list`, `./lab vpn remove NOME`, `./lab vpn on` e `./lab vpn off`.

Observações:

- O IP do computador na rede precisa ser **fixo** (reserve no roteador). Se mudar, os
  aparelhos perdem a VPN. Para corrigir, apague `~/.config/lab/vpn` e refaça `init`, `add` e
  `apply` com o IP novo (os aparelhos precisam ler o QR code de novo).
- O WireGuard sobe sozinho ao ligar o computador (o `apply` ativa isso), mas sem o gateway no
  ar ele não mostra nada. Se preferir que a VPN também seja manual:
  `sudo systemctl disable wg-quick@wglab` e use `./lab vpn on` quando quiser.
- O arquivo de cada aparelho (`~/.config/lab/vpn/peers/NOME.conf`) contém a chave dele. Não o
  compartilhe. Perdeu um celular? Remova o aparelho (aba Aparelhos, ou `./lab vpn remove celular`
  e `./lab vpn apply`).

## Onde colocar

A pasta `lab` fica **ao lado** das pastas dos serviços:

```
internet-off/          (o nome da pasta de fora não importa)
├── lab/
│   ├── lab            o programa
│   └── gui/           a janela (opcional)
├── tubee/
├── radiox/
└── livrex/
```

Se as suas pastas moram em outros lugares, não precisa mexer nelas: `./lab add /caminho/da/pasta`
registra cada uma.

## Uso

```bash
cd lab
./lab            # estado de tudo
./lab up         # liga tudo (serviços + proxy + nomes .lab)
./lab up tubee   # liga só o Tubee (e o proxy)
./lab down       # desliga tudo
./lab logs tubee # registros (Ctrl+C sai; --linhas 200 --sem-seguir mostra as últimas e sai)
./lab setup tubee   # configuração do serviço (atalho de: ./lab acao tubee configurar)
./lab acao tubee    # lista as ações do serviço; ./lab acao tubee pasta roda uma
./lab update        # baixa a versão nova dos serviços (ou: ./lab update tubee)
./lab open tubee    # abre o serviço no navegador
./lab dns        # estado do servidor de nomes (.lab)
./lab instalar   # assistente: deixa tudo no ar, do zero ou depois de formatar
./lab doctor     # confere cada peça e diz como consertar (--json para programas)
./lab consertar  # conserta sozinho o que o doctor sabe consertar (ou: ./lab consertar ID)
./lab backup     # cria um .gpg em lab/backup/ usando GnuPG e pinentry
./lab restore    # traz as chaves de volta (--forcar para trocar as atuais)
./lab status --json   # o estado de tudo em formato para programas
./lab versao
./lab ajuda
```

Se o `./lab` der "Permissão negada" depois de baixar uma versão nova: `chmod +x lab`.
Não use `sudo` com o `./lab up` (o Podman roda sem root). Os comandos que precisam de root
(`vpn apply`, `vpn on`, `vpn off`) pedem a senha sozinhos: com `sudo` no terminal, ou com a janela de
senha do sistema (`pkexec`) quando não há terminal.

## Backups dos apps

Na janela **Backup**, o menu **Dados dos apps** guarda playlists da Rádio Pirata ou progresso do Tubee.
O arquivo criptografado fica em `lab/backup/`. O serviço correspondente precisa estar ligado.
O GnuPG pede a frase secreta em uma janela própria.

```bash
./lab backup --dados pirata
./lab backup --dados tubee
./lab restore --dados ARQUIVO.gpg            # testa em um banco temporário
./lab restore --dados ARQUIVO.gpg --forcar   # substitui os dados correspondentes no app
```

O backup do Pirata guarda nomes, ordem e vínculo das faixas com as playlists. O do Tubee guarda
posição, duração e data do progresso. A mídia continua no armazenamento original. Para recuperar
os vínculos, monte as bibliotecas nos mesmos caminhos relativos e deixe os apps reindexarem.

## APKs assinados do Pirata e do Tubee

Com o JDK, o SDK Android e o Build Tools configurados, rode os comandos para cada app:

```bash
./lab android chave pirata                  # só na primeira vez
./lab android backup pirata                 # cópia criptografada da chave e da senha do keystore
./lab android build pirata                  # gera dist/android/pirata.apk na raiz do projeto
./lab android restaurar ARQUIVO.gpg          # recupera a mesma chave em outro computador
```

Troque `pirata` por `tubee` para o Tubee. Por padrão, as chaves ficam em `~/.local/share/rede-off/android/`,
protegidas por permissões da conta. Guarde a cópia criptografada e sua frase secreta em locais separados.
Use a mesma chave nos próximos builds e incremente o `versionCode` antes de distribuir uma nova versão.
Se o app instalado usar uma assinatura de depuração diferente, o Android recusa a primeira atualização
direta. Anote o endereço do servidor e eventuais preferências locais antes de migrar.

## Testes locais

Na raiz do repositório, rode `python3 -m unittest discover -s lab/tests`. Com as imagens locais dos
serviços já construídas, `lab/tests/test_cofres.sh` testa as APIs do Pirata e do Tubee em contêineres
temporários sem rede externa, usando somente músicas, vídeos e imagens sintéticos.

## Adicionar um serviço novo

Um serviço é **uma pasta** com um `compose.yaml` e um `lab.json`. Não precisa editar o nginx,
o DNS nem a página inicial: tudo é gerado a partir dos `lab.json`.

1. Crie a pasta do serviço **ao lado** da pasta `lab`, com um `compose.yaml` que coloque o container na rede `lab`
   (copie o bloco `networks` de qualquer um dos três) e **publique a porta só em
   `127.0.0.1`** (`"127.0.0.1:8200:8000"`). Nunca `0.0.0.0` nem sem endereço: isso abre o
   serviço para a rede inteira e passa por cima da VPN (o diagnóstico acusa isso).
2. Coloque um `lab.json` nela:

```json
{
  "id": "verdepois",
  "name": "Ver Depois",
  "description": "Filmes e séries para depois",
  "icon": "✦",
  "container": "verdepois",
  "port": 5000,
  "setup": "./verdepois.sh setup"
}
```

- `id`: vira o endereço (`verdepois.localhost:8080` e `verdepois.lab`). Só letras minúsculas, números e `-`.
- `container`: o `container_name` do compose.
- `port`: a porta **dentro** do container (não a do computador).
- `setup`: opcional; o comando de configuração do serviço. Vira a ação `configurar` (veja "O padrão dos
  serviços", abaixo): o cartão do serviço na janela ganha o botão **Configurar**, e as perguntas do script
  aparecem na própria janela.
- `acoes`: opcional; outros comandos do serviço, com nome padronizado (também explicados abaixo).

3. Pronto. **Não é preciso rodar mais nada para ele aparecer**: o `./lab status` e a janela
   (que se atualiza a cada poucos segundos) já mostram o serviço novo, parado. Para ligar: botão
   **Ligar** no cartão, ou `./lab up verdepois`. O `up` já regenera o proxy e a página inicial e manda o
   nginx recarregar, então o cartão na página inicial e os endereços `.localhost` e `.lab` passam a
   existir na hora (os nomes `.lab` são um curinga: não há nada por serviço no DNS).
   O `./lab sync` só é preciso se você mudar o `lab.json` de um serviço que **já está ligado**
   e quiser atualizar o proxy sem religar.

**Pasta em outro lugar** (não ao lado do `lab`): `./lab add /caminho/da/pasta` (ainda sem botão na janela).

**Se o serviço não aparece:** quase sempre é o `lab.json` (JSON inválido, `id` com maiúscula ou espaço,
`port` fora de 1 a 65535) ou a pasta não estar ao lado do `lab`. O `lab` ignora a pasta e **avisa no
terminal**: rode `./lab status` e leia a linha que começa com `!`. (A janela ainda não mostra esse aviso.)

## O padrão dos serviços: comandos universais e ações

Cada serviço tem os seus próprios scripts (um usa `./livrex.sh setup`, outro `./tubee pasta`...). Para que **você**
não precise decorar isso, o `lab` separa duas coisas:

**1) Comandos universais: o `lab` faz, o serviço não precisa implementar nada.** Valem para qualquer serviço
(substitua `ID` pelo nome: `tubee`, `radiox`...):

| O que fazer | No terminal | Na janela (cartão do serviço) |
| ----------- | ----------- | ----------------------------- |
| Ligar / desligar | `./lab up ID` / `./lab down ID` | botão Ligar / Desligar |
| Reiniciar | `./lab restart ID` | menu ⋯ → Reiniciar |
| Abrir no navegador | `./lab open ID` | botão Abrir |
| Ver o que ele escreveu (registros) | `./lab logs ID` (`--linhas 200` e `--sem-seguir` opcionais) | menu ⋯ → Ver registros |
| Atualizar | `./lab update ID` (ou `./lab update` para todos): usa a ação `atualizar` do serviço, se ele tiver; senão baixa a imagem nova | menu ⋯ → Atualizar |
| Ver o estado | `./lab status` | luz verde/amarela/cinza |
| Listar as ações do serviço | `./lab acao ID` | menu ⋯ |

**2) Ações do serviço: o que só ele sabe fazer.** Cada serviço **declara** as suas no `lab.json`, dando a cada
uma um **nome padrão** (o `id`) e um título em português simples. O comando de verdade pode ter o nome que o
script quiser; o `lab` e a janela só usam o nome padrão:

```json
"acoes": [
  {"id": "configurar", "titulo": "Configurar",                    "comando": "./livrex.sh setup"},
  {"id": "pasta",      "titulo": "Escolher a pasta dos vídeos",   "comando": "./tubee pasta"},
  {"id": "reindexar",  "titulo": "Procurar arquivos novos",       "comando": "./tubee reindexar", "interativo": false}
]
```

Rodar: `./lab acao tubee pasta` (ou o botão do menu ⋯ na janela). O `./lab setup ID` continua existindo e é só
um atalho para `./lab acao ID configurar`; o campo antigo `"setup"` do `lab.json` também continua valendo (ele
vira a ação `configurar`).

**Nomes padrão (use estes quando o serviço tiver a função):**

| `id` | Para quê |
| ---- | -------- |
| `configurar` | o assistente de configuração (aparece como o botão **Configurar**). Se o serviço só tem a pasta para configurar, pode ser o próprio comando da pasta |
| `pasta` | escolher ou trocar a pasta de vídeos / músicas / livros, quando existe um comando só para isso |
| `pin` | definir ou trocar o PIN das pastas privadas (cofre) |
| `reindexar` | procurar arquivos novos na pasta |
| `atualizar` | atualizar o serviço do jeito dele (ex.: reconstruir a imagem). É o que o **Atualizar** do menu e o `./lab update` usam; por isso não aparece repetido no menu |
| `backup` | guardar os dados do próprio serviço |

Ações que só um serviço tem (como `esconder`/`mostrar` do cofre do Livrex) usam o nome que fizer sentido e aparecem no menu ⋯.

**Rede é da central.** Quando o `lab` roda uma ação, ele define `LAB_MANAGED=1` no ambiente. Um script de serviço que vê
isso **não deve** perguntar sobre rede nem mexer no firewall (a VPN cuida do acesso: o serviço fica só em `127.0.0.1`)
e deve usar perguntas simples (sem edição de texto com `read -e -i`). Fora do `lab`, o script continua como sempre.

**Os três serviços de hoje:**

| Padrão | Tubee | Radio X | Livrex |
| ------ | ----- | ------- | ------ |
| `configurar` | `./tubee pasta` | `./radiox.sh setup` | `./livrex.sh setup` |
| `pin` | (não tem) | `./radiox.sh pin` | `./livrex.sh pin` (`pin remover` tira o PIN) |
| `reindexar` | (não tem) | `./radiox.sh rescan` | (não tem) |
| `atualizar` | `./tubee atualizar` | `./radiox.sh update` | `./livrex.sh update` |
| só do serviço | | | `esconder`, `mostrar` (cofre) |

O resto do que cada script faz (`iniciar`, `parar`, `logs`, `status`, `celular`, `porta`, `qr`, `autostart`) o `lab`
já faz por todos, ou não faz sentido com a VPN (`celular`, `porta`, `qr`) ou vai contra "nada sobe sozinho"
(`autostart`), então não são ações.

**Regras para o comando de uma ação:** roda com `bash -c`, dentro da pasta do serviço; pode fazer perguntas pelo
teclado (a janela mostra a pergunta e deixa você responder); deve terminar com código `0` quando deu certo e
diferente de zero quando falhou (é assim que a janela sabe); `"interativo": false` avisa que ele não pergunta
nada. Um `lab.json` com ação inválida (sem `id` ou `comando`, ou `id` repetido) não derruba o serviço: o `lab`
ignora só aquela ação e avisa no terminal.

## Fazer outra interface (o contrato com programas)

A janela é só um cliente. Qualquer programa pode fazer o mesmo, chamando o `lab` com estas saídas.
Sem cores de terminal (`NO_COLOR=1`); erros vão para o stderr com código de saída diferente de zero.

| Comando | Saída |
| ------- | ----- |
| `status --json` | `{gateway, dns, url, vpn_url, vpn:{configurada, ativa, aparelhos}, servicos:[{id, nome, descricao, estado, url, vpn_url, configuravel, acoes:[{id, titulo, descricao, interativo}]}]}` |
| `doctor --json` | `{ok, erros, avisos, verificacoes:[{nivel: ok\|aviso\|erro\|info, titulo, dica, id, conserto, admin}]}`. Sai com código 1 se houver erro, mas o JSON vale. `conserto` é `["consertar", id]` ou `null`; `admin` diz se pede senha. |
| `acao ID [ACAO] [--json]` | Sem `ACAO`, lista as ações do serviço (`[{id, titulo, descricao, interativo}]` com `--json`); com `ACAO`, roda e sai com o código do comando. |
| `logs ID --linhas N --sem-seguir`, `update [ID]`, `open [ID]` | Comandos universais (texto simples). |
| `consertar [ID]` | Conserta o que o doctor sabe consertar (sem ID: todos os avisos e erros), juntando os pedidos de senha. |
| `vpn list --json` | `{configurada, servidor, endereco, porta, aparelhos:[{nome, ip}]}` |
| `vpn add NOME --json`, `vpn show NOME --json` | `{nome, ip, conf}`. O `conf` contém a chave privada do aparelho: não registre em logs. |
| `backup --json`, `backup --listar --json` | `{arquivo, caminho}`; `{pasta, vpn_existe, aparelhos_atuais, em_dia, backups:[{arquivo, caminho, quando, aparelhos, endereco, valido}]}` |
| `restore [ARQUIVO] [--forcar] [--json]` | `{arquivo, aparelhos, precisa_ativar}` |
| `instalar --plano --json` | `{pronto, passos:[{id, titulo, estado: ok\|falta\|bloqueado, detalhe, admin, demora}], ips, ip_sugerido, backup, nome_sugerido}` |
| `instalar --etapa ID` | Faz uma etapa sem perguntas (`ferramentas`, `chaves` com `--ip IP` ou `--restaurar`, `aparelhos` com `--aparelho NOME [--json]`, `ativar`, `ligar`, `backup`). |

Com `LAB_GUI=1` (ou sem terminal), o `lab` pede senha de administrador pelo `pkexec` em vez do `sudo`,
e o `instalar` antigo (que pergunta no terminal) se recusa a rodar: use `--plano` e `--etapa`.

## Como funciona (para quando você quiser mexer)

- `lab/compose.yaml` sobe um nginx (`lab-gateway`): na porta `LAB_PORT` (padrão 8080) neste
  computador, e em `LAB_VPN_BIND:LAB_VPN_PORT` na VPN.
- `./lab sync` escreve `lab/generated/` (nginx, página inicial, DNS). Não edite à mão.
- O nginx acha cada serviço **pelo nome do container**, dentro da rede `lab`. Por isso um
  serviço parado não derruba o proxy: só mostra a página "parado".
- O estado "ligado/parado" dos cartões vem de um endereço interno do nginx (`/_estado/ID`),
  consultado pela página a cada 10 segundos.
- A página inicial ajusta os links ao endereço em que foi aberta: por `localhost` os cartões
  apontam para `.localhost`, pela VPN apontam para `.lab`.
- O DNS repassa os nomes que **não** são `.lab` aos servidores de nomes que o computador usava
  quando você rodou `./lab up`. Se você mudar de rede ou ligar/desligar outra VPN, faça
  `./lab down && ./lab up` para ele pegar os novos.
- Configurações opcionais em `lab/.env` (veja `.env.example`).
- `lab/compose.yaml` tem `security_opt: label=disable` no gateway por causa do SELinux
  (Fedora/Bazzite) com o HD externo. Sem isso o nginx não enxerga a pasta `generated/`.
  No Debian/Ubuntu (sem SELinux) a linha não faz efeito.
- O ajuste `net.ipv4.ip_unprivileged_port_start=53` (em `/etc/sysctl.d/99-lab-dns.conf`) deixa o
  Podman sem root abrir as portas 53 (DNS) e 80. Foi feito pelo `./lab vpn apply`.
- O `vpn apply` deixa um arquivo `.aplicado` junto das chaves. Se as chaves ou os aparelhos mudarem
  depois, ele fica mais velho que o `state.json`, e o Assistente sabe que falta atualizar a VPN.

## Se você formatar o computador

O que mora no **HD** (o lab, a janela, os serviços, o `.env`, os `lab.json`, o `lab/backup/`) sobrevive.
O que mora no **disco do computador** se perde: as chaves da VPN (`~/.config/lab/vpn`), o WireGuard
ativo, as regras de firewall, as imagens dos containers, o Homebrew, **o ambiente da janela
(`~/.local/share/internet-off`) e as preferências dela**.

**Antes de formatar** (ou sempre que mexer na VPN), faça um backup: aba **Backup** → "Fazer backup agora", ou
`./lab backup`. O GnuPG pede uma frase secreta e grava o arquivo criptografado em `lab/backup/`.
Guarde a frase em local seguro para a restauração. O Diagnóstico avisa se o backup está velho ou ausente.

**Depois de formatar:**

1. Instale o sistema, abra o HD criptografado e (se usar) reinstale o Homebrew.
2. `cd lab` (no HD) e `chmod +x lab`.
3. `./lab instalar`. (Ou, se quiser a janela: `cd gui && bash instalar-gui.sh`, abra o app e use a aba
   **Assistente**: ela abre sozinha quando não existe VPN.)

O assistente faz o resto, na ordem certa, e só o que falta: confere o Podman, o
`podman-compose` e o WireGuard (oferece instalar: pelo `apt` no Debian/Ubuntu, pelo Homebrew no Bazzite), **restaura as chaves** do `lab/backup/` (o celular
continua funcionando sem ler QR code de novo), grava o `.env`, ativa a VPN no sistema (pede a senha:
é o WireGuard, o firewall e a porta 53), liga os serviços (baixa as imagens de novo, **precisa de
internet**), faz um backup novo e termina com o diagnóstico.

Sem backup (chaves perdidas), ele cria uma VPN nova: pergunta o IP do computador e o nome do primeiro
aparelho e mostra o QR code. No celular, apague o túnel velho e leia o QR code novo.

O assistente serve também para a primeira instalação e pode ser rodado quantas vezes quiser.
No terminal: `--ip 10.0.0.101`, `--aparelho celular` e `--sim` (aceita tudo sem perguntar).

Dados que cada serviço guarda em **volume do Podman** (e não numa pasta do HD) também se
perdem. Confira com `podman volume ls` e, se houver algo importante, mova para uma pasta.

## Se algo não funcionar

Comece pela aba **Diagnóstico** (ou `./lab doctor`): ele confere o proxy, os serviços, a VPN, o DNS, o
firewall e o backup, e diz como consertar cada problema (com botão, quando dá). A tabela abaixo é para
quando o diagnóstico não bastar.

| Sintoma | O que olhar |
| ------- | ----------- |
| `./lab up` não abre a página no computador | `podman logs lab-gateway`; confira se a pasta `generated/` existe (`./lab sync`) |
| Celular conecta na VPN mas nada abre | o IP do computador mudou? Rode `sudo wg show wglab`: se não há `latest handshake`, o celular não está alcançando o computador |
| Abre `http://10.8.0.1` mas não `http://lab` | DNS: `./lab dns`, `podman logs lab-dns`; no celular, o túnel precisa ter o DNS `10.8.0.1` e o Chrome com "DNS seguro" **desligado** |
| `./lab up` avisa que os nomes `.lab` não subiram | porta 53 bloqueada: confira o ajuste do `sysctl` acima e o firewall (`./lab vpn apply`) |
| "cannot assign requested address" ao subir o gateway | a VPN não estava ativa antes: `./lab vpn on` e depois `./lab up` |
| Cartões sem "ligado/parado" | o gateway está com a configuração antiga: `./lab down && ./lab up` |
| Internet comum do celular falha com a VPN ligada | o DNS não achou servidores de nomes: `./lab dns` mostra as linhas `server=`; refaça `./lab down && ./lab up` |
| A janela não abre | rode `QT_DEBUG_PLUGINS=1 ~/.local/bin/internet-off 2>&1 \| tail -40` e leia a mensagem |
| `./lab vpn apply` diz que não achou o `sudo` | No Debian: como root, `apt install sudo && usermod -aG sudo SEU_USUARIO` e entre de novo na sessão |
| Celular conecta na VPN mas nada abre, e o computador usa `ufw` | `./lab vpn apply` (libera a porta do WireGuard e o tráfego da VPN no `ufw`) |
| A janela não pede a senha (nada aparece) | o sistema precisa do `pkexec` (pacote `polkit`) e de um agente de senha na sessão (o KDE e o GNOME já têm) |
| Um serviço novo não aparece | veja "Se o serviço não aparece", em "Adicionar um serviço novo" |

## Limites conhecidos

- **TV e aparelhos sem WireGuard** ficam de fora: só alcançam o lab pela VPN.
- Só **dentro de casa**: a VPN foi desenhada para o Wi-Fi da sua casa, sem abrir portas no
  roteador. Para usar de fora seria preciso IP público (e muitas operadoras não dão).
- **Links "abrir em outro player"** (Tubee): usam o endereço pelo qual você abriu. Se o player
  externo não entender `tubee.lab` ou `tubee.localhost`, ele não abre.
- **Sem HTTPS**: dentro da VPN o tráfego já vai criptografado (WireGuard), então não faz falta,
  mas o navegador pode marcar as páginas `http://` como "não seguras".
- **Debian/Ubuntu** é suportado desde a 0.7, mas foi verificado por simulação, não numa máquina Debian de verdade: se algo falhar, rode `./lab doctor` e guarde a mensagem.
- **A janela** precisa de internet uma vez para instalar (o PySide6); depois funciona sem internet.
  Algumas ações ainda só existem no terminal: `./lab add` (pasta fora de `lab/..`) e editar o `lab.json`.

## Atualizar e voltar atrás

**Atualizar:** atualize a cópia completa da Rede Off para incluir os módulos do lab, as configurações
de rede e os Containerfiles. Preserve os arquivos `.env`, backups e dados locais. Rode `./lab versao`
para conferir. Para receber as mudanças do lançador instalado, rode `bash gui/instalar-gui.sh`.

**Voltar atrás:** ao mexer em arquivos, a cópia de segurança fica ao lado (`compose.yaml.bak`, etc.).
Para desfazer a VPN: `./lab vpn off`, `sudo systemctl disable wg-quick@wglab`,
tire as linhas `LAB_VPN_*` do `.env` e rode `./lab down && ./lab up`.

### Atualizar uma instalação existente

- Rode `./lab up --build` para reconstruir os serviços. Salvos e Downloads passam a usar uma rede
  interna e um proxy de saída próprio. As portas diretas desses serviços e do Teletransporte ficam
  em loopback. Pelo celular, use o gateway do WireGuard. Mantenha na VPN apenas aparelhos aos quais
  você quer conceder acesso a arquivos e recortes.
- Rode `./lab vpn apply` para aplicar a política nova do firewall. Essa operação pede a senha
  de administrador. Confira também as regras legadas indicadas na seção de firewall.
- Instale GnuPG e um pinentry compatível com seu terminal ou ambiente gráfico. Faça e verifique
  um novo backup antes de remover os backups JSON antigos.
- Para atualizar o lançador já instalado, rode `bash gui/instalar-gui.sh`. A janela volta sozinha
  quando o caminho e o volume conhecidos reaparecem. Se o HD montar em outro endereço, ou se o
  volume no caminho antigo mudar, selecione e confirme a origem pela janela.
- Os builds Android usam JDK 17, Android SDK 35, AGP 8.13.2, Kotlin 2.3.0 e Gradle 8.14.8.
  Configure o SDK pelo Android Studio ou em `local.properties`. Para acesso HTTP no celular,
  use os endereços `.lab` ou `10.8.0.1` pela VPN.
