# Rede Off ⚡

Um ecossistema pessoal, modular e **100% offline**, focado em **privacidade e simplicidade**.

Projetado para rodar localmente no computador e ser acessado pelo celular através de um túnel criptografado privado com **WireGuard**, sem dependência de internet, nuvem ou servidores de terceiros.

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
| **Ferramentas ✦** | Editor de histórias estilo Word, clima offline e lista de tarefas | `http://ferramentas.localhost:8080/` | `http://ferramentas.lab/` |
| **Salvos ★** | Páginas da web guardadas para leitura offline sem distrações | `http://salvos.localhost:8080/` | `http://salvos.lab/` |
| **Guanaco 💬** | IA local e conversas offline com motor Ollama embutido | `http://guanaco.localhost:8080/` | `http://guanaco.lab/` |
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
* **Zero Telemetria:** Nenhum dado sai da sua rede local.
* **Firewall Fechado:** Os serviços escutam apenas em `127.0.0.1` e no endereço interno da VPN (`10.8.0.1`).
* **Blindagem de Segredos:** Arquivos `.env`, chaves criptográficas da VPN e dados pessoais nunca são enviados para este repositório.
