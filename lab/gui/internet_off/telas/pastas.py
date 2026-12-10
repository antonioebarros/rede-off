"""Tela Pastas: escolher visualmente onde ficam os dados de cada serviço (.env)."""
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .. import dialogos, tema

SERVICOS_PASTAS = [
    ("tubee", "Tubee", [
        ("TUBEE_VIDEOS", "Pasta dos vídeos", ""),
        ("TUBEE_VIDEOS_EXTRA", "Pasta temporária / criptografada (opcional)", ""),
    ]),
    ("tubee-downloads", "Tubee Downloads", [
        ("DL_VIDEOS", "Pasta dos vídeos", ""),
        ("DL_MUSIC", "Pasta das músicas (opcional)", "./data/sem-musica"),
    ]),
    ("pirata", "Rádio Pirata", [
        ("MUSIC_PATH", "Pasta das músicas", ""),
        ("MUSIC_EXTRA_PATH", "Pasta temporária / criptografada (opcional)", ""),
    ]),
    ("legal", "Lêgal", [
        ("LIVREX_BOOKS", "Pasta dos livros", "./livros"),
    ]),
    ("salvos", "Salvos", [
        ("SALVOS_DATA", "Pasta dos artigos salvos", "Dados/salvos_aqui"),
    ]),
    ("teletransporte", "Teletransporte", [
        ("TELETRANSPORTE_DIR", "Pasta de recebidos", "Dados/teletransporte"),
    ]),
    ("wiki", "wiki_", [
        ("WIKI_DIR", "Pasta dos arquivos .zim", "Dados/wikipedia"),
    ]),
]


def _ler_env(caminho: Path) -> dict[str, str]:
    dados: dict[str, str] = {}
    if not caminho.is_file():
        return dados
    for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        s = linha.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        dados[k.strip()] = v.strip().strip('"').strip("'")
    return dados


def _gravar_env(pasta_servico: Path, atualizacoes: dict[str, str]) -> None:
    env_path = pasta_servico / ".env"
    if not env_path.exists():
        exemplo = pasta_servico / ".env.example"
        linhas = exemplo.read_text(encoding="utf-8", errors="replace").splitlines() if exemplo.is_file() else []
    else:
        linhas = env_path.read_text(encoding="utf-8", errors="replace").splitlines()

    pendentes = dict(atualizacoes)
    novas: list[str] = []
    for linha in linhas:
        s = linha.strip()
        substituida = False
        if s and not s.startswith("#") and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in pendentes:
                novas.append(f"{k}={pendentes.pop(k)}")
                substituida = True
        if not substituida:
            novas.append(linha)

    for k, v in pendentes.items():
        novas.append(f"{k}={v}")

    env_path.write_text("\n".join(novas).rstrip() + "\n", encoding="utf-8")


