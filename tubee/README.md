# Tubee

**Sua biblioteca de vídeos, do jeito que você já organizou.**

O Tubee transforma uma pasta cheia de vídeos em um site simples e bonito, que você abre no computador ou no celular Sem conta, sem nuvem, sem cadastro de filmes. Você guarda os vídeos em pastas como sempre fez, e o Tubee cuida do resto.

Este manual tem duas partes. A primeira (até "Quando algo não funciona") é para usar. A segunda ("Para quem gosta de detalhes") é a referência técnica: variáveis, rotas, segurança e como tudo funciona por dentro.

---

## O que vem no Tubee

- Cada **pasta** vira uma **categoria**. Pastas dentro de pastas viram subcategorias.
- **Continua de onde você parou**, no computador e no celular.
- **Legendas** (`.srt` e `.vtt`) aparecem sozinhas quando estão ao lado do vídeo.
- Toca **MP4** direto e **converte MKV** na hora, sem perder qualidade.
- Funciona bem no **celular**, com gestos de toque.
- Tem um **cofre** para esconder pastas de curiosos.
- **Nunca mexe nos seus arquivos.** A pasta de vídeos é só lida, jamais alterada.

## Antes de começar

Você vai precisar de três coisas:

1. **Podman** (ou Docker) com compose. No Linux Mint ou Ubuntu: `sudo apt install podman podman-compose`. No **Bazzite** (e outros Fedora Atomic) o Podman já vem instalado; se `podman compose version` reclamar, falta só o compose: `pip install --user podman-compose`.
2. Uma **pasta com seus vídeos**, em qualquer disco.
3. Uns cinco minutos.

Não precisa instalar mais nada. O `ffmpeg`, que converte e gera as miniaturas, já vem dentro do container.

## Montagem

**Passo 1. Baixe o Tubee.**
Use o botão verde *Code → Download ZIP* aqui no GitHub e extraia, ou rode `git clone`. Depois entre na pasta do projeto.

**Passo 2. Rode o assistente.**

```bash
./tubee
```

Se aparecer "Permissão negada", rode `chmod +x tubee` antes, ou use `bash tubee`.

Na primeira vez, o assistente faz só duas perguntas: **qual é a pasta com os seus vídeos** (pode arrastar a pasta do gerenciador de arquivos para a janela do terminal) e **se você quer abrir o Tubee também no celular**. Ele confere se a pasta existe e tem vídeos, monta o Tubee e liga. No final mostra o endereço para abrir, com um QR code para o celular (gerado pelo próprio Tubee, sem instalar nada no computador).

**Deu certo se** você abrir **http://localhost:8000** e ver suas pastas como cartões. Se aparecer uma tela dizendo que não achou a pasta de vídeos ou que ela está vazia, o próprio Tubee explica o que ajustar.

### Comandos do dia a dia

| Comando | O que faz |
| --- | --- |
| `./tubee` | Liga o Tubee (se estiver parado) e mostra o endereço de acesso |
| `./tubee parar` | Desliga o Tubee. Seus vídeos e o progresso continuam guardados |
| `./tubee status` | Mostra se está rodando, a pasta de vídeos e o endereço |
| `./tubee pasta` | Escolhe ou troca a pasta de vídeos |
| `./tubee celular sim` / `nao` | Liga ou desliga o acesso pelo celular e pela TV |
| `./tubee porta 8080` | Troca a porta, se a 8000 estiver ocupada |
| `./tubee logs` | Acompanha o registro, útil quando algo não funciona |
| `./tubee atualizar` | Remonta o Tubee depois de baixar uma versão nova |
| `./tubee autostart` | Liga o Tubee junto com o computador (Podman; veja abaixo) |

`./tubee ajuda` lista tudo. O script detecta sozinho se você usa Podman ou Docker.

### Prefere configurar à mão?

```bash
cp .env.example .env
```

Abra o `.env` num editor de texto e troque a linha `TUBEE_VIDEOS` pelo caminho da sua pasta de vídeos (por exemplo `TUBEE_VIDEOS=/media/meu-disco/videos`). Depois:

```bash
mkdir -p data
podman network create lab 2>/dev/null || true   # rede usada pelo compose; o ./tubee cria sozinho
podman compose up -d --build
```

Se o seu `podman` não conhece o `compose`, use `podman-compose` no lugar. Quem usa Docker troca `podman` por `docker`.

### Prefere sem compose?

