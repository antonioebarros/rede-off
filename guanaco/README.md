# Guanaco >_

Interface web elegante para conversar com modelos locais de Inteligência Artificial via Ollama.

Tudo é **100% offline, local e privado**: os modelos de IA e o histórico de conversas ficam guardados no seu HD externo.

---

## 🚀 Como Usar

O motor **Ollama** já vem embutido no projeto e sobe automaticamente junto com o Guanaco:

```bash
# Iniciar o Guanaco e o Ollama:
./guanaco.sh start

# Ou abrir o menu interativo:
./guanaco.sh
```

Acesse no navegador:
* **No Computador:** `http://guanaco.localhost:8080/` (ou `http://localhost:8160`)
* **No Celular (WireGuard):** `http://guanaco.lab/`

---

## 🧠 Gerenciamento de Modelos

Você pode baixar modelos novos diretamente pelo terminal com barra de progresso:

```bash
# Baixar um modelo leve e rápido (recomendado):
./guanaco.sh baixar llama3.2:1b

# Outros modelos excelentes:
./guanaco.sh baixar llama3.2:3b
./guanaco.sh baixar qwen2.5:1.5b
./guanaco.sh baixar deepseek-r1:1.5b

# Listar os modelos já instalados no HD:
./guanaco.sh modelos

# Remover um modelo para liberar espaço:
./guanaco.sh remover llama3.2:1b
```

---

## 📂 Onde os Dados Ficam

* **Modelos do Ollama:** `/media/andb/hd2/Dados/ollama` (preserva os gigabytes de modelos no HD externo)
* **Banco SQLite e Anexos:** `/media/andb/hd2/Dados/guanaco`
