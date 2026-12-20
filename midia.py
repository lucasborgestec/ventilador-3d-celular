"""Abre imagem, GIF, vídeo ou modelo 3D e entrega quadros quadrados prontos para o ventilador."""
import math
import os
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageSequence

from ventilador import FPS

LADO = 448
MAX_SEGUNDOS = 60
IMAGENS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")
VIDEOS = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".wmv")
MODELOS = (".glb", ".gltf", ".obj", ".stl", ".3mf", ".ply")
TODOS = IMAGENS + VIDEOS + MODELOS


@dataclass
class Ajustes:
    encaixe: str = "inteira"      # preencher | inteira | circulo
    zoom: float = 1.0
    dx: float = 0.0               # deslocamento, em fração do diâmetro
    dy: float = 0.0
    girar: float = 0.0
    brilho: float = 1.0
    saturacao: float = 1.0
    tirar_fundo: bool = False
    tolerancia: int = 40
    segundos: float = 5.0         # imagem parada e modelo 3D
    inicio: float = 0.0           # vídeo
    repetir: int = 1              # vídeo, GIF e modelo 3D: quantas voltas vão gravadas no arquivo
    # modelo 3D
    inclinacao: float = 15.0
    em_pe: str = "z"              # eixo do modelo que aponta para cima
    cor: tuple = (90, 200, 255)
    # o que aparece atrás, onde a imagem não cobre o círculo
    fundo: object = None          # uma fonte aberta por abrir() ou abrir_vinil()
    fundo_rpm: float = 33.0       # voltas por minuto, no sentido horário
    fundo_brilho: float = 1.0


def _sobre_preto(im):
    """RGB já misturado com preto; se houver transparência, ela vai junto em um quarto canal."""
    im = im.convert("RGBA")
    fundo = Image.new("RGBA", im.size, (0, 0, 0, 255))
    rgb, alfa = np.asarray(Image.alpha_composite(fundo, im).convert("RGB")), np.asarray(im)[:, :, 3]
    return rgb if alfa.min() == 255 else np.dstack([rgb, alfa])


def _limitar(rgb, maximo):
    h, w = rgb.shape[:2]
    f = maximo / max(h, w)
    if f >= 1:
        return rgb
    return cv2.resize(rgb, (max(1, round(w * f)), max(1, round(h * f))), interpolation=cv2.INTER_AREA)


def _guardar(rgb):
    alfa = cv2.imencode(".png", rgb[:, :, 3])[1] if rgb.shape[2] == 4 else None
    return cv2.imencode(".jpg", rgb[:, :, 2::-1], [cv2.IMWRITE_JPEG_QUALITY, 95])[1], alfa


def _abrir_guardado(buf):
    rgb = cv2.imdecode(buf[0], cv2.IMREAD_COLOR)[:, :, ::-1]
    return rgb if buf[1] is None else np.dstack([rgb, cv2.imdecode(buf[1], cv2.IMREAD_GRAYSCALE)])


class ImagemParada:
    tipo = "imagem"

    def __init__(self, rgb):
        self.rgb = _limitar(rgb, 2048)

    def total(self, a):
        return 1

    def quadro(self, i, a):
        return self.rgb


class Sequencia:
    """GIF ou vídeo já reamostrado para a cadência do ventilador."""

    def __init__(self, tipo, quadros, cortado=False):
        self.tipo, self.quadros, self.cortado = tipo, quadros, cortado

    @property
    def duracao(self):
        return len(self.quadros) / FPS

    def _faixa(self, a):
        n = len(self.quadros)
        if self.tipo != "video":
            return 0, n
        ini = min(int(a.inicio * FPS), n - 1)
        return ini, max(1, min(n - ini, round(a.segundos * FPS)))

    def total(self, a):
        return self._faixa(a)[1]

    def quadro(self, i, a):
        ini, n = self._faixa(a)
        return _abrir_guardado(self.quadros[ini + i % n])