```bash
podman build -t tubee -f Containerfile .
podman run -d --name tubee -p 127.0.0.1:8000:8000 \
  --security-opt label=disable \
  -v /caminho/dos/seus/videos:/videos:ro \
  -v ./data:/data \
  tubee
```

Atenção ao `-v`: ele tem três partes, `pasta-no-seu-pc:pasta-dentro-do-container:opções`. O destino precisa ser exatamente `/videos`, e o `:ro` significa "somente leitura".

## Organizando seus vídeos

```
videos/
├── Cursos de Python/
│   ├── Aula 01 - Introdução.mp4
│   ├── Aula 01 - Introdução.pt.srt
│   ├── Aula 02 - Variáveis.mkv
│   └── Projetos/
│       └── Projeto 1.mp4
├── Ver depois/
└── Gravações/
```

Regras simples:

- **Pasta é categoria.** Não existe cadastro, o que está no disco é o que aparece.
- **O nome do arquivo é o título.** Sem a extensão.
- **A ordem é natural**: "Aula 2" vem antes de "Aula 10".
- **Formatos aceitos:** `mp4`, `m4v`, `webm` e `mkv`.
- **Legenda:** deixe o `.srt` ou `.vtt` na mesma pasta, com o mesmo nome do vídeo. Para indicar o idioma, ponha depois do nome: `Aula 01.pt.srt`, `Aula 01.en.srt`, `Aula 01.pt-BR.srt`.
- **Arquivos e pastas que começam com ponto** (`.assim`) são ignorados.

**Para adicionar vídeos**, basta colocar o arquivo na pasta. Em até 30 segundos o Tubee percebe; é só recarregar a página.

## No dia a dia

**Continuar assistindo.** A tela inicial mostra os vídeos que você começou e não terminou. Na lista, "visto" aparece nos que você assistiu até o fim. Quando um vídeo acaba, o próximo da mesma pasta abre e começa sozinho (se o navegador do celular bloquear, é só tocar em ▶).

**Buscar.** Use o campo no topo ou aperte a tecla `/`. A busca encontra vídeos e categorias pelo nome ou pelo caminho das pastas.

**No computador (teclado):**

| Tecla         | O que faz                |
| ------------- | ------------------------ |
| Espaço ou `K` | Play / pausa             |
| `←` ou `J`    | Volta 10 segundos        |
| `→` ou `L`    | Avança 10 segundos       |
| `F`           | Tela cheia               |
| `M`           | Mudo                     |
| `C`           | Liga / desliga a legenda |
| `/`           | Vai para a busca         |

**No celular (toques):**

- **Um toque** pausa ou retoma.
- **Dois toques rápidos** na lateral esquerda ou direita voltam ou avançam 10 segundos. Continue tocando para pular mais.
- **Dois toques rápidos** no meio abrem a tela cheia.
- **Segurar o dedo** coloca em velocidade 2×. Ao soltar, volta ao normal.
- O botão **⋮** abre a velocidade e as legendas.

**Reproduzir no app (Android).** Se o seu celular preferir outro player, como VLC ou mpv, o botão "reproduzir no app" abre o arquivo original nele. Nesse modo o Tubee não salva o progresso nem carrega as legendas.

## Player desktop no Linux

Instale com `bash tubee/desktop/instalar-player.sh`, a partir da raiz do projeto. Para atualizar o
menu **Abrir com** de uma instalação existente, rode o mesmo comando com `--atalho`.
Use `--padrao` para definir o Tubee como player padrão dos formatos de vídeo registrados.

Abra vídeos pelo gerenciador de arquivos ou pelo botão **Abrir arquivos** (`Ctrl+O`). A fila local
funciona com o servidor desligado e o progresso desses arquivos fica fora da biblioteca do servidor.

Clique ou arraste na barra de progresso para ir a um ponto do vídeo. Ao chegar ao fim,
use **Play** ou **Espaço** para repetir. A fila local continua avançando enquanto houver outro arquivo.

- **J** preenche a janela. Arraste pelos 36 pixels superiores para movê-la.
- **F** alterna a tela cheia. Nos dois modos, mova o mouse para revelar os controles.
  **Esc** volta ao modo anterior.
- Em vídeos verticais, a fila se recolhe. Use **↑** e **↓** para ir ao vídeo anterior ou seguinte.
  O botão da fila permite reabri-la.

## Usando pelo celular (ou outro computador)

