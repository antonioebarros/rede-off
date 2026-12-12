# Livrex

Biblioteca de livros pessoal, da mesma família do Tubee e do Radio X.
Cada subpasta da pasta de livros vira uma categoria; PDF e EPUB viram livros.

    livros/
      programação/            -> categoria "programação"
        python/               -> subcategoria "python"
          Fluent Python.pdf
        Clean Code.epub
      ficção/
        O Hobbit.epub

## Começar

    ./livrex.sh

Na primeira vez o script pergunta a pasta dos livros e a porta, constrói a imagem e inicia.
Depois abra http://localhost:8100 (ou a porta que você escolheu).

Comandos diretos (sem o menu):

    ./livrex.sh start      inicia (configura na primeira vez)
    ./livrex.sh stop       para
    ./livrex.sh restart    reinicia
    ./livrex.sh status     rodando ou não, endereços, pasta de livros, cofre
    ./livrex.sh qr         QR code para abrir no celular
    ./livrex.sh pin        define ou troca o PIN do cofre
    ./livrex.sh esconder   coloca uma pasta no cofre
    ./livrex.sh mostrar    tira uma pasta do cofre
    ./livrex.sh setup      muda a pasta de livros ou a porta
    ./livrex.sh logs       acompanha os registros (Ctrl+C sai)
    ./livrex.sh update     reconstrói a imagem (depois de baixar uma versão nova)
    ./livrex.sh autostart  liga o Livrex junto com o computador (veja abaixo)

Precisa de Podman e de um provedor de compose (`sudo apt install podman podman-compose` no Debian/Ubuntu/Mint).
No **Bazzite** (e outros Fedora Atomic) o Podman já vem instalado; se `podman compose version`
reclamar, falta só o compose: `pip install --user podman-compose`.

## Lêgal Desktop

No Linux, rode `bash legal/desktop/instalar-legal.sh` na raiz da Rede Off.
O instalador cria o atalho **Lêgal** e inclui o app em **Abrir com** para PDFs e EPUBs.

- **Biblioteca** acessa as pastas, capas, busca e cofre do Lêgal. Use **Continuar lendo** para retomar um livro, ou **Servidor** para trocar o endereço.
- **Locais** permite escolher uma pasta de livros ou abrir um PDF ou EPUB mesmo com o servidor desligado. O app guarda a última posição dos arquivos locais no computador.
- O leitor de EPUB tem sumário e ajuste de fonte. A biblioteca do servidor compartilha a posição por capítulo entre desktop e web. O leitor nativo de PDF tem navegação por página e zoom.
- O tema padrão é Calma Grafite. Livros do servidor são lidos em memória, com limite de 160 MiB por arquivo.

## Celular

Com o Livrex rodando, `./livrex.sh qr` desenha um QR code no terminal. Aponte a câmera do
celular (mesmo Wi-Fi do PC). Se não abrir, libere a porta no firewall:
`sudo ufw allow 8100/tcp` (Ubuntu/Mint) ou
`sudo firewall-cmd --add-port=8100/tcp --permanent && sudo firewall-cmd --reload` (Bazzite/Fedora).

## Bazzite e outras distribuições com SELinux

Não precisa mudar nada: o `compose.yaml` já traz `security_opt: label=disable`, que deixa o
container ler seus livros sem reetiquetar os arquivos. Evite `:z`/`:Z` na pasta de livros:
ele reetiqueta a biblioteca inteira e falha em discos NTFS/exFAT. Com `podman run` puro,
acrescente `--security-opt label=disable`.

## Ligar com o computador, e HD externo

`./livrex.sh autostart` ativa o serviço de reinício do Podman (sem isso, o `restart:
unless-stopped` do compose não religa o Livrex depois de reiniciar o PC). Um disco montado
pelo gerenciador de arquivos (`/run/media/<usuário>/<nome>`) só existe depois que você entra
na sessão, então o Livrex pode subir antes dele e não achar a pasta. Para um disco permanente
no Bazzite/Fedora Atomic, monte-o por `/etc/fstab` (por exemplo em `/var/mnt/livros`, com
`nofail`) e aponte `LIVREX_BOOKS` para lá (`./livrex.sh setup`). Se o Livrex subiu antes do
disco, rode `./livrex.sh start` depois que ele estiver montado.

## Cofre

Para esconder uma pasta, rode `./livrex.sh esconder` (ou crie um arquivo vazio chamado
`.privado` dentro dela). Ela some da biblioteca, da busca e do "continuar lendo".

1. Defina o PIN: `./livrex.sh pin` (4 a 12 números).
2. No navegador, clique na barrinha verde ao lado da logo e digite o PIN.
   A barrinha acende enquanto o cofre está aberto; clique de novo para trancar.
3. O cofre tranca sozinho depois de 4 horas ou quando você fecha o navegador.

O PIN só pode ser definido pelo terminal do PC, de propósito: assim ninguém na rede
consegue criar um PIN e abrir o cofre. Depois de 5 erros seguidos o Livrex trava as
tentativas por 30 segundos, e o tempo dobra a cada novo erro.

É uma proteção "anti curioso" (celular emprestado, alguém olhando a tela), não um cofre
de verdade: os arquivos continuam sem criptografia na pasta de livros e o PIN trafega
sem HTTPS dentro da sua rede. **Não exponha o Livrex na internet.**

## Como funciona

- **Pasta de livros:** só leitura. O Livrex nunca altera seus arquivos
  (só o `./livrex.sh esconder` cria o arquivo `.privado`, a seu pedido).
- **Livros novos:** aparecem sozinhos em alguns segundos.
- **Capas, em ordem de prioridade:** imagem com o mesmo nome do livro
  (`Clean Code.epub` + `Clean Code.jpg`), capa de dentro do EPUB, primeira página do PDF.
  Sem nenhuma, aparece um cartão com o título.
- **EPUB:** abre no leitor do Livrex (toque nas laterais ou setas do teclado para virar a
  página, índice, tamanho da letra). A posição fica salva no servidor, então PC e celular
  continuam do mesmo ponto, e o livro aparece em "continuar lendo".
- **PDF:** abre no leitor embutido do navegador, em outra aba.

## Atualizar para uma versão nova

Extraia o novo `livrex.tar.gz` por cima da pasta atual (o seu `.env` é mantido) e rode
`./livrex.sh update`. Suas posições de leitura, o PIN e as capas ficam no volume
`livrex-data` e não são apagados. Evite `podman compose down -v`: o `-v` apaga o volume.

## Desenvolvimento sem container

    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt            # PDFs precisam do poppler-utils instalado
    LIVREX_BOOKS_DIR=~/livros LIVREX_DATA_DIR=./data uvicorn app.main:app --reload --port 8100