class _LinhaPasta(QWidget):
    def __init__(self, pasta_servico: Path, sid: str, nome: str, var: str, rotulo: str, padrao: str, ao_salvar):
        super().__init__()
        self.pasta_servico = pasta_servico
        self.sid = sid
        self.nome = nome
        self.var = var
        self.padrao = padrao
        self.ao_salvar = ao_salvar
        self.opcional = "(opcional)" in rotulo or var.endswith(("_EXTRA", "_EXTRA_PATH"))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(4)

        topo = QHBoxLayout()
        lbl = QLabel(f"{rotulo}  <span style='color:{tema.MUDO}; font-size:12px;'>({var})</span>")
        self.status = QLabel()
        self.status.setStyleSheet("font-size: 12px;")
        topo.addWidget(lbl, 1)
        topo.addWidget(self.status)
        lay.addLayout(topo)

        linha = QHBoxLayout()
        linha.setSpacing(8)
        self.campo = QLineEdit()
        self.campo.setFont(tema.fonte_mono(13))
        if padrao:
            self.campo.setPlaceholderText(f"Padrão: {padrao}")
        self.campo.returnPressed.connect(self._salvar_digitado)

        self.btn_escolher = QPushButton("Escolher…")
        self.btn_escolher.clicked.connect(self._escolher)
        self.btn_salvar = QPushButton("Salvar")
        self.btn_salvar.clicked.connect(self._salvar_digitado)
        self.btn_abrir = QPushButton("Abrir")
        self.btn_abrir.clicked.connect(self._abrir)

        linha.addWidget(self.campo, 1)
        linha.addWidget(self.btn_escolher)
        linha.addWidget(self.btn_salvar)
        if self.opcional:
            self.btn_limpar = QPushButton("Limpar")
            self.btn_limpar.clicked.connect(self._limpar)
            linha.addWidget(self.btn_limpar)
        linha.addWidget(self.btn_abrir)
        lay.addLayout(linha)

    def carregar(self, env_dict: dict[str, str]):
        valor = env_dict.get(self.var, "")
        self.campo.setText(valor)
        self._atualizar_status(valor)

    def _caminho_efetivo(self, valor: str) -> Path | None:
        bruto = valor.strip() or self.padrao
        if not bruto or bruto.startswith("/caminho/"):
            return None
        p = Path(bruto)
        if not p.is_absolute():
            p = (self.pasta_servico / p).resolve()
        return p

    def _atualizar_status(self, valor: str):
        efetivo = self._caminho_efetivo(valor)
        if efetivo is None:
            if self.opcional:
                self.status.setText("opcional (não definida)")
                self.status.setStyleSheet(f"color: {tema.MUDO}; font-size: 12px;")
            else:
                self.status.setText("não configurada")
                self.status.setStyleSheet(f"color: {tema.AMARELO}; font-size: 12px;")
            self.btn_abrir.setEnabled(False)
        elif efetivo.is_dir():
            self.status.setText("✓ pasta encontrada")
            self.status.setStyleSheet(f"color: {tema.ACENTO}; font-size: 12px;")
            self.btn_abrir.setEnabled(True)
        else:
            self.status.setText("! pasta não encontrada")
            self.status.setStyleSheet(f"color: {tema.AMARELO}; font-size: 12px;")
            self.btn_abrir.setEnabled(False)

    def _escolher(self):
        atual = self._caminho_efetivo(self.campo.text())
        inicio = str(atual) if atual and atual.exists() else str(self.pasta_servico.parent)
        escolhida = QFileDialog.getExistingDirectory(self, f"Escolher pasta — {self.nome}", inicio)
        if not escolhida:
            return
        self.campo.setText(escolhida)
        self._gravar(escolhida)

    def _salvar_digitado(self):
        self._gravar(self.campo.text().strip())

    def _limpar(self):
        self.campo.setText("")
        self._gravar("")

    def _gravar(self, valor: str):
        if not valor and not self.opcional:
            QMessageBox.information(self, "Pastas", f"Informe ou escolha uma pasta para {self.var}.")
            return
        updates = {self.var: valor}
        if self.sid == "tubee-downloads" and self.var == "DL_MUSIC":
            updates["DL_MUSIC_ENABLED"] = "0" if valor == "./data/sem-musica" else "1"
        try:
            _gravar_env(self.pasta_servico, updates)
        except OSError as e:
            QMessageBox.warning(self, "Pastas", f"Não consegui salvar em {self.pasta_servico / '.env'}: {e}")
            return
        self._atualizar_status(valor)
        self.ao_salvar(self.sid, self.nome)

    def _abrir(self):
        efetivo = self._caminho_efetivo(self.campo.text())
        if efetivo and efetivo.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(efetivo)))


class TelaPastas(QWidget):
    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self.pasta_raiz = cliente.lab_path.parent.parent
        self._rodando: set[str] = set()
        self._linhas: list[_LinhaPasta] = []

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(28, 20, 28, 20)
        raiz.setSpacing(12)

        titulo = QLabel("Pastas de dados dos serviços")
        titulo.setStyleSheet("font-size: 16px; font-weight: 600;")
        sub = QLabel(
            "Escolha pelo seletor onde cada serviço lê ou grava seus arquivos. "
            "As alterações são salvas no arquivo <code>.env</code> de cada serviço."
        )
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color: {tema.MUDO};")
        raiz.addWidget(titulo)
        raiz.addWidget(sub)

        conteudo = QWidget()
        col = QVBoxLayout(conteudo)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)

        for sid, nome, campos in SERVICOS_PASTAS:
            pasta_s = self.pasta_raiz / sid
            if not pasta_s.is_dir():
                continue
            cartao = QFrame()
            cartao.setObjectName("cartao")
            cl = QVBoxLayout(cartao)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(8)
            cab = QLabel(nome)
            cab.setFont(tema.fonte_mono(15, True))
            cl.addWidget(cab)
            for var, rotulo, padrao in campos:
                if padrao.startswith("Dados/"):
                    padrao = str(self.pasta_raiz.parent / padrao)
                linha = _LinhaPasta(pasta_s, sid, nome, var, rotulo, padrao, self._apos_salvar)
                self._linhas.append(linha)
                cl.addWidget(linha)
            col.addWidget(cartao)

        col.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(conteudo)
        raiz.addWidget(rolagem, 1)

    def ao_mostrar(self):
        cache_env: dict[Path, dict[str, str]] = {}
        for linha in self._linhas:
            if linha.pasta_servico not in cache_env:
                cache_env[linha.pasta_servico] = _ler_env(linha.pasta_servico / ".env")
            linha.carregar(cache_env[linha.pasta_servico])

    def atualizar_status(self, dados):
        sv = (dados or {}).get("servicos", [])
        self._rodando = {s["id"] for s in sv if s.get("estado") == "running"}

    def _apos_salvar(self, sid: str, nome: str):
        if sid in self._rodando:
            if dialogos.confirmar(
                self, "Reiniciar serviço",
                f"Pasta salva em {sid}/.env.\n\nO {nome} está ligado — deseja reiniciar agora para usar a nova pasta?",
                sim="Reiniciar agora", nao="Depois",
            ):
                self.cliente.executar(["restart", sid], f"reiniciar o {nome}")
        else:
            QMessageBox.information(self, "Pastas", f"Pasta salva em {sid}/.env.")
