// Formato .bin do T40. Espelho de ventilador.py: os dois têm de gerar os mesmos bytes (ver celular/testar.py).
'use strict';
const F = (() => {
  const LEDS = 112, ANGULOS = 450, PLANOS = 6, AUDIO = 1600, CAUDA = 100000, RAIO = PLANOS * 42;
  const IMAGEM = ANGULOS * RAIO, QUADRO = IMAGEM + AUDIO, CAB = 579, EMENDA = 2 * RAIO, FPS = 20, LADO = 448;
  const rint = x => { const r = Math.round(x); return r - x === 0.5 && r % 2 ? r - 1 : r; };

  function cabecalho() {
    const t = [];
    for (let i = 0; i < 256; i++) {
      let c = i;
      for (let k = 0; k < 8; k++) c = c & 1 ? (c >> 1) ^ 0xA001 : c >> 1;
      t.push(c >> 8);
    }
    const h = new Uint8Array(CAB);
    h.set([0xEE, 0x31, 0x31, 0x01]);
    for (let i = 4; i < CAB; i++) h[i] = h[i - 1] ^ t[i % 255];
    return h;
  }

  class Conversor {
    constructor(girar = 0, espelhar = false) {
      this.pos = new Uint32Array(ANGULOS * LEDS * 3);
      const c = (LADO - 1) / 2, lim = v => Math.min(LADO - 1, Math.max(0, rint(v)));
      let p = 0;
      for (let k = 0; k < ANGULOS; k++) {
        let a = -2 * Math.PI * k / ANGULOS;
        if (espelhar) a = Math.PI - a;
        a += girar * Math.PI / 180;
        const cx = Math.cos(a), sy = Math.sin(a);
        for (let l = 0; l < LEDS; l++) {
          const r = (LEDS - 0.5 - l) * (LADO - 1) / (2 * LEDS - 1);
          const i = (lim(c + sy * r) * LADO + lim(c + cx * r)) * 4;
          this.pos[p++] = i + 1;        // verde, vermelho, azul
          this.pos[p++] = i;
          this.pos[p++] = i + 2;
        }
      }
      this.gama = Uint8Array.from({length: 256}, (_, i) => rint(63 * (i / 255) ** 2));
      this.nivel = new Uint8Array(LEDS * 3);
    }

    // rgba: LADO x LADO x 4. Escreve um quadro em saida a partir da posição o.
    quadro(rgba, saida, o) {
      const {pos, gama, nivel} = this;
      let p = 0, s = o;
      for (let k = 0; k < ANGULOS; k++) {
        for (let i = 0; i < 336; i++) nivel[i] = gama[rgba[pos[p++]]];
        for (let b = PLANOS - 1; b >= 0; b--) {
          for (let i = 0; i < 336; i += 8) {
            let x = 0;
            for (let j = 0; j < 8; j++) x = x << 1 | nivel[i + j] >> b & 1;
            saida[s++] = x;
          }
        }
      }
      // as pontas do bloco de áudio aparecem na emenda do círculo: repetem os raios vizinhos
      for (let j = 0; j < 3; j++) {
        saida.copyWithin(o + IMAGEM + j * RAIO, o, o + RAIO);
        saida.copyWithin(o + QUADRO - (j + 1) * RAIO, o + IMAGEM - RAIO, o + IMAGEM);
      }
    }
  }

  const tamanho = n => CAB + n * QUADRO + CAUDA;
  function novoArquivo(n) {
    const a = new Uint8Array(tamanho(n));
    a.set(cabecalho());
    return a;
  }
  function fecharArquivo(a) {       // o fim do cabeçalho também aparece na emenda, quando o arquivo recomeça
    for (let j = 0; j < 2; j++) a.copyWithin(CAB - EMENDA + j * RAIO, CAB + IMAGEM - RAIO, CAB + IMAGEM);
    return a;
  }
  return {LEDS, ANGULOS, QUADRO, CAB, FPS, LADO, Conversor, novoArquivo, fecharArquivo, tamanho};
})();
