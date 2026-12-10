# Pesquisa Reversa de Imagens

Aplicação web leve em Python (só o servidor usa a biblioteca padrão; o **Pillow** é usado para limpar metadados) para hospedar imagens temporariamente e gerar links diretos de busca reversa para **Google Lens**, **Yandex**, **Bing**, **TinEye**, **SauceNAO** e **IQDB**.

## Como rodar

### Modo local

```bash
./start.sh
```

### Publicação temporária opcional

Use `PESQUISA_REVERSA_TUNNEL=cloudflared` no ambiente do Compose de Ferramentas. Para rodar o
servidor diretamente:

```bash
python3 server.py --tunnel
```

Isso sobe o servidor local e habilita o túnel via **Cloudflare Tunnel (`cloudflared`)** *sob demanda*: ele só liga quando você confirma a publicação de uma imagem e desliga sozinho quando a última expira ou é apagada. Se o `cloudflared` não estiver instalado no sistema, a versão fixada é baixada para `./bin/cloudflared` e verificada com SHA-256. Você pode acessar por `http://localhost:8000` normalmente que os links enviados aos buscadores já sairão com a URL pública do túnel.

Provedores suportados em `--tunnel`:
- `cloudflared` (padrão; baixado automaticamente se faltar)
- `serveo` (usa `ssh`)
- `localhost.run` (usa `ssh`)

### Apenas local / VPS

```bash
python3 server.py
```

## Variáveis de ambiente opcionais

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `HOST` | `127.0.0.1` fora do Compose | Endereço de escuta |
| `PORT` | `8000` | Porta HTTP |
| `IMAGE_TTL_SECONDS` | `1800` (no container: `600`) | Tempo até a imagem expirar e ser apagada (em segundos) |
| `MAX_FILE_SIZE_MB` | `15` | Tamanho máximo por imagem |
| `UPLOAD_DIR` | `./uploads` | Pasta de armazenamento temporário |
| `PUBLIC_BASE_URL` | *(automático)* | URL pública base usada nos links gerados |
| `STRIP_METADATA` | `1` | Higieniza imagens no modo local. Quando a publicação está ativa, a limpeza é obrigatória. |
| `MAX_LIVE_FILES` | `50` | Máximo de imagens guardadas ao mesmo tempo |

## Privacidade (o que sai do seu computador)

Para os buscadores baixarem a imagem, ela precisa ficar acessível na internet. Por isso:

- O túnel só existe enquanto há imagem publicada (e só quando você envia uma).
- A internet enxerga **apenas** `GET /media/<nome-aleatório>`. Página, upload, apagar e status ficam só no servidor privado.
- Antes de publicar, o servidor higieniza JPEG, PNG e WebP. Converta GIFs para um formato aceito.
- Os buscadores recebem a imagem e a URL do túnel. A expiração remove a cópia no servidor local. Os buscadores podem guardar as próprias cópias.

## Testes

```bash
python3 -m unittest discover -s tests -v
```