Por padrão, só o computador onde o Tubee roda consegue abri-lo. Para liberar a rede da sua casa:

```bash
./tubee celular sim
```

O Tubee descobre o IP do computador, mostra o endereço (algo como `http://192.168.0.15:8000`) e um QR code para apontar a câmera do celular (gerado dentro do container, então não precisa de `qrencode`; se o QR não aparecer, rode `./tubee atualizar` uma vez). O celular precisa estar **no mesmo Wi-Fi**. Se o seu computador tem firewall e o celular não abrir, libere a porta: `sudo ufw allow 8000/tcp` (Ubuntu/Mint) ou `sudo firewall-cmd --add-port=8000/tcp --permanent && sudo firewall-cmd --reload` (Bazzite/Fedora).

<details>
<summary>Prefere fazer à mão?</summary>

1. No `.env`, troque para `TUBEE_BIND=0.0.0.0`.
2. Recrie o container: `podman compose up -d`.
3. Se o seu computador tem firewall, libere a porta (`sudo ufw allow 8000/tcp`, ou o `firewall-cmd` acima no Bazzite/Fedora).
4. Descubra o IP do computador com `hostname -I`. O primeiro número é o que importa, algo como `192.168.0.15`.
5. No celular, ligado no mesmo Wi-Fi, abra `http://192.168.0.15:8000` (com o seu IP).

</details>

> O Tubee não tem login. Deixe-o apenas na sua rede de casa e **não exponha na internet**. Para assistir de fora, use uma VPN como Tailscale ou WireGuard.

## O cofre: esconda pastas de curiosos

Tem uma pasta que você prefere que não apareça para qualquer um que pegue o seu celular?

1. **Marque a pasta.** Crie um arquivo vazio chamado `.oculto` dentro dela:

   ```bash
   touch "/caminho/dos/videos/Minha pasta/.oculto"
   ```

   A pasta (e tudo que está dentro) some do Tubee.
2. **Crie o PIN.** Toque no `_` ao lado da logo. Na primeira vez, o Tubee pede para você criar um PIN (mínimo de 6 caracteres).
3. **Abra o cofre.** Toque no `_` e digite o PIN. As pastas marcadas aparecem com `[oculto]` ao lado do nome.
4. **Feche** tocando no `_` de novo. Ele também fecha sozinho depois de 60 minutos.

Se preferir definir o PIN no `.env`, a variável legada `TUBEE_PIN` continua aceita. Para guardar somente o hash, retire a variável e crie o PIN pela tela.

PINs de `data/pin.txt` migram para o hash no primeiro desbloqueio bem-sucedido. A pasta extra configurada também fica atrás do PIN. O Tubee passou a usar o original para mídia privada, sem gravar remuxes em `data/cache`. As miniaturas privadas são geradas sob demanda e mantidas somente na memória do servidor. Use o player externo para formatos que o navegador não reproduz diretamente. Cópias de versões anteriores em `data/cache` devem ser removidas ou movidas para um volume criptografado.

**Esqueceu o PIN?** Apague o arquivo `data/pin.hash` (e a linha `TUBEE_PIN`, se usou) e crie outro pela tela.

> Seja realista: o cofre esconde de curiosos, não de especialistas. Ele não criptografa nada e não substitui uma senha de verdade.

## Ligar junto com o computador (Podman)

O `restart: unless-stopped` do compose só religa o Tubee sozinho com **Docker**. Com **Podman sem root** (o padrão no Bazzite), rode uma vez:

```bash
./tubee autostart
```

Ele ativa o serviço de reinício do Podman e permite que ele suba no boot, sem você precisar entrar na sessão (por baixo: `systemctl --user enable --now podman-restart.service` e `loginctl enable-linger`). Com Docker, ele só lembra de deixar o Docker ligado no boot.

**Atenção com HD externo ou secundário.** Discos montados pelo gerenciador de arquivos ficam em `/run/media/<usuário>/<nome>` e só existem depois que você entra na sessão. Se o Tubee subir antes do disco, ele abre sem vídeos (ou nem sobe). Para um disco permanente no Bazzite/Fedora Atomic, monte-o por `/etc/fstab` em `/var/mnt/<nome>` (com `nofail`) e aponte o `TUBEE_VIDEOS` para lá. Se o Tubee subiu antes do disco, `./tubee reiniciar` resolve.

## Quando algo não funciona

