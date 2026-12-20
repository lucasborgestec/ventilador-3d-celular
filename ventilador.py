"""Conversa com o ventilador holográfico T40 (224 LEDs) pelo WiFi e gera os arquivos .bin dele.

Portas: 5233 = controle e lista de arquivos, 5499 = envio de arquivos.
O código 88 formata o cartão de memória e, de propósito, não existe aqui.
"""
import json
import os
import re
import socket
import sys
import time
import unicodedata

import numpy as np

HOST = "192.168.4.1"
PORTA_CONTROLE, PORTA_ENVIO = 5233, 5499
FIM = b"a4a8c2e3"

PROXIMO, ANTERIOR, PAUSAR, TOCAR = "32", "33", "34", "35"
REPETIR_TODOS, REPETIR_UM, ESTADO, APAGAR, TOCAR_INDICE = "36", "37", "38", "39", "40"


class ErroVentilador(Exception):
    pass


def _pasta_dados():
    """Onde guardar ajustes e anotações: ao lado do programa ou, no .exe, na pasta de dados do usuário."""
    if not getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Ventilador 3D")
    os.makedirs(p, exist_ok=True)
    return p


PASTA = _pasta_dados()


# ---------------------------------------------------------------- controle

def _quadro(codigo, indice=None):
    if indice is None:
        return b"c31c" + codigo.encode() + b"abc" + FIM
    if not 0 <= indice <= 99:
        raise ValueError("índice fora de 0 a 99")
    return b"c31c" + codigo.encode() + b"abe%02d" % indice + FIM


def interpretar_estado(bruto):
    """Devolve {'arquivos': [(indice, nome)], 'atual': int, 'tocando': bool, 'modelo': str} ou None."""
    inicio = bruto.rfind(b"c30c38")
    if inicio < 0:
        return None
    m = re.match(rb"c30c38...(.*)(\d\d)(H..)([01])a4a8c2e3", bruto[inicio:], re.S)
    if not m:
        return None
    lista, atual, modelo, tocando = m.groups()
    arquivos, p, ok = [], 0, True
    while p < len(lista):
        cab = lista[p:p + 4]
        if len(cab) < 4 or not cab.isdigit() or int(cab[:2]) < 2:
            ok = False
            break
        n = int(cab[:2])
        if p + 2 + n > len(lista):
            ok = False
            break
        nome = lista[p + 4:p + 2 + n].decode("gbk", "replace")
        if nome != "no file!":
            arquivos.append((int(cab[2:]), nome))
        p += 2 + n
    if not ok:
        arquivos = [(int(a), b.decode("gbk", "replace"))
                    for a, b in re.findall(rb"\d\d(\d\d)(.+?\.(?i:bin))", lista, re.S)]
        if not arquivos and lista:
            return None
    return {"arquivos": arquivos, "atual": int(atual), "tocando": tocando == b"1",
            "modelo": modelo.decode("latin-1")}


def _ler_estado(s, segundos=2.0):
    s.sendall(_quadro(ESTADO))
    s.settimeout(0.2)
    buf, limite = b"", time.monotonic() + segundos
    while time.monotonic() < limite:
        try:
            parte = s.recv(8192)
        except socket.timeout:
            continue
        if not parte:
            break
        buf += parte
        e = interpretar_estado(buf)
        if e:
            return e
    return None


def _conectar(porta, host):
    try:
        return socket.create_connection((host, porta), timeout=4)
    except OSError as e:
        raise ErroVentilador("Não consegui falar com o ventilador. Ele está ligado e o PC está "
                             "conectado no WiFi dele (3D-…)?") from e


def estado(host=HOST):
    return comando(None, host=host)


def comando(codigo, indice=None, host=HOST):
    """Manda um comando uma única vez (ou nenhum) e devolve o estado do ventilador."""
    try:
        with _conectar(PORTA_CONTROLE, host) as s:
            if codigo:
                s.sendall(_quadro(codigo, indice))
                time.sleep(1.0)
            for _ in range(4):
                e = _ler_estado(s)
                if e:
                    return e
    except OSError as e:
        raise ErroVentilador(f"A conexão com o ventilador caiu ({e}).") from e
    raise ErroVentilador("O ventilador não respondeu a lista de arquivos.")


def indice_de(est, nome):
    return next((i for i, n in est["arquivos"] if n.lower() == nome.lower()), None)


