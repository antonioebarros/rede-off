# Tubee Downloads

Baixe vídeos e áudios direto para a sua biblioteca, escolhendo **qualidade**, **faixa de áudio**
(quando o vídeo tem mais de uma), **legendas** e **pasta de destino**. Da mesma família do Tubee:
os vídeos caem numa pasta da sua biblioteca e aparecem lá.

Usa o [yt-dlp](https://github.com/yt-dlp/yt-dlp), que funciona com YouTube e com milhares de outros sites.

## Começar

    ./downloads.sh

Na primeira vez ele pergunta a pasta de vídeos (já sugere a do Tubee), a pasta de músicas
(opcional, a do Radio X) e a porta; constrói a imagem e inicia. Abra http://localhost:8120.

    ./downloads.sh start      inicia
    ./downloads.sh stop       para
    ./downloads.sh status     rodando ou não, pastas, versão do yt-dlp
    ./downloads.sh setup      muda pastas, porta ou quem pode acessar
    ./downloads.sh logs       registros (Ctrl+C sai)
    ./downloads.sh update     baixa um yt-dlp novo

Precisa de Podman e de um provedor de compose (`sudo apt install podman podman-compose`).

## Como usar

1. Cole o link do vídeo e clique em **analisar** (ainda não baixa nada).
2. Escolha o que quer:
   - **vídeo** (vai para a biblioteca do Tubee) ou **só áudio** (vai para a do Radio X, em .m4a);
   - **qualidade**: "automática" escolhe até 1080p em H.264, que toca bem em qualquer navegador e celular;
   - **faixa de áudio**: aparece quando o vídeo tem mais de um idioma (ex.: original e dublagem);
   - **legendas**: viram `.srt` ao lado do vídeo, no formato que o Tubee reconhece;
   - **pasta**: uma existente ou uma nova.
3. Clique em **baixar**. Acompanhe na lista: progresso, velocidade, cancelar.

Os downloads rodam um de cada vez. Cada vídeo tem uma faixa de áudio só no arquivo (os navegadores
não deixam trocar de faixa dentro do mesmo arquivo); para ter original e dublagem, baixe duas vezes.

## Quando algum site para de funcionar

Sites mudam, e o yt-dlp precisa acompanhar. Se aparecer "Não consegui ler esse vídeo":

    ./downloads.sh update

Isso baixa um yt-dlp novo e refaz a imagem. A versão atual aparece no rodapé da página.

## Segurança

O Tubee Downloads faz o seu PC baixar coisas, então vem fechado por padrão:

- **Só este PC** abre o serviço (`DL_BIND=127.0.0.1`). Liberar para a rede (`./downloads.sh setup`)
  permite que outros aparelhos mandem o seu PC baixar coisas e encher o disco.
  **Nunca exponha na internet.**
- **Só a internet pública:** o link que você cola não pode apontar para a sua rede (localhost,
  192.168.x.x, outros containers). Atenção: isso vale para o link inicial; redirecionamentos
  feitos de dentro do yt-dlp não são conferidos um a um.
- Você nunca manda opções soltas para o yt-dlp: só escolhas fechadas (qualidade, idioma, legendas, pasta),
  todas validadas. As pastas ficam presas à sua biblioteca (sem `..`).
- Antes de baixar, confere o espaço livre (mínimo de 2 GB; mude com `DL_MIN_FREE_GB`).
- Aceita só os nomes `localhost`, `*.localhost`, IPs e o que estiver em `DL_HOSTS`
  (se usar outro domínio na central, coloque-o lá).

Este serviço **escreve** nas suas bibliotecas (o Tubee só lê). Ele cria arquivos e pastas dentro
delas, mas nunca apaga nem altera o que já existe.

## Limites

- Só um vídeo por vez: listas de reprodução e canais não são baixados de uma vez.
- Não faz login: vídeos privados, só para membros ou com restrição de idade não funcionam.
- Transmissões ao vivo e vídeos com DRM não são suportados.
- Cada site tem as suas regras e os seus termos de uso (o YouTube, por exemplo, não permite downloads
  fora do que ele oferece). Use por sua conta, para conteúdo que você pode guardar.
- Sites que escondem o vídeo em players próprios podem não funcionar; para esses, uma extensão de
  navegador que "vê" o tráfego (como o Video DownloadHelper) ainda é a ferramenta certa.

## Se o build falhar

A imagem copia três coisas de imagens oficiais, em vez de instalar pacotes:
o `ffmpeg` e o `ffprobe` (de `mwader/static-ffmpeg`) e o Deno (de `denoland/deno:bin`), o interpretador
de JavaScript que o yt-dlp exige para o YouTube.

- **Erro de "no space left on device" ou do `dpkg`:** falta espaço. O Podman guarda arquivos temporários em
  `/var/tmp` (o script já usa `data/tmp`, no disco do projeto) e as imagens na sua pasta pessoal.
  Veja com `df -h /var/tmp ~` e `podman system df`; libere o que sobrou de builds com `podman system prune`.
- **Falha ao baixar uma dessas imagens:** confira a internet e tente de novo.
- **Plano B para o Deno:** no `Containerfile`, apague a linha do Deno, acrescente
  `RUN apt-get update && apt-get install -y --no-install-recommends nodejs` (versão 20 ou mais nova)
  e, no `.env`, `DL_JS_RUNTIME=node`.

## Na central (lab)

O `lab.json` já vem pronto: coloque a pasta ao lado de `lab/`, rode `./lab sync` e `./lab up downloads`.
Ele abre em http://downloads.localhost:8080. Para o botão "ir para o Tubee" no topo,
defina `DL_TUBEE_URL=http://tubee.localhost:8080` no `.env`.