**A tela inicial diz que não achou a pasta de vídeos, ou que ela está vazia.**
O caminho do `TUBEE_VIDEOS` no `.env` está errado, ou a pasta não tem vídeos. Para ver o que o Tubee enxerga: `podman exec tubee ls /videos`.

**O celular não abre o Tubee.**
Confira, nesta ordem: o `.env` tem `TUBEE_BIND=0.0.0.0` e você recriou o container; a porta está liberada no firewall; o celular está no mesmo Wi-Fi; o endereço usa o IP do computador, e não `localhost`.

**O vídeo MKV fica "preparando".**
Na primeira vez, o Tubee converte o MKV para MP4. Arquivos grandes levam alguns minutos. Depois de pronto, abre na hora.

**Aparece "Formato ainda não suportado pelo Tubee."**
O Tubee só reembala o MKV, ele não recodifica. Ele funciona quando o vídeo é H.264. Vídeos em HEVC (H.265) ou AV1 não tocam. Você pode converter com o ffmpeg:

```bash
ffmpeg -i entrada.mkv -c:v libx264 -c:a aac saida.mp4
```

**Tela preta, mas com som, em um MP4.**
O navegador não entende o codec do vídeo, geralmente HEVC. No Android, use o botão "reproduzir no app".

**O vídeo funciona no navegador, mas não no app externo.**
Se a pasta é do cofre, recarregue a página do vídeo para gerar um link novo (ele vale por 30 minutos de inatividade e é revogado ao fechar o cofre).

**A porta 8000 já está em uso.**
Mude `TUBEE_PORT=8080` no `.env` e recrie o container.

**"Permission denied" ao subir o container** (Fedora, Bazzite e outras distros com SELinux).
O `compose.yaml` já traz `security_opt: label=disable`, que resolve isso sem mexer nos seus arquivos. Se você roda com `podman run` (sem compose), acrescente `--security-opt label=disable`. Evite o `:Z` na pasta de vídeos: ele reetiqueta a pasta inteira e falha em discos NTFS/exFAT.

**Quero liberar espaço.**
A pasta `data/cache` guarda os MKV convertidos. Pode apagar à vontade: o Tubee refaz quando precisar.

**Atualizei o Tubee e a tela continua igual.**
Reconstrua com `podman compose up -d --build` e force a atualização do navegador (`Ctrl+Shift+R`).

---

# Para quem gosta de detalhes

## Variáveis de ambiente

Quem usa o compose configura tudo no `.env`. Quem usa `podman run` passa com `-e`.

| Variável              | Padrão          | Para que serve                                                                      |
| --------------------- | --------------- | ----------------------------------------------------------------------------------- |
| `TUBEE_VIDEOS`        | *(obrigatória)* | Pasta de vídeos no **seu computador**. Só no compose, vira o `-v ...:/videos:ro`.   |
| `TUBEE_BIND`          | `127.0.0.1`     | Endereço de escuta no seu computador. `0.0.0.0` libera a rede local. Só no compose. |
| `TUBEE_PORT`          | `8000`          | Porta no seu computador. Só no compose.                                             |
| `TUBEE_PIN`           | *(vazio)*       | PIN do cofre. Vazio: o PIN é criado pela tela e salvo em `data/pin.hash`.            |
| `TUBEE_VAULT_MINUTES` | `60`            | Quanto tempo o cofre fica aberto depois do PIN.                                     |
| `TUBEE_SCAN_TTL`      | `30`            | Segundos entre uma leitura das pastas e a próxima.                                  |
| `TUBEE_TZ`            | (do navegador)  | Fuso do relógio do letreiro, como `America/Sao_Paulo`. O `./tubee` preenche sozinho. |
| `TUBEE_VIDEOS_DIR`    | `/videos`       | Onde o container procura os vídeos (dentro dele).                                   |
| `TUBEE_DATA_DIR`      | `/data`         | Onde o container grava os dados (dentro dele).                                      |

## Onde ficam os dados

Tudo que o Tubee grava está em `./data`:

| Caminho           | Conteúdo                                                                 |
| ----------------- | ------------------------------------------------------------------------ |
| `data/tubee.db`   | Banco SQLite com o progresso de cada vídeo.                              |
| `data/cache/`     | MKV convertidos para MP4 e miniaturas (`thumbs/`). Pode apagar sem medo. |
| `data/pin.hash`    | Hash com salt do PIN do cofre (permissão 600).                       |