def tocar(nome, repetir=True, host=HOST):
    i = indice_de(estado(host), nome)
    if i is None:
        raise ErroVentilador(f"{nome} não está no ventilador.")
    for _ in range(3):          # logo depois de um envio ele às vezes ignora o pedido
        e = comando(TOCAR_INDICE, i, host)
        if e["atual"] == i:
            break
    return comando(REPETIR_UM, host=host) if repetir else e


def apagar(nome, host=HOST):
    """Apaga pelo nome. Os índices mudam depois de cada exclusão, então a lista é sempre relida."""
    i = indice_de(estado(host), nome)
    if i is None:
        return estado(host)
    comando(APAGAR, i, host)
    time.sleep(3)
    e = estado(host)
    if indice_de(e, nome) is not None:
        raise ErroVentilador(f"O ventilador não apagou {nome}.")
    return e


def esvazia(est, nomes):
    """True se apagar esses nomes deixar o ventilador sem arquivo: vazio, ele recusa envios até ser religado."""
    sair = {n.lower() for n in nomes}
    return bool(est["arquivos"]) and all(n.lower() in sair for _, n in est["arquivos"])


# ---------------------------------------------------------------- envio

BLOCO = 1440
ESPERA_PEDIDO, ESPERA_DADOS = 8, 15   # segundos


NOME_MAX = 8


def nome_seguro(texto):
    """Nome aceito pelo ventilador: até 8 letras sem acento, números e _.

    Com nome comprido (16 letras) ele aceita o pedido, não confirma nenhum bloco e trava até ser desligado.
    """
    base = os.path.splitext(os.path.basename(texto))[0]
    base = unicodedata.normalize("NFKD", base).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_")[:NOME_MAX].strip("_")
    return (base or "ARQUIVO") + ".bin"


def _confirmacao(s, prefixo, segundos, falha):
    s.settimeout(segundos)
    buf, limite = b"", time.monotonic() + segundos
    while time.monotonic() < limite:
        try:
            parte = s.recv(256)
        except socket.timeout:
            break
        if not parte:
            break
        buf += parte
        i = buf.find(prefixo)
        if i >= 0 and FIM in buf[i:]:
            return buf[i:]
    raise ErroVentilador(falha + (f" (recebido: {buf!r})" if buf else ""))


# Um envio abandonado no meio trava o ventilador: ele espera o resto do arquivo e ignora pedidos novos, até
# ser desligado. Entregar os blocos que faltam destrava, mas tem de ser o número exato: sobrando também trava.
# No cancelamento o número é conhecido. Numa queda do WiFi fica a dúvida de até 20 blocos, então o que falta
# é anotado em disco e o envio seguinte destrava antes de começar (_destravar).

PENDENTE = os.path.join(PASTA, "envio_pendente.json")
PAUSA = 1.5        # segundos para o ventilador fechar um arquivo antes do próximo pedido
TRAVADO = ("O ventilador travou e não aceita arquivo novo. Desligue da tomada, espere 10 segundos, ligue, "
           "reconecte no WiFi dele e envie de novo.")


