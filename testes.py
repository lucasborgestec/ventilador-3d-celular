"""Testes sem o ventilador: python testes.py"""
import os, socket, tempfile, threading, time
import numpy as np
import ventilador as v

# --- estado (a primeira resposta é a real do T40; a segunda é do mesmo formato com arquivos)
e = v.interpretar_estado(b"c30c38acd1001no file!01HM11a4a8c2e3")
assert e == {"arquivos": [], "atual": 1, "tocando": True, "modelo": "HM1"}, e
e = v.interpretar_estado(b"c30c38acd1101TESTE.bin0902ab.bin02HM10a4a8c2e3".replace(b"1101", b"1101").replace(b"0902", b"0802"))
assert e["arquivos"] == [(1, "TESTE.bin"), (2, "ab.bin")] and e["atual"] == 2 and not e["tocando"], e
assert v.interpretar_estado(b"c30c38acd11") is None
assert v.nome_seguro("C:/x/Ação de Natal!.mp4") == "Acao_de.bin"
assert v.nome_seguro("viv_anim0001-0024.mp4") == "viv_anim.bin" and v.nome_seguro("a-b.gif") == "a_b.bin"

# --- conversor: ida e volta
L = 448
yy, xx = np.mgrid[0:L, 0:L]
img = np.zeros((L, L, 3), np.uint8)
img[(yy < L // 2) & (xx >= L // 2)] = (255, 0, 0)
img[(yy < L // 2) & (xx < L // 2)] = (0, 255, 0)
img[(yy >= L // 2) & (xx < L // 2)] = (0, 0, 255)
c = v.Conversor(L)
t = time.perf_counter(); q = c.quadro(img); dt = time.perf_counter() - t
assert len(q) == v.BYTES_QUADRO == 115000
volta = v.decodificar(c.arquivo([q]))
assert tuple(volta[100, 350] > 200) == (True, False, False), volta[100, 350]
assert tuple(volta[100, 100] > 200) == (False, True, False), volta[100, 100]
assert tuple(volta[350, 100] > 200) == (False, False, True), volta[350, 100]
assert volta[350, 350].max() == 0
tons = [v.decodificar(c.arquivo([c.quadro(np.full((L, L, 3), k, np.uint8))]))[200, 300, 0] for k in range(0, 256, 15)]
assert tons == sorted(tons) and tons[0] == 0 and tons[-1] == 255, tons

# --- arquivo completo: cabeçalho de 579 bytes, quadros inteiros e 100000 zeros no fim
arq = c.arquivo([q, q, q])
assert len(arq) == 579 + 3 * 115000 + 100000 and arq[579:579 + len(q)] == q and not any(arq[-100000:])
assert v.contar_quadros(arq) == 3 and v.contar_quadros(arq[:-1]) == 0 and v.contar_quadros(b"x" + arq[1:]) == 0

# --- emenda: o bloco de áudio repete o primeiro e o último raio (senão aparece um risco escuro à direita)
cheio = c.quadro(np.random.default_rng(0).integers(0, 256, (L, L, 3), np.uint8))
audio, primeiro, ultimo = cheio[v.IMAGEM:], cheio[:252], cheio[v.IMAGEM - 252:v.IMAGEM]
assert len(audio) == 1600 and audio[:756] == primeiro * 3 and audio[-756:] == ultimo * 3
assert any(primeiro) and any(ultimo) and primeiro != ultimo and not any(audio[756:-756])

# --- o mesmo no fim do cabeçalho, que aparece quando o arquivo recomeça; o começo dele não pode mudar
arq = c.arquivo([cheio, q])
assert arq[:75] == v.CABECALHO[:75] and arq[75:579] == ultimo * 2 and arq[579:579 + 115000] == cheio
assert v.contar_quadros(arq) == 2 and v.contar_quadros(v.CABECALHO + q + bytes(100000)) == 1   # e os .bin antigos

# --- envio contra um ventilador de mentira
v.PENDENTE = os.path.join(tempfile.mkdtemp(), "pendente.json")
recebido = {}
def falso(srv):
    s, _ = srv.accept(); f = s.makefile("rb")
    cab = f.read(8); n = f.read(1)[0] - 0x3D; tam = int.from_bytes(f.read(4), "big"); nome = f.read(n); assert f.read(8) == v.FIM
    assert cab == b"d31d66DF"; s.sendall(b"d30d66DEJ0000" + v.FIM)
    d = b""
    for k in range(tam // 1440):
        p = f.read(1460); assert p[:9] == b"d31d88JMP" and p[-11:] == b"000" + v.FIM; d += p[9:-11]
        if (k + 1) % 20 == 0 or (k + 1) * 1440 == tam: s.sendall(b"d30d88DEJ0000" + v.FIM)
    assert f.read(17) == b"d31d88DEF" + v.FIM
    recebido.update(nome=nome, dados=d)
srv = socket.create_server(("127.0.0.1", 0)); v.PORTA_ENVIO = srv.getsockname()[1]
th = threading.Thread(target=falso, args=(srv,)); th.start()
dados = c.arquivo([q])
v.enviar(dados, "TESTE.bin", host="127.0.0.1"); th.join(5)
assert recebido["nome"] == b"TESTE.bin" and recebido["dados"][:len(dados)] == dados and len(recebido["dados"]) % 1440 == 0
# --- envio interrompido: como no T40, o ventilador ignora pedidos até receber todos os blocos prometidos
class Falso:
    """Guarda quantos blocos faltam entre uma conexão e outra. cair_em: fecha a conexão nesse bloco."""
    def __init__(self):
        self.falta, self.feitos, self.cair_em, self.nomes, self.surdo = 0, 0, None, [], False
        self.srv = socket.create_server(("127.0.0.1", 0)); v.PORTA_ENVIO = self.srv.getsockname()[1]
        threading.Thread(target=self.rodar, daemon=True).start()
    def rodar(self):
        while True:
            s, _ = self.srv.accept()
            try:
                self.atender(s, s.makefile("rb"))
            except OSError:
                pass
            s.close()
    def atender(self, s, f):
        while (cab := f.read(8)):
            if cab == b"d31d66DF":
                n = f.read(1)[0] - 0x3D; tam = int.from_bytes(f.read(4), "big"); nome = f.read(n); f.read(8)
                if not self.falta and not self.surdo:
                    self.falta, self.feitos = tam // 1440, 0; self.nomes.append(nome); s.sendall(b"d30d66DEJ0000" + v.FIM)
            elif f.read(1) == b"P":
                if len(f.read(1451)) < 1451: return
                self.falta -= 1; self.feitos += 1
                if self.feitos % 20 == 0 or self.falta <= 0: s.sendall(b"d30d88DEJ0000" + v.FIM)
                if self.feitos == self.cair_em: self.cair_em = None; return
            else:
                f.read(8)

def falha(**k):
    try:
        v.enviar(dados, "A.bin", host="127.0.0.1", **k)
    except v.ErroVentilador as erro:
        return str(erro)
    raise SystemExit("devia ter falhado")

v.ESPERA_PEDIDO = v.ESPERA_DADOS = 0.4; v.PAUSA = 0.05; v.apagar = lambda nome, host: apagados.append(nome)
apagados, blocos = [], -(-len(dados) // 1440)
f = Falso(); passos = iter(range(10**6))
assert "cancelado" in falha(cancelar=lambda: next(passos) >= 2) and f.falta == 0       # cancelar completa na hora
v.enviar(dados, "B.bin", host="127.0.0.1"); assert f.nomes == [b"A.bin", b"B.bin"] and f.falta == 0
for queda in (60, 67, 79, blocos - 1):                                                 # WiFi cai no meio
    f.cair_em = queda; falha(); assert f.falta > 0 and os.path.exists(v.PENDENTE), queda
    v.enviar(dados, "C.bin", host="127.0.0.1")
    assert f.nomes[-1] == b"C.bin" and f.falta == 0 and apagados.pop() == "A.bin" and not os.path.exists(v.PENDENTE), queda
for chegou in (40, 41, 59, 60):                                                        # programa fechado à força
    f.falta, f.feitos = blocos - chegou, chegou; v._anotar_pendente({"nome": "A.bin", "blocos": blocos, "mandados": 60})
    v.enviar(dados, "D.bin", host="127.0.0.1"); assert f.nomes[-1] == b"D.bin" and f.falta == 0, chegou

# --- vídeos longos vão em partes, e o ventilador nunca recebe um arquivo que o trava
assert [v.partes_de(n) for n in (0, 1, 600, 601, 981, 1200, 1201)] == [1, 1, 1, 2, 2, 2, 3]
v.MAX_QUADROS = 3; quadros = [c.quadro(np.full((L, L, 3), 30 * k, np.uint8)) for k in range(8)]
ps = v.dividir(c.arquivo(quadros)); assert [v.contar_quadros(x) for x in ps] == [2, 3, 3]
assert b"".join(x[579:-100000] for x in ps) == b"".join(quadros) and ps[1] == c.arquivo(quadros[2:5])
assert v.dividir(b"outro formato") == [b"outro formato"] and v.dividir(dados) == [dados]
v.MAX_QUADROS = 600
assert v.nomes_partes("video_20.bin", 2) == ["video_1.bin", "video_2.bin"] and v.nomes_partes("A.bin", 1) == ["A.bin"]
assert v.nomes_partes("ABCDEFGH.bin", 2) == ["ABCDEF_1.bin", "ABCDEF_2.bin"]
antes = list(f.nomes)
try: v.enviar(bytes(v.MAX_BYTES + 1), "G.bin", host="127.0.0.1"); raise SystemExit("devia recusar")
except v.ErroVentilador as erro: assert "30 segundos" in str(erro) and f.nomes == antes
# publicar: troca só o autorizado, desfaz tudo se uma parte falhar, e toca em sequência
guardados = {n: getattr(v, n) for n in ("enviar", "estado", "apagar", "comando", "time")}
class Relogio: sleep = staticmethod(lambda s: None)
no, ordem = ["P_1.bin", "OUTRO.bin"], []
def finge(dados, nome, *a):
    ordem.append(nome); no.append(nome)
    if dados == b"ruim": raise v.ErroVentilador("caiu")
v.time, v.enviar, v.apagar = Relogio, finge, lambda n, h=None: no.remove(n)
v.estado = lambda h=None: {"arquivos": list(enumerate(sorted(no), 1)), "atual": 1, "tocando": True}
v.comando = lambda cod, i=None, host=None: (ordem.append((cod, i)), {"atual": i, "arquivos": []})[1]
try: v.publicar([("P_1.bin", b"a"), ("P_2.bin", b"b")]); raise SystemExit("devia recusar")
except v.ErroVentilador as erro: assert "Já existe P_1" in str(erro) and no == ["P_1.bin", "OUTRO.bin"]
v.publicar([("P_1.bin", b"a"), ("P_2.bin", b"b")], ["P_1.bin"])
assert ordem == ["P_1.bin", "P_2.bin", ("40", 2), ("36", None)] and sorted(no) == ["OUTRO.bin", "P_1.bin", "P_2.bin"], ordem
try: v.publicar([("Q_1.bin", b"a"), ("Q_2.bin", b"ruim")]); raise SystemExit("devia falhar")
except v.ErroVentilador: assert sorted(no) == ["OUTRO.bin", "P_1.bin", "P_2.bin"]
assert v.esvazia({"arquivos": [(1, "A.bin")]}, ["a.BIN"]) and not v.esvazia({"arquivos": []}, ["A.bin"])
assert not v.esvazia({"arquivos": [(1, "A.bin"), (2, "B.bin")]}, ["A.bin"])
tudo, no[:] = list(no), ["P_1.bin"]                                                    # o único não é trocado
try: v.publicar([("P_1.bin", b"a")], ["P_1.bin"]); raise SystemExit("devia recusar")
except v.ErroVentilador as erro: assert "outro nome" in str(erro) and no == ["P_1.bin"]
no[:] = tudo
ordem.clear(); v.publicar([("S.bin", b"a")]); assert ordem == ["S.bin", ("40", 4), ("37", None)], ordem
for n, g in guardados.items(): setattr(v, n, g)

# --- cartão SD (numa pasta no lugar do cartão)
import cartao
assert isinstance(cartao.cartoes(), list)
sd = tempfile.mkdtemp(); grande = bytes(range(256)) * 9000
assert cartao.gravar(grande, sd, "A.bin") and open(os.path.join(sd, "A.bin"), "rb").read() == grande
passos = iter(range(99)); assert not cartao.gravar(b"x" * 5000000, sd, "A.bin", cancelar=lambda: next(passos) >= 2)
assert open(os.path.join(sd, "A.bin"), "rb").read() == grande and os.listdir(sd) == ["A.bin"]      # o antigo fica
assert cartao.existente(sd, "a.BIN") == "A.bin" and cartao.existente(sd, "b.bin") is None
assert cartao.pasta(sd) == sd; os.mkdir(os.path.join(sd, "video"))
for n in "12": open(os.path.join(sd, "video", n + ".bin"), "w").close()
assert cartao.pasta(sd) == os.path.join(sd, "video")

f.surdo = True; assert "Desligue da tomada" in falha()                                 # travado sem anotação

print(f"ok - quadro em {dt*1000:.0f} ms")

# ---- fundo atrás da imagem
import midia
from PIL import Image
larga = midia.ImagemParada(np.full((90, 160, 3), 200, np.uint8))
a = midia.Ajustes(segundos=2)
sem = midia.quadro(larga, 0, a)
assert midia.total(larga, a) == 1 and not sem[:80].any()
a.fundo = midia.abrir_vinil("galactico")
n = midia.total(larga, a)
com = [midia.quadro(larga, i, a) for i in (0, 1, n)]
assert n == 40 and (com[0][150:300, 20:-20] == 200).all() and com[0][40:80, 224].any()       # vídeo na frente, vinil em volta
assert (com[0] == com[2]).all() and (com[0] != com[1]).any()                                  # recomeça sem pulo
a.fundo_rpm = 0
assert midia.total(larga, a) == 1
furo = Image.new("RGBA", (100, 100), (255, 0, 0, 255)); furo.paste((0, 0, 0, 0), (30, 30, 70, 70))
furada = midia.ImagemParada(midia._sobre_preto(furo))
assert furada.rgb.shape[2] == 4 and (midia.quadro(furada, 0, a)[200:240, 200:240] == midia.quadro(larga, 0, midia.Ajustes(fundo=a.fundo, fundo_rpm=0, zoom=0.001))[200:240, 200:240]).mean() > 0.99
liso = midia.ImagemParada(np.pad(np.full((60, 60, 3), 200, np.uint8), ((20, 20), (20, 20), (0, 0))))
a.tirar_fundo = True
assert midia.quadro(liso, 0, a)[30:60, 224].any()                                             # fundo liso retirado mostra o vinil
gif = midia.Sequencia("gif", [midia._guardar(np.full((50, 80, 3), k, np.uint8)) for k in (50, 250)])
b = midia.Ajustes(fundo=a.fundo)
assert midia.total(gif, b) == 100 and midia.total(gif, midia.Ajustes()) == 2
# ---- repetir: as voltas vão gravadas no arquivo
a, b = midia.Ajustes(repetir=3), midia.Ajustes(repetir=80, fundo=a.fundo)
um, tres = midia.converter(gif, midia.Ajustes(), v.Conversor(448)), midia.converter(gif, a, v.Conversor(448))
assert v.contar_quadros(um) == 2 and v.contar_quadros(tres) == 6 and tres[579:-100000] == um[579:-100000] * 3
assert midia.total(gif, b) == 160 and midia.total(gif, midia.Ajustes(repetir=9999)) == 1200 == midia.max_repetir(gif, a) * 2
assert midia.total(larga, a) == 1 and midia.max_repetir(larga, a) == 1                        # imagem parada usa a duração
video = midia.Sequencia("video", gif.quadros * 15)                                            # 30 quadros, com vinil girando
b = midia.Ajustes(repetir=4, segundos=1.5, fundo=midia.abrir_vinil("galactico")); n = midia.total(video, b)
q = [midia.quadro(video, i, b) for i in (0, 30, n)]
assert n == 120 and (q[0][200:250, 150:300] == q[1][200:250, 150:300]).all()                  # o vídeo recomeça a cada volta...
assert (q[0] != q[1]).any() and (q[0] == q[2]).all()                                          # ...o vinil segue girando e fecha no fim
assert v.contar_quadros(midia.converter(video, b, v.Conversor(448))) == 120
print("ok - fundo e repetir")