def _abrir_imagem(caminho):
    im = Image.open(caminho)
    if getattr(im, "n_frames", 1) == 1:
        return ImagemParada(_sobre_preto(ImageOps.exif_transpose(im)))
    quadros, fim, saida = [], 0.0, []
    for f in ImageSequence.Iterator(im):
        fim += max(f.info.get("duration", 100) or 100, 20) / 1000
        quadros.append((fim, _guardar(_limitar(_sobre_preto(f), 640))))
        if fim >= MAX_SEGUNDOS:
            break
    k = 0
    for i in range(max(1, round(min(fim, MAX_SEGUNDOS) * FPS))):
        while k < len(quadros) - 1 and quadros[k][0] <= i / FPS + 1e-6:
            k += 1
        saida.append(quadros[k][1])
    return Sequencia("gif", saida, fim >= MAX_SEGUNDOS)


def _abrir_video(caminho):
    cap = cv2.VideoCapture(caminho)
    if not cap.isOpened():
        raise ValueError("Não consegui abrir este vídeo.")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        fps = fps if 1 <= fps <= 1000 else 30.0
        saida, n, cortado = [], 0, False
        while cap.grab():
            if n / fps + 1e-6 >= len(saida) / FPS:
                ok, bgr = cap.retrieve()
                if ok:
                    buf = _guardar(_limitar(bgr[:, :, ::-1], 640))
                    while len(saida) / FPS <= n / fps + 1e-6:
                        saida.append(buf)
                if len(saida) >= MAX_SEGUNDOS * FPS:
                    cortado = True
                    break
            n += 1
    finally:
        cap.release()
    if not saida:
        raise ValueError("Este vídeo não tem nenhum quadro que eu consiga ler.")
    return Sequencia("video", saida, cortado)


# ---------------------------------------------------------------- modelo 3D

_VERT = """#version 330
uniform mat4 mvp; uniform mat3 rot;
in vec3 pos; in vec3 nor; in vec2 uv; in vec4 cor;
out vec3 n; out vec2 t; out vec4 c;
void main(){ gl_Position = mvp*vec4(pos,1.0); n = rot*nor; t = uv; c = cor; }"""
_FRAG = """#version 330
uniform sampler2D tex; uniform bool com_tex;
in vec3 n; in vec2 t; in vec4 c; out vec4 saida;
void main(){
  vec4 base = c; if(com_tex) base *= texture(tex, t);
  if(base.a < 0.3) discard;
  vec3 N = normalize(n); if(N.z < 0.0) N = -N;
  float luz = 0.22 + 0.68*max(dot(N, normalize(vec3(-0.45,0.65,0.75))),0.0)
                   + 0.22*max(dot(N, normalize(vec3(0.8,-0.1,0.5))),0.0);
  float brilho = pow(max(dot(N, normalize(vec3(-0.25,0.35,0.95))),0.0), 40.0)*0.25;
  float borda = pow(1.0-N.z, 3.0)*0.25;
  saida = vec4(min(base.rgb*luz + brilho + base.rgb*borda, 1.0), 1.0);
}"""


