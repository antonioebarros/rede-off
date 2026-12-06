# O TEMPO · Gerenciador de Tempo & Consciência (rede-off)

Aplicação web moderna, offline e privativa para gerenciamento de tempo, foco e atenção consciente, desenvolvida para pertencer à mesma família de ferramentas do **Tubee / rede-off**.

---

## 🧭 Visão Geral e Funcionalidades

### 1. 🛡️ Guardião do Tempo (Monitor de Atividades & Distrações)
* **Controle de atenção:** registre o que você vai fazer (ex: `YouTube`, `Instagram`, `Estudo de Python`, `Leitura`).
* **Dois modos de monitoramento:**
  * **Modo Livre:** cronometra o tempo que você passa na atividade para análise posterior.
  * **Modo Alarme / Limite:** estipule um teto de tempo (5m, 10m, 15m, 20m, 30m, etc.). Se atingir o limite, o app dispara um alerta sonoro suave e notificação para quebrar o transe do algoritmo.
* **Overtime:** se continuar após o limite, os dígitos passam a indicar em vermelho o tempo excedido (`+03:45`).
* **Snooze (+5m):** opção rápida de prorrogar o tempo caso precise concluir algo importante.

### 2. 🍅 Relógio Pomodoro (Para Estudos & Foco Profundo)
* Alternância inteligente de ciclos:
  * **Foco:** 25 minutos
  * **Pausa Curta:** 5 minutos
  * **Pausa Longa:** 15 minutos (a cada 4 blocos de foco concluídos)
* Barra de progresso ciano em tempo real e atualização dinâmica no título da aba (`(24:12) Foco · O Tempo`).
* Registro automático de sessões de foco no histórico diário.

### 3. 📊 Consciência Temporal & Histórico
* **Painel de métricas do dia:** tempo total registrado, tempo em foco produtivo e tempo em distrações/lazer.
* **Barra de Proporção:** visualização percentual da divisão do seu tempo (ex: 75% Foco / 25% Distração).
* **Cards de histórico:** estilo idêntico à lista de downloads do Tubee, exibindo horários de início e término, metas e opção de remoção.

### 4. ⚙️ Áudio Suave & Som Personalizado
* **Sons Sintetizados Nativos (Web Audio API):**
  * *Sino Zen (Tigela Tibetana 432Hz):* ressonância harmônica que desperta sem assustar.
  * *Marimba Suave:* acorde triádico de madeira (Dó - Mi - Sol).
  * *Chime Cristalino:* ressonância suave estilo brisa.
  * *Pulso Calmo:* batimento compassado sutil.
* **Carregar Som Próprio (.mp3, .wav, .ogg):**
  * Salvo com segurança no navegador via `IndexedDB`.
  * Botão de teste e controle de volume integrado.

---

## 🎨 Identidade Visual (Design System)
* **Fundo:** Dark Slate com grade pontilhada (*dotted grid* 22px).
* **Acento Primário:** *Chrono Cyan* (`#00e5ff` / `#06b6d4`), transmitindo precisão temporal e clareza mental.
* **Tipografia:** Estilo developer/monospace (`JetBrains Mono`, `Fira Code`).
* **Privacidade Total:** Todos os dados, configurações e áudios são salvos localmente na sua máquina (`LocalStorage` e `IndexedDB`). Nenhum dado trafega para a internet.

---

## 🚀 Como Executar

Basta abrir o arquivo `index.html` em qualquer navegador web moderno:

```bash
# Opção 1: Abrir diretamente no navegador padrão
xdg-open /media/andb/hd2/rede-off/otempo/index.html

# Opção 2: Ou servir localmente via Python (se preferir)
python3 -m http.server 8080 --directory /media/andb/hd2/rede-off/otempo
```

---

## 📁 Estrutura de Arquivos

```
otempo/
├── index.html            # Estrutura visual e abas
├── css/
│   └── style.css         # Design system (dark + dotted grid + ciano)
├── js/
│   ├── storage.js        # Gerenciador LocalStorage e IndexedDB
│   ├── audio.js          # Síntese Web Audio API e player customizado
│   ├── pomodoro.js       # Relógio e máquina de estados Pomodoro
│   ├── guardian.js       # Rastreador de atividades e limites com alarme
│   ├── history.js        # Relatórios e consciência temporal
│   └── app.js            # Inicialização, atalhos e modais
├── assets/
│   └── icon.svg          # Logotipo vetorial da aplicação
└── referencias/
    └── referencia de aparencia.png  # Referência visual do Tubee
```
