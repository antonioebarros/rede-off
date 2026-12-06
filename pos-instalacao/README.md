# 🛠️ Ajudante de Pós-Instalação (Debian + Cinnamon + Privacidade + Jogos)

Guia e script automatizado para reconstruir o sistema completo do zero após formatar o computador, focado em **privacidade, estabilidade gráfica no X11, ambiente de jogos completo, preservação de hardware e isolamento de IA**.

---

## 🧭 Hardware de Referência
* **Processador:** Intel Core i5-2400 (4 núcleos / 4 threads @ 3.10 GHz)
* **Memória RAM:** 12 GB
* **Placa de Vídeo:** NVIDIA GeForce GTX 1050 Ti (4 GB VRAM)
* **Armazenamento:**
  * **SSD (120 GB):** Sistema base com criptografia LUKS (`sda5_crypt`)
  * **HD Secundário/Externo (1 TB):** Dados e Desenvolvimento com LUKS (`UUID=20ffe2dd-6984-48ed-8f5d-9f5195068ee8` montado em `/media/andb/hd2`)

---

## 🚀 Como Usar Após Formatar

Assim que você terminar a instalação limpa do Debian e plugar o HD:

### 1. Montar o HD criptografado (1 único comando):
Se o sistema for recém-instalado e ainda não montou o HD:
```bash
bash /media/andb/hd2/rede-off/pos-instalacao/montar-hd.sh
```
*(O script localiza o volume criptografado sozinho pelo UUID, pede a senha e monta automaticamente em `/media/andb/hd2`).*

Depois que o ajudante rodar a primeira vez, os comandos globais ficam instalados no sistema:
* Para montar: `montar-hd` (ou o alias `montar`)
* Para desmontar e fechar com segurança: `desmontar-hd` (ou o alias `desmontar`)

### 2. Abrir o Ajudante:
```bash
cd /media/andb/hd2/rede-off
./pos-instalacao.sh
```

---

## 📋 Módulos do Menu

```text
======================================================================
  🛠️  AJUDANTE DE PÓS-INSTALAÇÃO (DEBIAN 13 / CINNAMON)
  Privacidade · NVIDIA GTX 1050 Ti · Jogos & Vulkan · Ambiente IA
======================================================================
  1) Diagnóstico do Sistema e Discos LUKS
  2) Configurar Repositórios e Driver NVIDIA (GTX 1050 Ti)
  3) Instalar Ambiente Cinnamon (Leve e estável no X11)
  4) Otimizações de Memória (ZRAM) e Preservação do SSD
  5) Configurar Ambiente de Jogos (Vulkan, Steam, Lutris, ProtonPlus, GameMode)
  6) Instalar Softwares Essenciais (Flatpak, LibreWolf, KeePassXC)
  7) Fontes Completas, Codecs de Mídia e Player Leve (MPV)
  8) Instalar Ferramentas de Desenvolvimento (Java OpenJDK, Podman)
  9) Criar Ambiente Isolado da IA (Distrobox em /desenvolvimento)
 10) Configurar Firewall e Privacidade (UFW)
 11) Backup ou Restauração de Chaves SSH e Git
 12) Instalar Atalhos Úteis no Terminal (~/.bashrc)
 13) Montar HD Criptografado (/media/andb/hd2)
 14) Desmontar HD Criptografado (fechar com segurança)
 15) Restaurar e Ligar a Rede Off
 
  a) Executar instalação completa (passo a passo guiado)
  0) Sair
======================================================================
```

---

## 💎 Os 6 Refinamentos de Elite Implementados

1. **ZRAM + Swappiness Baixo (`vm.swappiness = 10`):**
   * Compacta memória na RAM via algoritmo ZSTD ultrarrápido (evita que a máquina use o swap lento do SSD quando a memória encher em jogos ou IA).
2. **Preservação do SSD de 120 GB:**
   * Ativa `fstrim.timer` semanal e limita o acúmulo de logs do `systemd-journald` a no máximo 200 MB.
3. **Vulkan Completo (64-bit e 32-bit):**
   * Instala `libvulkan1:i386` e `nvidia-vulkan-icd:i386`, obrigatórios para o DXVK rodar clássicos de 32 bits como *Dark Souls 1: Prepare to Die*.
4. **GameMode, MangoHud & Lutris:**
   * Otimiza a prioridade dos jogos no i5-2400 e monitora FPS, clock e temperatura da GPU em tempo real.
5. **Fontes Completas e Codecs com MPV:**
   * Instala fontes Microsoft (`ttf-mscorefonts-installer`), JetBrains Mono e Noto Emojis. Configura o MPV com aceleração de hardware por GPU (NVDEC).
6. **Backup / Restauração de Chaves SSH e Git:**
   * Faz backup seguro da pasta `~/.ssh` para o HD criptografado e restaura com 1 clique no novo sistema, já configurando nome e e-mail no Git.
