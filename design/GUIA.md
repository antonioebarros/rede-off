# Fósforo

![Player em menta](previa.png)

A assinatura do tema é a combinação de luz difusa, superfícies de grafite e pequenos detalhes de equipamento analógico. O símbolo de cinco barras lembra um medidor de áudio e o cursor do terminal. Use a versão monocromática para avaliar cada tela nova.

## Como montar uma tela

1. Comece com fundo grafite #101113 e painel #1C1D20. Use branco quente #F5F3ED nos títulos e cinza #B3B3B6 nos textos auxiliares.
2. Organize os elementos em múltiplos de 4 px. Deixe 8 px entre ícone e rótulo, 16 px entre controles e 24 a 32 px entre grupos.
3. Use a fonte do sistema em 15 ou 16 px no corpo e 24 a 32 px nos títulos de trabalho. Reserve títulos maiores para o conteúdo em destaque. Use monoespaçada de 12 px em metadados e 15 px em código.
4. Aplique vidro fosco à moldura externa ou à barra lateral. Use raio de 20 px na janela e 9 px nos controles. Mantenha campos e áreas de leitura opacos se houver uma imagem atrás.
5. Escolha um detalhe tátil por contexto. No player, a fita. No gerenciador de arquivos, uma pasta com aba e brilho superior. No terminal, o cursor em bloco e o caminho monoespaçado.

## Cores intercambiáveis

| Nome | Valor | Contraste com #111315 |
| --- | --- | --- |
| Menta | #96E6BC | 12,72:1 |
| Gelo | #99D5FF | 11,81:1 |
| Lavanda | #C6B4FF | 10,08:1 |
| Rosa | #FFADCA | 10,71:1 |
| Damasco | #FFBE93 | 11,56:1 |
| Mel | #F1D581 | 12,92:1 |
| Prata | #DEDDE0 | 13,77:1 |

Os valores comparam cores sólidas. Verifique o contraste novamente sobre imagens e transparências. Use uma cor por vez no botão principal, no foco e na luz ambiente. Para seleção, combine fundo elevado e marca de seleção. Para avisos, use ícone e texto explícito, como “Falha ao salvar”.

## Luz e movimento

No player, o brilho atrás da fita pulsa durante a reprodução. Para adaptar a vídeos, amostre a cor média da borda do quadro, escolha o tom mais próximo da paleta e suavize a transição durante 600 a 1000 ms. Mantenha os controles com a cor escolhida pelo usuário. Em editores, deixe a luz estática e distante do texto. Desative a pulsação quando o sistema solicitar movimento reduzido.

## Uso em outro programa web

Copie tema.css e importe antes dos estilos do aplicativo. Para mudar a cor, sobrescreva a variável na raiz.

```html
<link rel="stylesheet" href="tema.css">
<style>
  :root { --acento: #C6B4FF }
  body { background: var(--fundo); color: var(--texto); font: 16px var(--fonte) }
  .janela { padding: 24px }
  button { padding: 12px 20px }
</style>
<main class="vidro janela">
  <span class="rotulo">Preferências</span>
  <h1>Aparência</h1>
  <button class="tecla">Salvar alterações</button>
</main>
```