class Modelo3D:
    tipo = "modelo"

    def __init__(self, caminho):
        import trimesh
        cena = trimesh.load_scene(caminho)
        self.partes, pontos = [], []
        suave = not caminho.lower().endswith((".stl", ".3mf"))
        for nome in cena.graph.nodes_geometry:
            matriz, geo = cena.graph[nome]
            malha = cena.geometry[geo]
            if not isinstance(malha, trimesh.Trimesh) or not len(malha.faces):
                continue
            f = malha.faces
            pos = trimesh.transform_points(malha.vertices, matriz)[f].reshape(-1, 3)
            giro = np.linalg.inv(matriz[:3, :3]).T
            if suave:
                nor = (malha.vertex_normals @ giro.T)[f].reshape(-1, 3)
            else:
                nor = np.repeat(malha.face_normals @ giro.T, 3, axis=0)
            nor = nor / np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
            uv, cor, tex = self._aparencia(malha, f)
            self.partes.append((pos, nor, uv, cor, tex))
            pontos.append(pos)
        if not self.partes:
            raise ValueError("Este arquivo não tem nenhuma malha 3D.")
        todos = np.concatenate(pontos)
        self.centro = (todos.min(0) + todos.max(0)) / 2
        self.escala = 1 / max(np.linalg.norm(todos - self.centro, axis=1).max(), 1e-9)
        self.sem_cor = all(p[3] is None for p in self.partes)
        self.em_pe = "z" if caminho.lower().endswith((".stl", ".3mf", ".ply")) else "y"
        self._desenho = None

    @staticmethod
    def _aparencia(malha, f):
        n = len(f) * 3
        uv, cor, tex = np.zeros((n, 2)), None, None
        vis = malha.visual
        if vis.kind == "texture":
            mat = vis.material
            tex = getattr(mat, "baseColorTexture", None) or getattr(mat, "image", None)
            fator = getattr(mat, "baseColorFactor", None)
            if fator is None:
                fator = getattr(mat, "diffuse", None)
            if tex is not None and vis.uv is not None:
                uv = np.asarray(vis.uv)[f].reshape(-1, 2)
            else:
                tex = None
            if fator is not None or tex is not None:
                k = np.ones(4) if fator is None else np.asarray(fator, float).ravel()
                k = k / 255 if k.max() > 1 else k
                k = np.append(k, 1.0)[:4] if len(k) < 4 else k[:4]
                cor = np.tile(k, (n, 1))
        elif vis.kind == "vertex":
            cor = vis.vertex_colors[f].reshape(-1, 4) / 255
        elif vis.kind == "face":
            cor = np.repeat(vis.face_colors / 255, 3, axis=0)
        return uv, cor, tex

    def total(self, a):
        return max(1, round(a.segundos * FPS))

    def quadro(self, i, a):
        """Usado pela prévia, sempre na mesma linha de execução."""
        if self._desenho is None:
            self._desenho = _Desenho(self)
        return self._desenho.quadro(i, a)

    def copia_para_conversao(self):
        return _CopiaModelo(self)


class _CopiaModelo:
    """Contexto OpenGL próprio para converter fora da linha da janela."""
    tipo = "modelo"

    def __init__(self, modelo):
        self.modelo, self.desenho = modelo, _Desenho(modelo)

    def total(self, a):
        return self.modelo.total(a)

    def quadro(self, i, a):
        return self.desenho.quadro(i, a)

    def fechar(self):
        self.desenho.ctx.release()


