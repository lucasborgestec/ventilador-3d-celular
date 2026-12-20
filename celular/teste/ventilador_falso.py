"""Ventilador de mentira para testar os apps: responde nas mesmas portas e guarda o arquivo recebido.

python ventilador_falso.py pasta_de_saida
"""
import os
import re
import socket
import sys
import threading

FIM = b"a4a8c2e3"
SAIDA = sys.argv[1]
arquivos, estado = ["BOLA3D.bin"], {"atual": 1}


def lista():
    itens = b"".join(b"%02d%02d%s" % (len(n) + 2, i, n.encode()) for i, n in enumerate(arquivos, 1))
    return b"c30c38abc" + itens + b"%02dHM11" % estado["atual"] + FIM


def controle(s):
    buf = b""
    while d := s.recv(4096):
        buf += d
        while (f := buf.find(FIM)) >= 0:
            m, buf = buf[:f], buf[f + 8:]
            print("comando", m, flush=True)
            cod, n = m[4:6], int(m[9:11] or 0) if m[6:9] == b"abe" else 0
            if cod == b"40":
                estado["atual"] = n
            elif cod == b"39":
                del arquivos[n - 1]
            elif cod == b"38":
                s.sendall(lista())


def envio(s):
    buf, nome, total, blocos = b"", None, 0, []
    while d := s.recv(65536):
        buf += d
        while True:
            if buf.startswith(b"d31d66DF") and (f := buf.find(FIM, 13)) >= 0:
                nome, total = buf[13:f].decode(), int.from_bytes(buf[9:13], "big")
                assert buf[8] == len(nome) + 0x3D and total % 1440 == 0 and re.fullmatch(r"[\w-]{1,16}\.bin", nome, re.A)
                buf = buf[f + 8:]
                print("pedido", nome, total, flush=True)
                s.sendall(b"d30d66abc" + FIM)
            elif buf.startswith(b"d31d88JMP") and len(buf) >= 1460:
                assert buf[1449:1460] == b"000" + FIM
                blocos.append(buf[9:1449])
                buf = buf[1460:]
                if len(blocos) % 20 == 0 or len(blocos) * 1440 == total:
                    s.sendall(b"d30d88abc" + FIM)
            elif buf.startswith(b"d31d88DEF" + FIM):
                assert len(blocos) * 1440 == total
                buf = buf[17:]
                arquivos.append(nome)
                with open(os.path.join(SAIDA, "recebido.tmp"), "wb") as a:
                    a.write(b"".join(blocos))
                os.replace(os.path.join(SAIDA, "recebido.tmp"), os.path.join(SAIDA, "recebido.bin"))
                print("recebido", nome, total, flush=True)
            else:
                break


def ouvir(porta, f):
    srv = socket.create_server(("0.0.0.0", porta))
    while True:
        s, _ = srv.accept()

        def atender(s=s):
            try:
                f(s)
            except OSError as e:
                print("queda", porta, e, flush=True)
            finally:
                s.close()
        threading.Thread(target=atender, daemon=True).start()


os.makedirs(SAIDA, exist_ok=True)
threading.Thread(target=ouvir, args=(5233, controle), daemon=True).start()
print("ouvindo", flush=True)
ouvir(5499, envio)
