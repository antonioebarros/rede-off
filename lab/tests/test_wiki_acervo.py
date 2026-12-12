from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from lab import wiki_acervo

LAB = Path(__file__).resolve().parents[1]


class WikiAcervoTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.pasta = Path(temporary.name)
        env = patch.dict(wiki_acervo.os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_pasta_inexistente_nao_e_criada(self):
        with self.assertRaisesRegex(ValueError, "Pasta do acervo indisponível"):
            wiki_acervo.arquivos(self.pasta)
        self.assertFalse((self.pasta / "acervo").exists())

    def test_acervo_lista_apenas_zim_nao_vazio_e_mostra_edicao(self):
        (self.pasta / ".env").write_text('WIKI_DIR="Meu acervo"\nWIKI_PORT=8199 # local\n')
        acervo = self.pasta / "Meu acervo"
        acervo.mkdir()
        (acervo / "incompleto.zim").touch()
        (acervo / "download.zim.part").write_bytes(b"arquivo parcial")
        with self.assertRaisesRegex(ValueError, "Nenhum arquivo .zim legível"):
            wiki_acervo.arquivos(self.pasta)
        zim = acervo / "wikipedia_pt_all_maxi_2026-02.zim"
        zim.write_bytes(b"arquivo de teste")
        self.assertEqual(wiki_acervo.arquivos(self.pasta), [zim])
        self.assertEqual(wiki_acervo.resumo(self.pasta), "Edição 02/2026")
        self.assertEqual(wiki_acervo.url_local(self.pasta), "http://127.0.0.1:8199/")

    def test_startup_falha_antes_do_compose_sem_acervo(self):
        with patch.object(sys, "path", [str(LAB), *sys.path]):
            start = runpy.run_path(str(LAB / "lab"))["start_service"]
        compose = Mock()
        with patch.dict(start.__globals__, wiki_acervo=wiki_acervo, compose_in=compose, warn=Mock()), \
                patch.object(wiki_acervo, "WIKI", self.pasta):
            self.assertFalse(start({"dir": self.pasta, "containers": ["wiki"]}, rebuild=True))
        compose.assert_not_called()

    def test_startup_exige_resposta_do_kiwix_mesmo_com_container_rodando(self):
        with patch.object(sys, "path", [str(LAB), *sys.path]):
            start = runpy.run_path(str(LAB / "lab"))["start_service"]
        (self.pasta / "acervo").mkdir()
        (self.pasta / "acervo" / "wikipedia.zim").write_bytes(b"arquivo de teste")
        with patch.dict(start.__globals__, wiki_acervo=wiki_acervo, compose_in=Mock(return_value=0),
                        container_snapshot=Mock(return_value="abc running"),
                        container_state=Mock(return_value="exited"), warn=Mock()), \
                patch.object(wiki_acervo, "WIKI", self.pasta), \
                patch.object(wiki_acervo, "verificar_http", return_value=False) as consulta:
            self.assertFalse(start({"dir": self.pasta, "containers": ["wiki"]}))
        consulta.assert_called_once_with("http://127.0.0.1:8150/")