def _ler_pendente():
    try:
        with open(PENDENTE, encoding="utf-8") as f:
            p = json.load(f)
        return {"nome": str(p["nome"]), "blocos": int(p["blocos"]), "mandados": int(p["mandados"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _anotar_pendente(p):
    try:
        with open(PENDENTE, "w", encoding="utf-8") as f:
            json.dump(p, f)
    except OSError:
        pass            # sem a anotação só se perde o destravamento automático


def _esquecer_pendente():
    try:
        os.remove(PENDENTE)
    except OSError:
        pass


def _conectar_envio(host):
    s = _conectar(PORTA_ENVIO, host)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.settimeout(ESPERA_DADOS)
    return s


def _bloco(dados=b""):
    return b"d31d88JMP" + dados.ljust(BLOCO, b"\0") + b"000" + FIM


def _mandar_blocos(s, dados, p, progresso=None, cancelar=None):
    """Manda do bloco p['mandados'] até o fim (zeros se dados for None), em lotes de 20 confirmados."""
    total = p["blocos"]
    while p["mandados"] < total:
        if cancelar and cancelar():
            raise ErroVentilador("Envio cancelado.")
        i, p["mandados"] = p["mandados"], min(p["mandados"] + 20, total)
        _anotar_pendente(p)         # antes de mandar: numa queda, sabe-se o máximo que pode ter chegado
        for k in range(i, p["mandados"]):
            s.sendall(_bloco(bytes(dados[k * BLOCO:(k + 1) * BLOCO]) if dados is not None else b""))
        _confirmacao(s, b"d30d88", ESPERA_DADOS,
                     f"O ventilador parou de responder depois de {p['mandados'] * BLOCO / 1e6:.1f} de "
                     f"{total * BLOCO / 1e6:.1f} MB.")
        if progresso:
            progresso(p["mandados"], total)
    s.sendall(b"d31d88DEF" + FIM)
    time.sleep(0.5)


def _pedir(s, nb, blocos):
    s.sendall(b"d31d66DF" + bytes([len(nb) + 0x3D]) + (blocos * BLOCO).to_bytes(4, "big") + nb + FIM)
    return _confirmacao(s, b"d30d66", ESPERA_PEDIDO, TRAVADO)


def _destravar(velho, nb, blocos, host, encerrando=None):
    """Completa o envio interrompido e faz o pedido novo. Devolve a conexão com o pedido já aceito."""
    if velho["mandados"] < velho["blocos"]:
        # completa contando que tudo que foi mandado chegou; a última confirmação pode não vir
        with _conectar_envio(host) as s:
            while velho["blocos"] - velho["mandados"] >= 20:
                velho["mandados"] += 20
                _anotar_pendente(velho)
                for _ in range(20):
                    s.sendall(_bloco())
                _confirmacao(s, b"d30d88", ESPERA_DADOS, TRAVADO)
                if encerrando:
                    encerrando(velho["mandados"], velho["blocos"])
            resto, velho["mandados"] = velho["blocos"] - velho["mandados"], velho["blocos"]
            _anotar_pendente(velho)
            for _ in range(resto):
                s.sendall(_bloco())
            time.sleep(0.5)
    # se algum bloco se perdeu na queda, falta um pouco: um de cada vez, até uma confirmação, e tenta de novo
    for _ in range(4):
        time.sleep(PAUSA)
        s = _conectar_envio(host)
        try:
            _pedir(s, nb, blocos)
            return s
        except (OSError, ErroVentilador):
            s.close()
        with _conectar_envio(host) as s:
            for _ in range(20):
                s.sendall(_bloco())
                try:
                    _confirmacao(s, b"d30d88", min(0.6, ESPERA_DADOS), TRAVADO)
                    break
                except ErroVentilador:
                    pass
    raise ErroVentilador(TRAVADO)


def enviar(dados, nome, host=HOST, progresso=None, cancelar=None, encerrando=None):
    """Envia os bytes de um .bin. Não substitui: apague antes se o nome já existir.

    Cancelar completa o arquivo com zeros antes de devolver o erro; quem chama apaga esse arquivo.
    encerrando(feitos, total) acompanha esse complemento e o destravamento de um envio anterior.
    """
    if len(dados) > MAX_BYTES:
        raise ErroVentilador(GRANDE)
    nb = nome.encode("ascii")
    p = {"nome": nome, "blocos": -(-len(dados) // BLOCO), "mandados": 0}
    velho = None
    s = _conectar_envio(host)
    try:
        try:
            _pedir(s, nb, p["blocos"])
        except (OSError, ErroVentilador):
            velho = _ler_pendente()
            if not velho:
                raise
            s.close()
            s = _destravar(velho, nb, p["blocos"], host, encerrando)
        try:
            _mandar_blocos(s, dados, p, progresso, cancelar)
        except ErroVentilador:
            if cancelar and cancelar():
                _mandar_blocos(s, None, p, encerrando)
                _esquecer_pendente()
            raise
        _esquecer_pendente()
    except OSError as e:
        raise ErroVentilador(f"A conexão caiu durante o envio ({e}).") from e
    finally:
        s.close()
    if velho and velho["nome"].lower() != nome.lower():
        try:
            time.sleep(PAUSA)
            apagar(velho["nome"], host)         # o pedaço que ficou do envio interrompido
        except ErroVentilador:
            pass


UNICO = ("Não há outro arquivo no ventilador, e sem nenhum ele recusa envios até ser religado da tomada. "
         "Envie com outro nome e depois apague o antigo.")


def publicar(partes, trocar=(), host=HOST, progresso=None, cancelar=None):
    """Envia [(nome, dados)], confere a lista e mostra a primeira. Várias partes tocam em sequência.

    trocar: nomes que podem ser substituídos. progresso(feitos, total, etapa).
    """
    avisar = progresso or (lambda *_: None)
    if any(len(d) > MAX_BYTES for _, d in partes):
        raise ErroVentilador(GRANDE)
    pode, est = {n.lower() for n in trocar}, estado(host)
    velhos = [n for n, _ in partes if indice_de(est, n) is not None]
    for n in velhos:
        if n.lower() not in pode:
            raise ErroVentilador(f"Já existe {n} no ventilador. Clique em enviar de novo para substituir.")
    if esvazia(est, velhos):
        raise ErroVentilador(UNICO)
    for n in velhos:
        apagar(n, host)
    feitos = []
    try:
        for k, (nome, dados) in enumerate(partes, 1):
            etapa = "Enviando" if len(partes) == 1 else f"Enviando parte {k} de {len(partes)}"
            if k > 1:
                time.sleep(PAUSA)
            feitos.append(nome)
            enviar(dados, nome, host, lambda a, b: avisar(a, b, etapa), cancelar,
                   lambda a, b: avisar(a, b, "Encerrando o envio interrompido"))
    except ErroVentilador:
        # não deixa no cartão um vídeo pela metade
        try:
            time.sleep(2)
            for n in reversed(feitos):
                apagar(n, host)
        except ErroVentilador:
            pass
        raise
    time.sleep(1.5)
    est = estado(host)
    for nome, _ in partes:
        if indice_de(est, nome) is None:
            raise ErroVentilador(f"O envio terminou, mas {nome} não apareceu na lista do ventilador.")
    if len(partes) == 1:
        return tocar(partes[0][0], host=host)
    tocar(partes[0][0], repetir=False, host=host)
    return comando(REPETIR_TODOS, host=host)


# ---------------------------------------------------------------- formato .bin
#
#   cabeçalho (579 bytes) | quadro 0 | quadro 1 | ... | 100000 zeros
#   quadro = 450 ângulos x 6 planos de bits x 42 bytes + 1600 bytes de áudio
#
# O T40 desenha, na emenda à direita, os dois raios (504 bytes) que vêm antes de cada quadro no arquivo. São o
# fim do áudio do quadro anterior (zerado, vira um risco escuro) e, no primeiro quadro, o fim do cabeçalho (um
# risco pontilhado a cada vez que o arquivo recomeça). Por isso os dois repetem o raio vizinho da emenda.
#
# Cada linha de 42 bytes tem 112 LEDs, do externo para o centro, na ordem G-R-B, bit mais alto primeiro.
# O tamanho do cabeçalho foi medido em vídeo no T40: 193 x 3 (outros modelos da família usam 193 x 4).

LEDS, ANGULOS, PLANOS, AUDIO, CAUDA = 112, 450, 6, 1600, 100000
IMAGEM = ANGULOS * PLANOS * 42
BYTES_QUADRO = IMAGEM + AUDIO
FPS = 20

# Um arquivo de 49 s (112,8 MB) travou a imagem perto dos 45 s em dois cartões, e um deles se corrompeu. Com 30 s
# (69 MB) nunca houve problema. O limite exato não foi medido.
MAX_QUADROS = 30 * FPS
MAX_BYTES = 579 + MAX_QUADROS * BYTES_QUADRO + CAUDA
GRANDE = "Este arquivo tem mais de 30 segundos, e arquivos assim travam o ventilador."


def _cabecalho(tamanho=579):
    tabela = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = c >> 1 ^ 0xA001 if c & 1 else c >> 1
        tabela.append(c >> 8)
    h = bytearray((0xEE, 0x31, 0x31, 0x01))
    for i in range(4, tamanho):
        h.append(h[i - 1] ^ tabela[i % 255])
    return bytes(h)


CABECALHO = _cabecalho()
EMENDA = 2 * PLANOS * 42                   # bytes desenhados antes de cada quadro
INICIO = CABECALHO[:-EMENDA]              # a parte do cabeçalho que não aparece na imagem


def contar_quadros(dados):
    """Quantos quadros há num .bin gerado por este programa, ou 0 se não for dele."""
    if not dados.startswith(INICIO):
        return 0
    n, resto = divmod(len(dados) - len(CABECALHO) - CAUDA, BYTES_QUADRO)
    return n if n > 0 and resto == 0 else 0


def partes_de(quadros):
    """Em quantos arquivos uma animação com tantos quadros precisa ser dividida."""
    return max(1, -(-quadros // MAX_QUADROS))


def dividir(dados):
    """Divide um .bin longo em arquivos de tamanho parecido que o ventilador aguenta."""
    n = contar_quadros(dados)
    k = partes_de(n)
    if k == 1:
        return [dados]
    q = [dados[i:i + BYTES_QUADRO] for i in range(len(CABECALHO), len(CABECALHO) + n * BYTES_QUADRO, BYTES_QUADRO)]
    return [Conversor.arquivo(q[n * i // k:n * (i + 1) // k]) for i in range(k)]


def nomes_partes(nome, k):
    """VIDEO.bin -> VIDEO_1.bin, VIDEO_2.bin... O ventilador toca em ordem alfabética."""
    base = nome[:-4][:NOME_MAX - 2].rstrip("_")
    return [nome] if k == 1 else [f"{base}_{i}.bin" for i in range(1, k + 1)]


class Conversor:
    """Transforma quadros RGB quadrados (numpy, lado x lado x 3) em quadros do ventilador."""

    def __init__(self, lado=448, girar=0.0, espelhar=False):
        ang = -2 * np.pi * np.arange(ANGULOS) / ANGULOS
        if espelhar:
            ang = np.pi - ang
        ang = ang + np.radians(girar)
        raio = (LEDS - 0.5 - np.arange(LEDS)) * (lado - 1) / (2 * LEDS - 1)
        centro = (lado - 1) / 2
        x = np.clip(np.rint(centro + np.outer(np.cos(ang), raio)), 0, lado - 1).astype(int)
        y = np.clip(np.rint(centro + np.outer(np.sin(ang), raio)), 0, lado - 1).astype(int)
        self.pos = ((y * lado + x)[:, :, None] * 3 + np.array([1, 0, 2])).reshape(ANGULOS, LEDS * 3)
        self.gama = np.rint(63 * (np.arange(256) / 255) ** 2).astype(np.uint8)

    def quadro(self, rgb):
        nivel = self.gama[rgb.reshape(-1)[self.pos]]
        planos = (nivel[:, None, :] >> np.arange(PLANOS - 1, -1, -1, dtype=np.uint8)[None, :, None]) & 1
        raios = np.packbits(planos, axis=2)
        ultimo, primeiro = raios[-1].tobytes(), raios[0].tobytes()
        emenda = primeiro * 3 + bytes(AUDIO - 6 * len(primeiro)) + ultimo * 3
        return raios.tobytes() + emenda

    @staticmethod
    def arquivo(quadros):
        """Junta quadros já convertidos num .bin completo."""
        ultimo_raio = quadros[0][IMAGEM - EMENDA // 2:IMAGEM]
        return INICIO + ultimo_raio * 2 + b"".join(quadros) + bytes(CAUDA)


def decodificar(dados, n=0, lado=448):
    """Caminho inverso, para a prévia e os testes: refaz a imagem a partir do .bin."""
    ini = len(CABECALHO) + n * BYTES_QUADRO
    bits = np.unpackbits(np.frombuffer(dados, np.uint8, IMAGEM, ini).reshape(ANGULOS, PLANOS, 42), axis=2)
    nivel = np.tensordot(1 << np.arange(PLANOS - 1, -1, -1), bits, (0, 1)).reshape(ANGULOS, LEDS, 3)
    polar = (np.sqrt(nivel / 63) * 255)[:, :, [1, 0, 2]].astype(np.uint8)
    yy, xx = np.mgrid[0:lado, 0:lado] - (lado - 1) / 2
    r = LEDS - 0.5 - np.hypot(xx, yy) / ((lado - 1) / (2 * LEDS - 1))
    a = np.rint((np.arctan2(-yy, xx) % (2 * np.pi)) / (2 * np.pi) * ANGULOS).astype(int) % ANGULOS
    img = polar[a, np.clip(np.rint(r), 0, LEDS - 1).astype(int)]
    img[r < -0.5] = 0
    return img