class _Desenho:
    def __init__(self, m):
        import moderngl
        self.m, self.gl = m, moderngl
        self.ctx = c = moderngl.create_standalone_context()
        self.prog = c.program(vertex_shader=_VERT, fragment_shader=_FRAG)
        n = LADO
        self.msaa = c.framebuffer([c.renderbuffer((n, n), 4, samples=4)], c.depth_renderbuffer((n, n), samples=4))
        self.saida = c.framebuffer([c.renderbuffer((n, n), 4)])
        self.partes = []
        for pos, nor, uv, cor, tex in m.partes:
            base = np.concatenate([(pos - m.centro) * m.escala, nor, uv], axis=1).astype("f4")
            vbo = c.buffer(base.tobytes())
            vcor = c.buffer((np.ones((len(pos), 4)) if cor is None else cor).astype("f4").tobytes())
            vao = c.vertex_array(self.prog, [(vbo, "3f 3f 2f", "pos", "nor", "uv"), (vcor, "4f", "cor")])
            textura = None
            if tex is not None:
                im = _menor(tex.convert("RGBA")).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                textura = c.texture(im.size, 4, im.tobytes())
                textura.build_mipmaps()
            self.partes.append((vao, vcor, textura, cor is None, len(pos)))
        self.cor = None

    def quadro(self, i, a):
        c, m = self.ctx, self.m
        c.make_current() if hasattr(c, "make_current") else None
        with c:
            if self.cor != a.cor:
                self.cor = a.cor
                for _, vcor, _, sem_cor, n in self.partes:
                    if sem_cor:
                        vcor.write(np.tile(np.array([*a.cor, 255], "f4") / 255, (n, 1)).astype("f4").tobytes())
            giro = 2 * math.pi * i / self.m.total(a)
            cy, sy = math.cos(giro), math.sin(giro)
            incl = math.radians(a.inclinacao)
            cx, sx = math.cos(incl), math.sin(incl)
            rot = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
            pe = {"y": np.eye(3), "z": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]),
                  "x": np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])}[a.em_pe]
            rot = rot @ pe
            # perspectiva suave: câmera a 4 raios do centro
            d, perto, longe, f = 4.0, 2.5, 5.5, 3.8
            proj = np.array([[f, 0, 0, 0], [0, f, 0, 0],
                             [0, 0, (longe + perto) / (perto - longe), 2 * longe * perto / (perto - longe)],
                             [0, 0, -1, 0]])
            mv = np.eye(4)
            mv[:3, :3] = rot
            mv[2, 3] = -d
            self.prog["mvp"].write((proj @ mv).T.astype("f4").tobytes())
            self.prog["rot"].write(rot.T.astype("f4").tobytes())
            self.msaa.use()
            c.enable(self.gl.DEPTH_TEST)
            c.clear(0, 0, 0, 0)
            for vao, _, textura, _, _ in self.partes:
                self.prog["com_tex"].value = textura is not None
                if textura is not None:
                    textura.use(0)
                vao.render()
            c.copy_framebuffer(self.saida, self.msaa)
            rgb = np.frombuffer(self.saida.read(components=4, alignment=1), np.uint8).reshape(LADO, LADO, 4)
        return rgb[::-1].copy()


def _menor(im):
    im.thumbnail((2048, 2048))
    return im


def abrir(caminho):
    ext = os.path.splitext(caminho)[1].lower()
    if ext in IMAGENS:
        return _abrir_imagem(caminho)
    if ext in VIDEOS:
        return _abrir_video(caminho)
    if ext in MODELOS:
        return Modelo3D(caminho)
    raise ValueError(f"Não conheço arquivos {ext or 'sem extensão'}.")


