"""Ventilador 3D: arraste imagem, GIF, vídeo ou modelo 3D, ajuste e envie pelo WiFi."""
import json
import os
import sys
import threading
import time
import traceback

from PySide6.QtCore import QObject, QPointF, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)

import cartao
import midia
import ventilador as v

CONFIG = os.path.join(v.PASTA, "config.json")

ESTILO = """
* { font-family: 'Segoe UI'; font-size: 10pt; }
QMainWindow, QDialog, QWidget#raiz { background: #14161b; }
QLabel, QCheckBox { color: #d7dbe3; }
QLabel#titulo { font-size: 12pt; font-weight: 600; color: #ffffff; }
QLabel#fraco { color: #8b93a3; }
QWidget#painel { background: #1c1f26; border-radius: 10px; }
QPushButton { background: #2a2f3a; color: #e8ebf1; border: none; border-radius: 6px; padding: 7px 12px; }
QPushButton:hover { background: #353b49; }
QPushButton:disabled { color: #5f6675; background: #22262f; }
QPushButton#principal { background: #1f8fff; color: white; font-weight: 600; padding: 10px; }
QPushButton#principal:hover { background: #3a9dff; }
QPushButton#principal:disabled { background: #23405e; color: #7f93a8; }
QListWidget { background: #14161b; color: #e8ebf1; border: 1px solid #2a2f3a; border-radius: 6px; }
QListWidget::item { padding: 7px; }
QListWidget::item:selected { background: #24466b; color: white; }
QLineEdit, QComboBox, QDoubleSpinBox { background: #14161b; color: #e8ebf1; border: 1px solid #343a47;
    border-radius: 5px; padding: 5px; }
QComboBox QAbstractItemView { background: #1c1f26; color: #e8ebf1; selection-background-color: #24466b; }
QProgressBar { background: #14161b; border: none; border-radius: 5px; height: 10px; text-align: center; color: transparent; }
QSlider::groove:horizontal { background: #343a47; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #1f8fff; border-radius: 2px; }
QSlider::sub-page:horizontal:disabled { background: #343a47; }
QSlider::handle:horizontal { background: #e8ebf1; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QSlider::handle:horizontal:disabled { background: #5f6675; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #5f6675; border-radius: 4px; background: #14161b; }
QCheckBox::indicator:checked { background: #1f8fff; border-color: #1f8fff; }
QProgressBar::chunk { background: #1f8fff; border-radius: 5px; }
"""


def _registrar():
    with open(os.path.join(v.PASTA, "erros.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S\n") + traceback.format_exc() + "\n")


class Sinais(QObject):
    pronto = Signal(object)
    erro = Signal(str)
    progresso = Signal(int, int, str)


class Tarefa(QRunnable):
    def __init__(self, funcao):
        super().__init__()
        self.funcao, self.sinais = funcao, Sinais()
        self.setAutoDelete(False)

    def run(self):
        try:
            self.sinais.pronto.emit(self.funcao(self.sinais.progresso.emit))
        except (v.ErroVentilador, ValueError) as e:
            self.sinais.erro.emit(str(e))
        except Exception as e:
            _registrar()
            self.sinais.erro.emit(f"Erro inesperado: {e}")


class Previa(QWidget):
    """Mostra o círculo do ventilador. Arrastar move a imagem, a roda do mouse dá zoom."""
    moveu = Signal(float, float)
    zoom = Signal(float)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(380, 380)
        self.imagem, self._ult = None, None

    def mostrar(self, rgb):
        self.imagem = None if rgb is None else QImage(
            rgb.tobytes(), rgb.shape[1], rgb.shape[0], rgb.shape[1] * 3, QImage.Format_RGB888).copy()
        self.update()

    def _lado(self):
        return min(self.width(), self.height()) - 8

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        n = self._lado()
        x, y = (self.width() - n) / 2, (self.height() - n) / 2
        caminho = QPainterPath()
        caminho.addEllipse(x, y, n, n)
        p.fillPath(caminho, QColor("#000000"))
        if self.imagem:
            p.save()
            p.setClipPath(caminho)
            p.drawImage(caminho.boundingRect(), self.imagem)
            p.restore()
        else:
            p.setPen(QColor("#8b93a3"))
            p.drawText(caminho.boundingRect(), Qt.AlignCenter,
                       "Arraste aqui uma imagem, GIF,\nvídeo ou modelo 3D\n\n(ou clique para escolher)")
        p.setPen(QPen(QColor("#343a47"), 2))
        p.drawEllipse(QPointF(self.width() / 2, self.height() / 2), n / 2, n / 2)

    def mousePressEvent(self, e):
        if self.imagem is None:
            self.window().escolher()
        else:
            self._ult = e.position()

    def mouseMoveEvent(self, e):
        if self._ult is not None:
            d = e.position() - self._ult
            self._ult = e.position()
            self.moveu.emit(d.x() / self._lado(), d.y() / self._lado())

    def mouseReleaseEvent(self, _):
        self._ult = None

    def wheelEvent(self, e):
        self.zoom.emit(1.1 if e.angleDelta().y() > 0 else 1 / 1.1)


