# Salvos

Guarde páginas para ler depois, **offline**, na sua máquina. Da mesma família do Tubee,
Radio X e Livrex: você escolhe o que entra, e fica tudo numa pasta sua.

Cole um link: o Salvos baixa a página, extrai só o texto do artigo (sem menus, anúncios
ou scripts), guarda também as imagens e mostra num leitor limpo. Depois disso não precisa
mais de internet.

## Começar

    ./salvos.sh

Na primeira vez o script pergunta a pasta onde guardar os salvos e a porta, constrói a
imagem e inicia. Depois abra http://localhost:8110 (ou a porta que você escolheu).

Comandos diretos (sem o menu):

    ./salvos.sh start           inicia (configura na primeira vez)
    ./salvos.sh stop            para
    ./salvos.sh restart         reinicia
    ./salvos.sh status          rodando ou não, endereços, pasta de dados
    ./salvos.sh salvar LINK     salva um link direto do terminal
    ./salvos.sh setup           muda a pasta de dados, a porta ou o acesso pelo celular
    ./salvos.sh logs            acompanha os registros (Ctrl+C sai)
    ./salvos.sh update          reconstrói a imagem (depois de baixar uma versão nova)

Precisa de Podman e de um provedor de compose (`sudo apt install podman podman-compose`).

## Três jeitos de salvar

1. **Colando o link** no campo do topo da página.
2. **Atalho no navegador:** arraste "⇪ salvar no salvos" (rodapé da página inicial) para a
   barra de favoritos. Em qualquer página, clique nele: o Salvos abre com o link já preenchido,
   é só apertar Enter. Alguns sites bloqueiam atalhos; nesses, copie o link e cole.
3. **Pelo terminal:** `./salvos.sh salvar https://site.com/artigo`.

## O leitor

Texto em fonte de leitura, botões A− e A+ para o tamanho da letra, "marcar como lido" e
"excluir". O Salvos lembra onde você parou em cada artigo ("continuar lendo") e marca como
lido quando você chega ao fim.

## Onde ficam os dados

Tudo na pasta escolhida no setup (padrão `./dados`), que é uma pasta comum:

    dados/
      salvos.db                  a lista (SQLite)
      artigos/<id>/artigo.html   o texto limpo
      artigos/<id>/*.jpg|png...  as imagens do artigo

Backup = copiar a pasta. O `artigo.html` abre em qualquer navegador (as imagens apontam
para `/media/...`, então o jeito mais simples de ler é pelo próprio Salvos).

## Segurança

O Salvos baixa páginas **a partir do seu PC**, então vem fechado por padrão:

- **Só a internet pública:** endereços que apontam para a sua rede (localhost, 192.168.x.x,
  outros containers como o Tubee, roteador) são bloqueados, inclusive em redirecionamentos.
  Para liberar de propósito: `SALVOS_ALLOW_PRIVATE=1`.
- **Conteúdo salvo não executa nada:** o HTML passa por uma lista de tags permitidas; scripts,
  formulários, iframes, SVG e atributos como `onclick` são removidos, e a página tem uma
  política de segurança (CSP) que proíbe scripts que não sejam do próprio Salvos.
- **Só este PC por padrão** (`SALVOS_BIND=127.0.0.1`). Para abrir pelo celular, rode
  `./salvos.sh setup` e libere o acesso pela rede: qualquer aparelho do seu Wi-Fi poderá ler e
  apagar seus salvos. **Não exponha o Salvos na internet.**
- Aceita só os nomes `localhost`, `*.localhost`, IPs e o que estiver em `SALVOS_HOSTS`
  (separados por vírgula). Se usar outro domínio na central (`LAB_DOMAIN`), coloque-o lá.

## Limites

- Páginas que só mostram o texto depois de rodar JavaScript, ou que exigem login/assinatura,
  não funcionam (o Salvos avisa que não achou texto).
- Só páginas HTML: PDF e vídeo não são salvos.
- Até 40 imagens por artigo (8 MB cada); imagens SVG são ignoradas de propósito.
- A extração de texto é automática (a mesma ideia do "modo leitura" dos navegadores) e às
  vezes erra: sobra um trecho de menu ou falta uma parte. O botão "original ↗" abre a página.

## Na central (lab)

O Salvos já vem com `lab.json`: coloque a pasta ao lado de `lab/` e rode `./lab sync` e
`./lab up salvos`. Ele passa a abrir em http://salvos.localhost:8080.