def abrir_vinil(nome):
    """Discos prontos para usar de fundo: galactico ou classico (ver desenhar_fundos.py)."""
    return _abrir_imagem(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fundos", f"vinil_{nome}.jpg"))


# ---------------------------------------------------------------- composição

def _sem_fundo(rgb, tolerancia):
    """Pinta de preto (= transparente no ventilador) a cor das bordas, só onde encosta na borda."""
    cores = rgb[:, :, :3]
    bordas = np.concatenate([cores[0], cores[-1], cores[:, 0], cores[:, -1]])
    cor = np.median(bordas, axis=0)
    parecido = (np.abs(cores.astype(np.int16) - cor).max(2) <= tolerancia).astype(np.uint8)
    _, rot = cv2.connectedComponents(parecido, connectivity=4)
    tocam = np.unique(np.concatenate([rot[0], rot[-1], rot[:, 0], rot[:, -1]]))
    fundo = np.isin(rot, tocam[tocam > 0]).astype(np.uint8)
    fundo = cv2.dilate(fundo, np.ones((3, 3), np.uint8))
    saida = rgb.copy() if rgb.shape[2] == 4 else np.dstack([rgb, np.full(rgb.shape[:2], 255, np.uint8)])
    saida[fundo > 0] = 0
    return saida


def compor(rgb, a, atras=None):
    """Encaixa a imagem no círculo. atras é o quadro que aparece onde ela não cobre ou é transparente."""
    if a.tirar_fundo:
        rgb = _sem_fundo(_limitar(rgb, 1024), a.tolerancia)
    if atras is None:
        rgb = rgb[:, :, :3]
    elif rgb.shape[2] == 3:
        rgb = np.dstack([rgb, np.full(rgb.shape[:2], 255, np.uint8)])
    h, w = rgb.shape[:2]
    esc = {"preencher": LADO / min(h, w), "inteira": LADO / max(h, w), "circulo": LADO / math.hypot(h, w)}[a.encaixe]
    esc *= a.zoom
    if esc < 1:  # reduz por área primeiro, para não serrilhar
        nw, nh = max(1, round(w * esc)), max(1, round(h * esc))
        rgb = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA)
        w, h, esc = nw, nh, 1.0
    m = cv2.getRotationMatrix2D(((w - 1) / 2, (h - 1) / 2), -a.girar, esc)
    m[0, 2] += (LADO - w) / 2 + a.dx * LADO
    m[1, 2] += (LADO - h) / 2 + a.dy * LADO
    img = cv2.warpAffine(np.ascontiguousarray(rgb), m, (LADO, LADO), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    img, alfa = img[:, :, :3], img[:, :, 3:]
    if a.brilho != 1 or a.saturacao != 1:
        f = img.astype(np.float32)
        if a.saturacao != 1:
            cinza = f @ np.array([0.299, 0.587, 0.114], np.float32)
            f = cinza[:, :, None] + (f - cinza[:, :, None]) * a.saturacao
        img = np.clip(f * a.brilho, 0, 255).astype(np.uint8)
    if atras is not None:
        resto = atras * (1 - alfa.astype(np.float32) / 255)
        img = np.clip(img + resto + 0.5, 0, 255).astype(np.uint8)
    return img


def max_repetir(fonte, a):
    """Quantas voltas cabem no limite de duração."""
    return 1 if fonte.tipo == "imagem" else max(1, MAX_SEGUNDOS * FPS // fonte.total(a))


def total(fonte, a):
    """Quadros da animação pronta. Um fundo que se mexe faz até uma imagem parada virar animação."""
    n, vezes = fonte.total(a), max(1, min(a.repetir, max_repetir(fonte, a)))
    parado = a.fundo is None or (a.fundo.tipo == "imagem" and not a.fundo_rpm)
    if parado:
        return n * vezes
    if fonte.tipo == "imagem":
        return max(1, round(a.segundos * FPS))
    if fonte.tipo == "gif":       # GIF curto se repete até dar tempo de o fundo girar
        return n * max(vezes, math.ceil(5 * FPS / n))
    return n * vezes


def quadro(fonte, i, a):
    """Quadro i da animação pronta, com o fundo."""
    frente = fonte.quadro(i % fonte.total(a), a)
    if a.fundo is None:
        return compor(frente, a)
    n = total(fonte, a)
    # voltas inteiras, para a animação recomeçar sem pulo
    voltas = round(a.fundo_rpm * n / FPS / 60) or (a.fundo_rpm > 0) - (a.fundo_rpm < 0)
    af = Ajustes(encaixe="preencher", brilho=a.fundo_brilho, girar=360 * voltas * i / n, segundos=MAX_SEGUNDOS)
    return compor(frente, a, compor(a.fundo.quadro(i % a.fundo.total(af), af), af))


def converter(fonte, a, conversor, progresso=None, cancelar=None):
    """Gera os bytes completos do .bin."""
    copia = fonte.copia_para_conversao() if hasattr(fonte, "copia_para_conversao") else None
    f = copia or fonte
    try:
        n, volta = total(f, a), f.total(a)
        partes = []
        for i in range(n):
            if cancelar and cancelar():
                return None
            if a.fundo is None and i >= volta:      # repetição igual à primeira volta
                partes.append(partes[i - volta])
            else:
                partes.append(conversor.quadro(cv2.GaussianBlur(quadro(f, i, a), (3, 3), 0.6)))
            if progresso:
                progresso(i + 1, n)
        if n == 1:  # imagem parada: repete o quadro para dar a duração pedida
            partes += [partes[0]] * (max(1, round(a.segundos * FPS)) - 1)
        return conversor.arquivo(partes)
    finally:
        if copia:
            copia.fechar()