def _deslizante(minimo, maximo, valor):
    s = QSlider(Qt.Horizontal)
    s.setRange(minimo, maximo)
    s.setValue(valor)
    return s


class Correcao(QDialog):
    """Compensa como o ventilador está montado. Vale para todos os envios seguintes."""

    def __init__(self, pai, cfg):
        super().__init__(pai)
        self.setWindowTitle("Correção do ventilador")
        f = QFormLayout(self)
        aviso = QLabel("Use se tudo aparece torto ou espelhado no ventilador, mesmo certo na prévia.\n"
                       "Vale para os próximos envios; os arquivos que já estão lá não mudam.")
        aviso.setObjectName("fraco")
        f.addRow(aviso)
        self.girar = QDoubleSpinBox()
        self.girar.setRange(-180, 180)
        self.girar.setSuffix("° no sentido horário")
        self.girar.setValue(cfg["girar"])
        self.espelhar = QCheckBox("Espelhar da esquerda para a direita")
        self.espelhar.setChecked(cfg["espelhar"])
        f.addRow("Girar tudo", self.girar)
        f.addRow("", self.espelhar)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        f.addRow(b)


# Visto duas vezes em um T40, sempre depois de apagar ou trocar arquivos. A causa não está provada.
RISCO = ("\n\nAtenção: depois de apagar ou substituir arquivos, o ventilador às vezes fica com a tela apagada, mesmo "
         "dizendo que está tocando. Se acontecer, formate o cartão, religue o ventilador da tomada e envie tudo de novo.")


