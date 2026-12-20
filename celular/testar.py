"""Abre o app do celular no navegador do computador, fazendo o papel da parte nativa.

python celular/testar.py [pasta de amostras]   ->   http://localhost:8765
Só aceita conexões deste computador e só fala com o ventilador.
"""
import base64
import http.server
import itertools
import json
import os
import socket
import sys
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
AMOSTRAS = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else None
HOST, PORTAS = os.environ.get("VENTILADOR", "192.168.4.1"), {5233, 5499}
canais, numero = {}, itertools.count(1)


def ponte(p):
    m = p["metodo"]
    if m == "conectar":
        if p["porta"] not in PORTAS:
            raise ValueError("porta")
        i = next(numero)
        canais[i] = socket.create_connection((HOST, p["porta"]), timeout=4)
        canais[i].setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return i
    if m == "enviar":
        canais[p["id"]].settimeout(15)
        canais[p["id"]].sendall(base64.b64decode(p["dados"]))
    elif m == "receber":
        s = canais[p["id"]]
        s.settimeout(p["ms"] / 1000)
        try:
            d = s.recv(8192)
        except socket.timeout:
            return ""
        if not d:
            raise OSError("fechada")
        return base64.b64encode(d).decode()
    elif m == "fechar":
        s = canais.pop(p["id"], None)
        if s:
            s.close()
    return None


class Pedido(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a):
        super().__init__(*a, directory=os.path.join(AQUI, "www"))

    def translate_path(self, caminho):
        c = urllib.parse.unquote(urllib.parse.urlsplit(caminho).path)
        if AMOSTRAS and c.startswith("/amostras/"):
            return os.path.join(AMOSTRAS, os.path.basename(c))
        return super().translate_path(caminho)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        # uma página de outro site não pode usar a ponte
        if self.headers.get("Host") != "localhost:8765" or self.headers.get("Origin") != "http://localhost:8765":
            self.send_error(403)
            return
        corpo = self.rfile.read(int(self.headers["Content-Length"]))
        try:
            r = {"valor": ponte(json.loads(corpo))}
        except (OSError, KeyError, ValueError) as e:
            r = {"erro": str(e) or type(e).__name__}
        b = json.dumps(r).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("http://localhost:8765", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", 8765), Pedido).serve_forever()
