"""Testes da interface sem iniciar serviços ou alterar as preferências reais."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lab.gui.internet_off import app, tema


class AparenciaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        self.pasta = Path(self.enterContext(TemporaryDirectory()))
        self.addCleanup(self.qt.setPalette, self.qt.palette())
        self.addCleanup(self.qt.setStyleSheet, self.qt.styleSheet())
        self.enterContext(patch.object(app, "QSettings", side_effect=lambda *_:
            QSettings(str(self.pasta / "tema.ini"), QSettings.Format.IniFormat)))
        self.cliente = app.LabClient(self.pasta / "lab" / "lab")
        self.cliente.status = Mock()
        self.cliente.consultar = Mock()
        self.cliente.executar = Mock()

    def janela(self):
        janela = app.Janela(self.cliente, False, app.Config(self.pasta / "config.json"))
        janela.timer.stop()
        self.addCleanup(janela.close)
        janela.show()
        janela._recebeu(dict(gateway="running", vpn=dict(configurada=True, ativa=True),
                             servicos=[dict(id="tubee", nome="Tubee", estado="running"),
                                       dict(id="wiki", nome="Wiki", estado="exited")]), None)
        self.qt.processEvents()
        return janela

    def test_navegacao(self):
        w = self.janela()
        for width, height in [(1100, 760), (640, 500), (980, 700)]:
            w.resize(width, height)
            self.qt.processEvents()
            self.assertEqual(w.seletor.isVisible(), width == 640)
            for i in range(8):
                if w.seletor.isVisible():
                    w.seletor.activated.emit(w.seletor.findData(i))
                else:
                    w._grupo.button(i).click()
                self.qt.processEvents()
                self.assertTrue(w.telas[i].isVisible())
                self.assertEqual(w.seletor.currentData(), i)
                self.assertEqual(w._grupo.checkedId(), i)
                self.assertEqual(w.pilha.currentWidget().horizontalScrollBar().maximum(), 0)
        self.cliente.executar.assert_not_called()

    def test_cores_brilho_e_reabertura(self):
        w = self.janela()
        self.assertEqual((w.color, w.light), ("Menta", 50))
        dialog = tema.Appearance(w)
        dialog.show()
        self.qt.processEvents()
        for name, hex_color in tema.COLORS.items():
            button = dialog.buttons[name]
            button.setFocus()
            QTest.keyClick(button, Qt.Key.Key_Space)
            self.qt.processEvents()
            self.assertEqual(button.text(), "✓")
            self.assertIn(hex_color, w.logo.text())
            self.assertEqual(dialog.slider.palette().highlight().color(), QColor(hex_color))
            barra = w.inicio.medidor.itemAt(0).widget().grab().toImage()
            self.assertEqual(barra.pixelColor(barra.rect().center()), QColor(hex_color))
        dialog.slider.setFocus()
        QTest.keyClick(dialog.slider, Qt.Key.Key_Home)
        self.assertEqual(w.light, 0)
        samples = []
        for level in (0, 50, 100):
            dialog.slider.setValue(level)
            img = w.moldura.grab().toImage()
            samples.append(img.pixelColor(8, round(88 * img.devicePixelRatio())).name())
        self.assertEqual(len(set(samples)), 3)
        dialog.buttons["Lavanda"].click()
        dialog.slider.setValue(35)
        dialog.close()
        w.close()
        nova = self.janela()
        self.assertEqual((nova.color, nova.light), ("Lavanda", 35))
        self.cliente.executar.assert_not_called()

    def test_fechar_para_bandeja(self):
        w = self.janela()
        w.tem_bandeja = True
        w.config.set("fechar_para_bandeja", True)
        w.aviso_bandeja = Mock()
        self.assertEqual(w.grab().toImage().pixelColor(0, 0).alpha(), 0)
        buttons = {b.accessibleName(): b for b in w.findChildren(app.QPushButton, "windowControl")}
        buttons["Fechar"].click()
        self.assertFalse(w.isVisible())
        w.aviso_bandeja.assert_called_once()
        w.mostrar()
        self.assertTrue(w.isVisible())
        w.pode_fechar = True
        self.cliente.executar.assert_not_called()

    def test_clique_preserva_aba_sem_contorno_de_teclado(self):
        w = self.janela()
        botao = w._grupo.button(5)
        QTest.mouseClick(botao, Qt.MouseButton.LeftButton)
        self.qt.processEvents()
        self.assertTrue(botao.isChecked())
        self.assertFalse(botao.hasFocus())
        self.assertTrue(w.configuracoes.isVisible())