Para fazer backup do que importa, copie `data/tubee.db` e `data/pin.hash`.

## Como o MKV é tocado

O navegador não toca MKV, mas toca MP4. Quando você abre um MKV:

1. O `ffprobe` olha os codecs.
2. Se o vídeo for **H.264**, o `ffmpeg` troca só a "embalagem" para MP4 (`-c:v copy`). O áudio é copiado se já for AAC; senão vira AAC 192k. O arquivo ganha `faststart` para começar rápido.
3. O resultado fica em `data/cache/<id>.mp4` e é reaproveitado, até o MKV original mudar.
4. Outros codecs de vídeo (HEVC, AV1...) ainda não são suportados. Não há transcodificação.

MP4, M4V e WebM tocam direto, sem conversão. A entrega usa HTTP Range, que é o que permite pular para qualquer ponto e voltar 10 segundos sem esperar.

## Rotas

| Rota                                                     | O que entrega                                                                      |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `/`                                                      | Tela inicial (continuar assistindo, categorias).                                   |
| `/c/{id}`                                                | Uma categoria.                                                                     |
| `/watch/{id}`                                            | O player.                                                                          |
| `/search?q=`                                             | Busca.                                                                             |
| `/media/{id}`                                            | Vídeo tocável no navegador (com Range).                                            |
| `/file/{id}/{nome}`                                      | Arquivo **original**, para players externos. Pastas do cofre exigem o token `?t=`. |
| `/thumb/{id}`                                            | Miniatura.                                                                         |
| `/sub/{id}`                                              | Legenda, convertida para WebVTT.                                                   |
| `/api/progress/{id}`                                     | Grava o progresso de reprodução.                                                   |
| `/vault`, `/vault/setup`, `/vault/unlock`, `/vault/lock` | Cofre.                                                                             |
| `/refresh`                                               | Força uma nova leitura das pastas (POST).                                          |

Os IDs são derivados do caminho do arquivo. Isso mantém o progresso e os links estáveis enquanto o arquivo não mudar de lugar.

## Segurança, em poucas palavras

- **Sem login e sem HTTPS.** Foi feito para a rede de casa. Não exponha na internet.
- **Só serve o que o scan encontrou.** Nenhum caminho vindo da URL é usado para abrir arquivos; tudo passa por um ID conhecido.
- **Os vídeos são montados como somente leitura.**
- **O cofre** esconde as pastas marcadas com `.oculto`: elas nem entram no índice enquanto o cofre está fechado. A abertura cria uma sessão revogável que expira sozinha. Cinco PINs errados bloqueiam por um minuto.
- **Links de "reproduzir no app"** carregam um token assinado, válido para um único vídeo por 6 horas. Trocar o PIN invalida todos.

## Estrutura do código

```
app/
  main.py        rotas: páginas, mídia, miniaturas, API do player e cofre
  scanner.py     lê as pastas e monta categorias, vídeos e legendas
  media.py       ffprobe, remux de MKV e miniaturas
  streaming.py   entrega com HTTP Range
  subtitles.py   detecta .srt/.vtt e converte para WebVTT
  vault.py       PIN, cookie do cofre e tokens de arquivo
  links.py       links para players externos (Android)
  db.py          progresso de reprodução (SQLite)
  config.py      variáveis de ambiente
  templates/     páginas HTML (Jinja2)
  static/        CSS e JavaScript (sem frameworks)
tubee             configurador: assistente, iniciar/parar, endereço e QR code
compose.yaml     sobe o container
Containerfile    receita da imagem (Python + ffmpeg)
```

Tecnologias: Python, FastAPI, Jinja2, SQLite e ffmpeg. O front-end é HTML, CSS e JavaScript puros.

## Personalização

- **Fundo do site:** salve uma imagem em `app/static/img/bg.jpg`. Sem ela o fundo fica escuro, com uma grade de pontinhos.
- **Logo:** troque `app/static/img/logo.png`.
- **Cor de destaque:** é a variável `--gold` no começo de `app/static/css/style.css`.

## Rodando sem container (para desenvolver)

Com `ffmpeg` e Python instalados:

```bash
pip install -r requirements.txt
TUBEE_VIDEOS_DIR=/caminho/dos/videos TUBEE_DATA_DIR=./data \
  uvicorn app.main:app --reload
```

---

## Licença

[MIT](LICENSE). Use, modifique e compartilhe à vontade.