class Janela(QMainWindow):
    def __init__(self, consultar=True):
        super().__init__()
        self.setWindowTitle("Ventilador 3D")
        self.setAcceptDrops(True)
        self.resize(1120, 720)
        self.cfg = {"girar": 0.0, "espelhar": False}
        try:
            with open(CONFIG, encoding="utf-8") as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.fonte = self.bin = self.atras = self.proprio = None     # atras: opção escolhida em "Fundo"
        self.aj = midia.Ajustes()
        self.i = 0
        self.est = None
        self.tarefas = set()
        self.rede = QThreadPool(self)
        self.rede.setMaxThreadCount(1)      # o ventilador atende uma conversa por vez
        self.outras = QThreadPool(self)
        self.cancelado = threading.Event()
        self.ocupado = False
        self._montar()
        self._atualizar_controles()
        self.relogio = QTimer(self, interval=1000 // v.FPS, timeout=self._passo)
        self.relogio.start()
        self.vigia = QTimer(self, interval=10000, timeout=self._consultar)
        if consultar:
            self.vigia.start()
            self._consultar()

    # ---------------------------------------------------------------- montagem
    def _montar(self):
        raiz = QWidget(objectName="raiz")
        self.setCentralWidget(raiz)
        linha = QHBoxLayout(raiz)
        linha.setContentsMargins(14, 14, 14, 14)
        linha.setSpacing(14)

        # esquerda: o que está no ventilador
        esq = QWidget(objectName="painel")
        esq.setFixedWidth(270)
        c = QVBoxLayout(esq)
        c.addWidget(QLabel("No ventilador", objectName="titulo"))
        self.conexao = QLabel("Procurando o ventilador…", objectName="fraco", wordWrap=True)
        c.addWidget(self.conexao)
        self.lista = QListWidget()
        self.lista.itemSelectionChanged.connect(self._atualizar_controles)
        self.lista.itemDoubleClicked.connect(lambda _: self._tocar())
        c.addWidget(self.lista, 1)
        h = QHBoxLayout()
        self.b_tocar = QPushButton("Mostrar", clicked=self._tocar)
        self.b_apagar = QPushButton("Apagar", clicked=self._apagar)
        h.addWidget(self.b_tocar)
        h.addWidget(self.b_apagar)
        c.addLayout(h)
        h = QHBoxLayout()
        self.b_ant = QPushButton("◀", clicked=lambda: self._mandar(v.ANTERIOR), toolTip="Anterior")
        self.b_pausa = QPushButton("Pausar", clicked=self._pausar)
        self.b_prox = QPushButton("▶", clicked=lambda: self._mandar(v.PROXIMO), toolTip="Próximo")
        for b in (self.b_ant, self.b_pausa, self.b_prox):
            h.addWidget(b)
        c.addLayout(h)
        h = QHBoxLayout()
        self.b_um = QPushButton("Repetir este", clicked=lambda: self._mandar(v.REPETIR_UM))
        self.b_todos = QPushButton("Passar todos", clicked=lambda: self._mandar(v.REPETIR_TODOS))
        h.addWidget(self.b_um)
        h.addWidget(self.b_todos)
        c.addLayout(h)
        self.b_corrigir = QPushButton("Correção do ventilador…", clicked=self._corrigir)
        c.addWidget(self.b_corrigir)
        linha.addWidget(esq)

        # centro: prévia
        meio = QVBoxLayout()
        self.titulo = QLabel("Prévia", objectName="titulo")
        meio.addWidget(self.titulo)
        self.previa = Previa()
        self.previa.moveu.connect(self._mover)
        self.previa.zoom.connect(lambda f: self.s_zoom.setValue(round(self.s_zoom.value() * f + (1 if f > 1 else -1))))
        meio.addWidget(self.previa, 1)
        dica = QLabel("Arraste para mover, use a roda do mouse para dar zoom. Preto fica transparente no ventilador.",
                      objectName="fraco", wordWrap=True, alignment=Qt.AlignCenter)
        meio.addWidget(dica)
        linha.addLayout(meio, 1)

        # direita: ajustes e envio
        dire = QWidget(objectName="painel")
        dire.setFixedWidth(320)
        c = QVBoxLayout(dire)
        c.addWidget(QLabel("Ajustes", objectName="titulo"))
        c.addWidget(QPushButton("Abrir arquivo…", clicked=self.escolher))
        self.form = f = QFormLayout()
        f.setVerticalSpacing(9)
        self.c_encaixe = QComboBox()
        for texto, chave in (("Imagem inteira", "inteira"), ("Preencher o círculo", "preencher"),
                             ("Tudo dentro do círculo", "circulo")):
            self.c_encaixe.addItem(texto, chave)
        self.s_zoom = _deslizante(10, 500, 100)
        self.s_girar = _deslizante(-180, 180, 0)
        self.s_brilho = _deslizante(10, 200, 100)
        self.s_sat = _deslizante(0, 250, 120)
        self.k_fundo = QCheckBox("Tirar o fundo liso")
        self.s_tol = _deslizante(2, 150, 40)
        self.n_inicio = QDoubleSpinBox(suffix=" s", decimals=1, singleStep=0.5, maximum=midia.MAX_SEGUNDOS)
        self.n_seg = QDoubleSpinBox(suffix=" s", decimals=1, singleStep=0.5, minimum=0.5, maximum=midia.MAX_SEGUNDOS,
                                    value=5)
        self.n_repetir = QSpinBox(suffix=" vezes", specialValueText="1 vez", minimum=1, maximum=1,
                                  toolTip="Quantas vezes toca antes de o ventilador passar para o próximo arquivo")
        self.s_incl = _deslizante(-90, 90, 15)
        self.c_eixo = QComboBox()
        for texto, chave in (("Z (impressão 3D)", "z"), ("Y (Blender, jogos)", "y"), ("X", "x")):
            self.c_eixo.addItem(texto, chave)
        self.b_cor = QPushButton("Escolher…", clicked=self._cor)
        self.c_atras = QComboBox(toolTip="Aparece onde a imagem não cobre o círculo ou é transparente")
        for texto, chave in (("Nenhum", None), ("Vinil galáctico", "galactico"), ("Vinil clássico", "classico"),
                             ("Escolher imagem ou vídeo…", "arquivo")):
            self.c_atras.addItem(texto, chave)
        self.s_giro = _deslizante(-60, 60, 33)
        self.s_giro.setToolTip("No meio fica parado; para a esquerda, gira ao contrário")
        self.s_brilho_atras = _deslizante(10, 200, 100)
        for rotulo, w in (("Encaixe", self.c_encaixe), ("Zoom", self.s_zoom), ("Girar", self.s_girar),
                          ("Brilho", self.s_brilho), ("Cores", self.s_sat), ("", self.k_fundo),
                          ("Tolerância", self.s_tol), ("Começar em", self.n_inicio), ("Duração", self.n_seg),
                          ("Repetir", self.n_repetir), ("Inclinação", self.s_incl), ("Lado de cima", self.c_eixo), ("Cor do modelo", self.b_cor),
                          ("Fundo", self.c_atras), ("Giro do fundo", self.s_giro),
                          ("Brilho do fundo", self.s_brilho_atras)):
            f.addRow(rotulo, w)
        for s in (self.s_zoom, self.s_girar, self.s_brilho, self.s_sat, self.s_tol, self.s_incl, self.s_giro,
                  self.s_brilho_atras):
            s.valueChanged.connect(self._ler_ajustes)
        for s in (self.n_inicio, self.n_seg, self.n_repetir):
            s.valueChanged.connect(self._ler_ajustes)
        for s in (self.c_encaixe, self.c_eixo):
            s.currentIndexChanged.connect(self._ler_ajustes)
        self.k_fundo.toggled.connect(self._ler_ajustes)
        self.c_atras.activated.connect(self._atras)
        c.addLayout(f)
        self.b_zerar = QPushButton("Voltar ao padrão", clicked=self._zerar)
        c.addWidget(self.b_zerar)
        c.addStretch(1)
        self.resumo = QLabel("", objectName="fraco", wordWrap=True)
        c.addWidget(self.resumo)
        h = QHBoxLayout()
        h.addWidget(QLabel("Nome"))
        self.e_nome = QLineEdit(maxLength=v.NOME_MAX)
        h.addWidget(self.e_nome)
        c.addLayout(h)
        self.b_enviar = QPushButton("Enviar para o ventilador", objectName="principal", clicked=self._enviar)
        c.addWidget(self.b_enviar)
        self.barra = QProgressBar(visible=False)
        c.addWidget(self.barra)
        self.b_cancelar = QPushButton("Cancelar", clicked=self.cancelado.set, visible=False)
        c.addWidget(self.b_cancelar)
        self.b_cartao = QPushButton("Gravar no cartão SD…", clicked=self._cartao,
                                    toolTip="Com o cartão do ventilador no leitor deste computador")
        c.addWidget(self.b_cartao)
        self.b_salvar = QPushButton("Salvar .bin no PC…", clicked=self._salvar)
        c.addWidget(self.b_salvar)
        self.aviso = QLabel("", wordWrap=True)
        c.addWidget(self.aviso)
        linha.addWidget(dire)

    # ---------------------------------------------------------------- utilidades
    def _rodar(self, funcao, pronto, piscina=None, erro=None, progresso=None):
        t = Tarefa(funcao)
        self.tarefas.add(t)

        def fim(acao, valor):
            self.tarefas.discard(t)
            acao(valor)
        t.sinais.pronto.connect(lambda r: fim(pronto, r))
        t.sinais.erro.connect(lambda m: fim(erro or self._falhou, m))
        if progresso:
            t.sinais.progresso.connect(progresso)
        (piscina or self.rede).start(t)

    def _dizer(self, texto, cor="#9fd8a4"):
        self.aviso.setStyleSheet(f"color: {cor};")
        self.aviso.setText(texto)

    def _falhou(self, msg):
        self._ocupar(False)
        self._dizer(msg, "#ff9a8a")

    def _ocupar(self, sim):
        self.ocupado = sim
        self.barra.setVisible(sim)
        self.b_cancelar.setVisible(sim)
        if sim:
            self.cancelado.clear()
            self.barra.setRange(0, 0)
        self._atualizar_controles()

    def _atualizar_controles(self):
        tem = self.fonte is not None
        tipo = self.fonte.tipo if tem else None
        pronto = (tem or self.bin is not None) and not self.ocupado
        self.b_enviar.setEnabled(pronto)
        self.b_cartao.setEnabled(pronto)
        self.b_salvar.setEnabled(tem and not self.ocupado)
        for w in (self.c_encaixe, self.s_zoom, self.s_girar, self.s_brilho, self.s_sat, self.k_fundo, self.b_zerar,
                  self.c_atras):
            w.setEnabled(tem)
        for w, mostrar in ((self.s_tol, self.k_fundo.isChecked()), (self.n_inicio, tipo == "video"),
                           (self.n_seg, tipo != "gif"), (self.n_repetir, tipo in ("video", "gif", "modelo")),
                           (self.s_incl, tipo == "modelo"),
                           (self.c_eixo, tipo == "modelo"),
                           (self.b_cor, tipo == "modelo" and any(p[3] is None for p in self.fonte.partes)),
                           (self.c_encaixe, tipo != "modelo"), (self.k_fundo, tipo != "modelo"),
                           (self.s_giro, self.aj.fundo), (self.s_brilho_atras, self.aj.fundo)):
            self.form.setRowVisible(w, bool(mostrar))
        self.n_seg.setEnabled(tem)
        ligado, sel = self.est is not None, bool(self.lista.selectedItems())
        livre = ligado and not self.ocupado
        self.b_tocar.setEnabled(livre and sel)
        self.b_apagar.setEnabled(livre and sel)
        for b in (self.b_ant, self.b_prox, self.b_pausa, self.b_um, self.b_todos):
            b.setEnabled(livre and bool(self.est["arquivos"]))
        if tem:
            seg = (midia.total(self.fonte, self.aj) / v.FPS) if tipo != "imagem" else self.aj.segundos
            mb = (v.CAUDA + seg * v.FPS * v.BYTES_QUADRO) / 1e6
            self.resumo.setText(f"{seg:.1f} s de animação, {mb:.1f} MB,".replace(".", ",")
                                + f" envio de uns {max(3, mb * 1.6):.0f} s."
                                + (f" Vai em {self._partes()} partes, porque o ventilador trava com mais de 30 s."
                                   if self._partes() > 1 else ""))
        elif self.bin is None:
            self.resumo.setText("")

    # ---------------------------------------------------------------- abrir e ajustar
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        caminhos = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if caminhos:
            self.abrir(caminhos[0])

    def escolher(self):
        tipos = " ".join("*" + x for x in midia.TODOS + (".bin",))
        nome, _ = QFileDialog.getOpenFileName(self, "Abrir", "", f"Tudo que funciona ({tipos})")
        if nome:
            self.abrir(nome)

    def abrir(self, caminho):
        if self.ocupado:
            return
        self._ocupar(True)
        self.b_cancelar.hide()
        self._dizer("Abrindo…", "#8b93a3")
        if caminho.lower().endswith(".bin"):
            def ler(_):
                with open(caminho, "rb") as f:
                    return f.read()
            self._rodar(ler, lambda d: self._aberto(caminho, None, d), self.outras)
        else:
            self._rodar(lambda _: midia.abrir(caminho), lambda f: self._aberto(caminho, f, None), self.outras)

    def _aberto(self, caminho, fonte, dados):
        self.fonte, self.bin, self.i = fonte, dados, 0
        self.titulo.setText(os.path.basename(caminho))
        self.e_nome.setText(v.nome_seguro(caminho)[:-4])
        self._dizer("")
        self.n_repetir.setValue(1)
        if dados is not None:
            quadros = v.contar_quadros(dados)
            if quadros:
                self.resumo.setText(f"Arquivo do ventilador: {quadros} quadros, {len(dados) / 1e6:.0f} MB.")
            else:
                self.resumo.setText(f"{len(dados) / 1e6:.0f} MB.")
                self._dizer("Este .bin não tem o tamanho de um arquivo do T40. Pode ser de outro modelo.", "#ffc46b")
        elif fonte.tipo == "modelo":
            self.c_eixo.setCurrentIndex(self.c_eixo.findData(fonte.em_pe))
        elif fonte.tipo == "video":
            self.n_inicio.setMaximum(max(0, fonte.duracao - 0.1))
            self.n_inicio.setValue(0)
            self.n_seg.setValue(min(fonte.duracao, 15))
            if fonte.cortado:
                self._dizer(f"Vídeo longo: carreguei só os primeiros {midia.MAX_SEGUNDOS} s.", "#ffc46b")
        self._zerar()
        self._ocupar(False)

    def _ler_ajustes(self, *_):
        a = self.aj
        a.encaixe = self.c_encaixe.currentData() if not self._modelo() else "inteira"
        a.zoom, a.girar = self.s_zoom.value() / 100, self.s_girar.value()
        a.brilho, a.saturacao = self.s_brilho.value() / 100, self.s_sat.value() / 100
        a.tirar_fundo, a.tolerancia = self.k_fundo.isChecked() and not self._modelo(), self.s_tol.value()
        a.inicio, a.segundos = self.n_inicio.value(), self.n_seg.value()
        if self.fonte is not None:          # o máximo muda com a duração
            self.n_repetir.blockSignals(True)
            self.n_repetir.setMaximum(midia.max_repetir(self.fonte, a))
            self.n_repetir.blockSignals(False)
        a.repetir = self.n_repetir.value()
        a.inclinacao, a.em_pe = self.s_incl.value(), self.c_eixo.currentData()
        a.fundo_rpm, a.fundo_brilho = self.s_giro.value(), self.s_brilho_atras.value() / 100
        self._atualizar_controles()

    def _modelo(self):
        return self.fonte is not None and self.fonte.tipo == "modelo"

    def _zerar(self):
        for s, n in ((self.s_zoom, 100), (self.s_girar, 0), (self.s_brilho, 100), (self.s_sat, 120), (self.s_incl, 15)):
            s.setValue(n)
        self.aj.dx = self.aj.dy = 0.0
        self._ler_ajustes()

    def _mover(self, dx, dy):
        if self.fonte:
            self.aj.dx = max(-1, min(1, self.aj.dx + dx))
            self.aj.dy = max(-1, min(1, self.aj.dy + dy))

    def _cor(self):
        c = QColorDialog.getColor(QColor(*self.aj.cor), self, "Cor do modelo")
        if c.isValid():
            self.aj.cor = (c.red(), c.green(), c.blue())

    # ---------------------------------------------------------------- fundo
    def _atras(self, _):
        chave = self.c_atras.currentData()
        if chave == "arquivo":
            tipos = " ".join("*" + x for x in midia.IMAGENS + midia.VIDEOS)
            nome, _ = QFileDialog.getOpenFileName(self, "Escolher o fundo", "", f"Imagem, GIF ou vídeo ({tipos})")
            if not nome:
                self._mostrar_atras()
                return
            self._ocupar(True)
            self.b_cancelar.hide()
            self._dizer("Abrindo o fundo…", "#8b93a3")

            def pronto(fonte):
                self._ocupar(False)
                self._dizer("")
                k = self.c_atras.findData("proprio")
                if k < 0:
                    k = self.c_atras.count() - 1
                    self.c_atras.insertItem(k, "", "proprio")
                self.c_atras.setItemText(k, os.path.basename(nome))
                self.proprio = fonte
                self.s_giro.setValue(0)
                self._usar_atras("proprio", fonte)

            def erro(msg):
                self._mostrar_atras()
                self._falhou(msg)
            self._rodar(lambda _: midia.abrir(nome), pronto, self.outras, erro)
        elif chave == "proprio":
            self._usar_atras(chave, self.proprio)
        else:
            if chave and not self.s_giro.value():
                self.s_giro.setValue(33)
            self._usar_atras(chave, midia.abrir_vinil(chave) if chave else None)

    def _usar_atras(self, chave, fonte):
        self.atras, self.aj.fundo = chave, fonte
        self._mostrar_atras()
        self._atualizar_controles()

    def _mostrar_atras(self):
        self.c_atras.setCurrentIndex(self.c_atras.findData(self.atras))

    def _passo(self):
        try:
            if self.fonte:
                self.i = (self.i + 1) % midia.total(self.fonte, self.aj)
                self.previa.mostrar(midia.quadro(self.fonte, self.i, self.aj))
            elif self.bin is not None:
                n = v.contar_quadros(self.bin)
                self.i = (self.i + 1) % n if n > 0 else 0
                self.previa.mostrar(v.decodificar(self.bin, self.i) if n > 0 else None)
        except Exception as e:
            self.fonte = self.bin = None
            self.previa.mostrar(None)
            self._falhou(f"Não consegui mostrar este arquivo: {e}")

    # ---------------------------------------------------------------- ventilador
    def _consultar(self):
        if not self.ocupado and not self.rede.activeThreadCount():
            self._rodar(lambda _: v.estado(), self._novo_estado, erro=self._sem_ventilador)

    def _novo_estado(self, est):
        antes = self.lista.currentItem().data(Qt.UserRole) if self.lista.selectedItems() else None
        self.est = est
        self.lista.blockSignals(True)
        self.lista.clear()
        for i, nome in est["arquivos"]:
            it = QListWidgetItem(("●  " if i == est["atual"] else "    ") + nome)
            it.setData(Qt.UserRole, nome)
            self.lista.addItem(it)
            if nome == antes:
                it.setSelected(True)
                self.lista.setCurrentItem(it)
        self.lista.blockSignals(False)
        n = len(est["arquivos"])
        self.conexao.setText("Conectado. " + ("Nenhum arquivo ainda." if not n else f"{n} arquivo{'s' * (n > 1)}."))
        self.b_pausa.setText("Pausar" if est["tocando"] else "Continuar")
        self._atualizar_controles()

    def _sem_ventilador(self, msg):
        self.est = None
        self.lista.clear()
        self.conexao.setText(msg)
        self._atualizar_controles()

    def _selecionado(self):
        itens = self.lista.selectedItems()
        return itens[0].data(Qt.UserRole) if itens else None

    def _mandar(self, codigo):
        self._rodar(lambda _: v.comando(codigo), self._novo_estado)

    def _pausar(self):
        self._mandar(v.PAUSAR if self.est and self.est["tocando"] else v.TOCAR)

    def _tocar(self):
        nome = self._selecionado()
        if nome and not self.ocupado:
            self._rodar(lambda _: v.tocar(nome), self._novo_estado)

    def _apagar(self):
        nome = self._selecionado()
        if not nome:
            return
        ultimo = self.est is not None and v.esvazia(self.est, [nome])
        aviso = ("\n\nEste é o último arquivo. Com o cartão vazio, o ventilador recusa envios até ser desligado da "
                 "tomada e ligado de novo. Para evitar isso, envie o próximo vídeo antes de apagar este.") if ultimo else ""
        if QMessageBox.question(self, "Apagar", f"Apagar {nome} do cartão do ventilador? Não dá para desfazer.{aviso}{RISCO}",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._ocupar(True)
        self.b_cancelar.hide()

        def pronto(est):
            self._ocupar(False)
            self._novo_estado(est)
            self._dizer(f"{nome} apagado." + ("" if est["arquivos"] else " O ventilador ficou vazio: religue da tomada "
                                              "antes de enviar outro vídeo."))
        self._rodar(lambda _: v.apagar(nome), pronto)

    def _corrigir(self):
        d = Correcao(self, self.cfg)
        if d.exec():
            self.cfg = {"girar": d.girar.value(), "espelhar": d.espelhar.isChecked()}
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=1)

    def _progresso(self, n, total, etapa):
        self.barra.setRange(0, total)
        self.barra.setValue(n)
        self._dizer(f"{etapa}… {100 * n // total}%", "#8b93a3")

    def _gerar(self):
        """Função que roda fora da janela e devolve os bytes do .bin (None se cancelar)."""
        if self.bin is not None:
            dados = self.bin
            return lambda prog: dados
        fonte, aj, cfg = self.fonte, midia.Ajustes(**vars(self.aj)), dict(self.cfg)

        def gerar(prog):
            # girar a imagem no sentido horário = ler a origem no sentido contrário
            conv = v.Conversor(midia.LADO, -cfg["girar"], cfg["espelhar"])
            return midia.converter(fonte, aj, conv, lambda a, b: prog(a, b, "Convertendo"), self.cancelado.is_set)
        return gerar

    def _partes(self):
        """Em quantos arquivos este envio vai: o ventilador trava com arquivos longos."""
        if self.bin is not None:
            return v.partes_de(v.contar_quadros(self.bin))
        n = midia.total(self.fonte, self.aj)
        return v.partes_de(round(self.aj.segundos * v.FPS) if n == 1 and self.fonte.tipo == "imagem" else n)

    def _salvar(self):
        nome, _ = QFileDialog.getSaveFileName(self, "Salvar", v.nome_seguro(self.e_nome.text()), "Ventilador (*.bin)")
        if not nome:
            return
        base, k = os.path.splitext(nome)[0], self._partes()
        nomes = [nome] if k == 1 else [f"{base}_{i}.bin" for i in range(1, k + 1)]
        ha = [os.path.basename(n) for n in nomes if k > 1 and os.path.exists(n)]
        if ha and QMessageBox.question(self, "Substituir", f"Já existe {' e '.join(ha)} nessa pasta. Substituir?"
                                       ) != QMessageBox.Yes:
            return
        gerar = self._gerar()
        self._ocupar(True)

        def salvar(prog):
            dados = gerar(prog)
            if dados is not None:
                for n, d in zip(nomes, v.dividir(dados), strict=True):
                    with open(n, "wb") as f:
                        f.write(d)
            return dados is not None

        def pronto(ok):
            self._ocupar(False)
            self._dizer("Salvo em " + "\ne ".join(nomes) if ok else "Cancelado.")
        self._rodar(salvar, pronto, self.outras, progresso=self._progresso)

    def _cartao(self):
        nome = v.nome_seguro(self.e_nome.text())
        self.e_nome.setText(nome[:-4])
        achados = cartao.cartoes()
        if not achados:
            QMessageBox.information(self, "Cartão SD", "Não encontrei cartão neste computador.\n\n"
                                    "Desligue o ventilador, tire o cartão, coloque no leitor e tente de novo.")
            return
        textos = [f"{r}  {rot or 'sem nome'}  ({livre / 1e9:.1f} GB livres)" for r, rot, livre in achados]
        texto, ok = QInputDialog.getItem(self, "Cartão SD", "Gravar em qual unidade?", textos, 0, False)
        if not ok:
            return
        raiz = achados[textos.index(texto)][0]
        nomes = v.nomes_partes(nome, self._partes())
        try:
            raiz = cartao.pasta(raiz)
            iguais = [cartao.existente(raiz, n) for n in nomes]
        except OSError:
            self._dizer("O cartão foi retirado.", "#ff9a8a")
            return
        ha = " e ".join(n for n in iguais if n)
        if ha and QMessageBox.question(self, "Substituir", f"Já existe {ha} no cartão. Substituir?") != QMessageBox.Yes:
            return
        gerar = self._gerar()
        self._ocupar(True)

        def gravar(prog):
            dados = gerar(prog)
            return dados is not None and all(
                cartao.gravar(d, raiz, igual or n, lambda a, b: prog(a, b, "Gravando no cartão"), self.cancelado.is_set)
                for n, igual, d in zip(nomes, iguais, v.dividir(dados), strict=True))

        def pronto(ok):
            self._ocupar(False)
            self._dizer(f"{' e '.join(nomes)} em {raiz}\nEjete o cartão no Windows antes de tirar." if ok else "Cancelado.")
        self._rodar(gravar, pronto, self.outras, progresso=self._progresso)

    def _enviar(self):
        nome = v.nome_seguro(self.e_nome.text())
        self.e_nome.setText(nome[:-4])
        nomes = v.nomes_partes(nome, self._partes())
        ha = [n for n in nomes if self.est is not None and v.indice_de(self.est, n) is not None]
        if ha and QMessageBox.question(
                self, "Substituir", f"Já existe {' e '.join(ha)} no ventilador. Substituir?{RISCO}",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        gerar = self._gerar()
        self._ocupar(True)

        def enviar(prog):
            dados = gerar(prog)
            if dados is None:
                raise v.ErroVentilador("Cancelado.")
            return v.publicar(list(zip(nomes, v.dividir(dados), strict=True)), ha, progresso=prog,
                              cancelar=self.cancelado.is_set)

        def pronto(est):
            self._ocupar(False)
            self._novo_estado(est)
            if len(nomes) == 1:
                self._dizer(f"{nome} enviado e na tela do ventilador.")
            else:
                self._dizer(f"Enviado em {len(nomes)} partes: {' e '.join(nomes)}. O ventilador está passando todos os "
                            "arquivos, um depois do outro.")

        def erro(msg):
            self._falhou(msg)
            self._consultar()
        self._rodar(enviar, pronto, erro=erro, progresso=self._progresso)

    def closeEvent(self, e):
        self.cancelado.set()
        self.vigia.stop()
        self.relogio.stop()
        self.hide()                      # um envio interrompido precisa ser completado (ver ventilador.PENDENTE)
        self.rede.waitForDone(180000)
        self.outras.waitForDone(5000)
        e.accept()


def _converter(entrada, saida, fundo=None):
    """Ventilador3D.exe --converter entrada saida.bin [galactico|classico]: converte sem abrir a janela."""
    fonte, a = midia.abrir(entrada), midia.Ajustes()
    if fonte.tipo == "modelo":
        a.em_pe = fonte.em_pe
    elif fonte.tipo == "video":
        a.segundos = min(fonte.duracao, 15)
    if fundo:
        a.fundo = midia.abrir_vinil(fundo)
    with open(saida, "wb") as f:
        f.write(midia.converter(fonte, a, v.Conversor(midia.LADO)))


def main():
    if len(sys.argv) in (4, 5) and sys.argv[1] == "--converter":
        try:
            return _converter(*sys.argv[2:])
        except Exception:
            _registrar()
            sys.exit(1)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icone.ico")))
    app.setStyleSheet(ESTILO)
    j = Janela()
    j.show()
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        j.abrir(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
