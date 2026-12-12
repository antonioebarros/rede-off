# Rede Off ⚡

Um ecossistema pessoal e modular, com serviços **locais por padrão**, focado em **privacidade e simplicidade**.

Projetado para rodar no computador e ser acessado pelo celular por um túnel privado **WireGuard**. As funções de consulta e download externos usam internet sob demanda.

---

## 🧭 Serviços Integrados

| Serviço | Para que serve | No Computador | Pelo Celular (VPN) |
|---|---|---|---|
| **Portal Central** | Página inicial e status de todos os serviços | `http://localhost:8080/` | `http://lab/` |
| **Teletransporte ⚡** | Transferência rápida de arquivos e recortes de texto (com limpeza de EXIF) | `http://teletransporte.localhost:8080/` | `http://teletransporte.lab/` |
| **Rádio Pirata 📻** | Player e transmissor das suas músicas | `http://pirata.localhost:8080/` | `http://pirata.lab/` |
| **Lêgal 📚** | Leitor e biblioteca de livros (EPUB / PDF) | `http://legal.localhost:8080/` | `http://legal.lab/` |
| **Tubee 🎬** | Streaming de vídeos pessoais com cofre privado | `http://tubee.localhost:8080/` | `http://tubee.lab/` |
| **Downloads ⬇** | Downloader local de mídias (yt-dlp) | `http://downloads.localhost:8080/` | `http://downloads.lab/` |
| **Ferramentas ✦** | Pomodoro, lista Ver Depois e pesquisa reversa de imagens | `http://ferramentas.localhost:8080/` | `http://ferramentas.lab/` |
| **Salvos ★** | Páginas da web guardadas para leitura offline sem distrações | `http://salvos.localhost:8080/` | `http://salvos.lab/` |
| **wiki_ 📖** | Wikipédia lusófona completa offline via Kiwix (com imagens) | `http://wiki.localhost:8080/` | `http://wiki.lab/` |

---

## 🛠️ Como Ligar e Desligar

Na pasta `lab/`:

```bash
# Ligar tudo (todos os serviços + proxy gateway):
./lab up

# Desligar tudo:
./lab down

# Ver o status de cada serviço:
./lab status

# Rodar diagnóstico completo (VPN, portas, firewall, DNS):
./lab doctor
```

Também há uma interface gráfica disponível no aplicativo **`internet_`** (no menu do sistema).

### Acervo offline do Wiki

Configure `WIKI_DIR` em `wiki/.env` ou na tela **Pastas** do aplicativo. A pasta deve conter os arquivos `.zim`. O portal mostra a edição quando a data aparece no nome do arquivo e a ação **Ver edições do acervo** lista os nomes completos.

- **Atualizar o servidor Kiwix.** Rode `./lab/lab update wiki` ou use a ação **Atualizar servidor Kiwix**.
- **Atualizar os artigos.** Baixe o novo ZIM pelo catálogo do Kiwix, aguarde o download terminar e coloque o arquivo em `WIKI_DIR`. Mova a edição anterior para fora dessa pasta caso queira guardar uma cópia. Depois rode `./wiki/wiki.sh restart` para carregar o acervo.

---

## 🔄 Como Reconstruir Tudo Após Formatar o Computador

Se você formatar o computador, a reconstrução é simples e rápida:

1. **Conecte o HD externo:**
   Seus arquivos de mídia (`/Dados/`) e o repositório já estão salvos no HD.

2. **Entre na pasta do lab e rode o assistente:**
   ```bash
   cd rede-off/lab
   ./lab instalar
   ```
   *O assistente instala o Podman/WireGuard se faltarem, restaura as chaves da VPN do backup local (`lab/backup/`), configura o firewall e sobe todos os serviços.*

3. **Seus aparelhos continuam conectados:**
   Como as chaves da VPN são restauradas do backup do HD, o seu celular se conecta imediatamente **sem precisar escanear QR code de novo**.

---

## 🔒 Privacidade e Segurança
* **Acesso à internet sob demanda:** Salvos busca os endereços que você importa, Downloads acessa as fontes que você escolhe e Pesquisa Reversa pode publicar temporariamente imagens que você confirmar. Serviços de mídia e leitura funcionam localmente depois de instalados.
* **Acesso local e pela VPN:** O gateway usa loopback e, quando configurado, o endereço do WireGuard. Os aparelhos autorizados na VPN compartilham o acesso aos serviços.
* **Dados locais:** Mantenha a mídia sensível e seus derivados em volumes criptografados. O Git ignora arquivos de ambiente, chaves e backups locais.
