// Abre imagem, GIF, vídeo ou modelo 3D e converte para o ventilador. Espelho de midia.py.
'use strict';

function carregarImagem(blob) {
  return new Promise((ok, falha) => {
    const im = new Image(), url = URL.createObjectURL(blob);
    im.onload = () => { URL.revokeObjectURL(url); ok(im); };
    im.onerror = () => { URL.revokeObjectURL(url); falha(new Error('Não consegui abrir esta imagem.')); };
    im.src = url;
  });
}

const M = (() => {
  const LADO = F.LADO, FPS = F.FPS, MAX = 30;       // segundos: a memória do celular é o limite
  const tela = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
  const ctx2d = c => c.getContext('2d', {willReadFrequently: true});
  const ajustesPadrao = () => ({encaixe: 'inteira', zoom: 1, dx: 0, dy: 0, girar: 0, brilho: 1, saturacao: 1.2,
    tirarFundo: false, tolerancia: 40, segundos: 5, inicio: 0, inclinacao: 15, emPe: 'y', cor: [90, 200, 255]});

  class Imagem {
    constructor(im) {
      this.tipo = 'imagem';
      const f = Math.min(1, 2048 / Math.max(im.naturalWidth, im.naturalHeight));
      this.largura = Math.max(1, Math.round(im.naturalWidth * f));
      this.altura = Math.max(1, Math.round(im.naturalHeight * f));
      this.c = tela(this.largura, this.altura);
      this.c.getContext('2d').drawImage(im, 0, 0, this.largura, this.altura);
    }
    total() { return 1; }
    quadro() { return this.c; }
    fechar() {}
  }

  // ---- GIF animado: decodifica em ordem, guardando só o último quadro montado
  function lerGif(buf) {
    const u = new Uint8Array(buf), q = [];
    const w = u[6] | u[7] << 8, h = u[8] | u[9] << 8;
    let o = 13, global = null, gce = {};
    const tabela = n => { const t = u.subarray(o, o + 3 * n); o += 3 * n; return t; };
    if (u[10] & 128) global = tabela(2 << (u[10] & 7));
    const pular = () => { while (o < u.length && u[o]) o += u[o] + 1; o++; };
    while (o < u.length && u[o] !== 0x3B) {
      const b = u[o++];
      if (b === 0x21) {
        if (u[o++] === 0xF9) gce = {descarte: u[o + 1] >> 2 & 7, ms: (u[o + 2] | u[o + 3] << 8) * 10, transp: u[o + 1] & 1 ? u[o + 4] : -1};
        pular();
      } else if (b === 0x2C) {
        const r = {x: u[o] | u[o + 1] << 8, y: u[o + 2] | u[o + 3] << 8, w: u[o + 4] | u[o + 5] << 8, h: u[o + 6] | u[o + 7] << 8};
        const f = u[o + 8];
        o += 9;
        r.cores = f & 128 ? tabela(2 << (f & 7)) : global;
        r.entre = !!(f & 64);
        r.min = u[o++];
        r.de = o;
        pular();
        q.push({transp: -1, descarte: 0, ...gce, ...r, ms: Math.max(gce.ms || 100, 20)});
        gce = {};
      } else break;
    }
    return {u, w, h, q};
  }
  function pixelsGif(u, r) {                        // LZW
    const n = r.w * r.h, saida = new Uint8Array(n), ant = new Uint16Array(4096), suf = new Uint8Array(4096), pilha = new Uint8Array(4097);
    const limpar = 1 << r.min, fim = limpar + 1;
    let tam = r.min + 1, prox = limpar + 2, velho = -1, primeiro = 0, acc = 0, bits = 0, k = 0, o = r.de, resta = 0;
    for (let i = 0; i < limpar; i++) suf[i] = i;
    for (;;) {
      while (bits < tam) {
        if (!resta) { resta = u[o++]; if (!resta) return saida; }
        acc |= u[o++] << bits;
        bits += 8;
        resta--;
      }
      let c = acc & (1 << tam) - 1;
      acc >>= tam;
      bits -= tam;
      if (c === limpar) { tam = r.min + 1; prox = limpar + 2; velho = -1; continue; }
      if (c === fim || c > prox) return saida;
      const atual = c;
      let p = 0;
      if (velho < 0) { saida[k++] = primeiro = suf[c]; velho = c; continue; }
      if (c === prox) { pilha[p++] = primeiro; c = velho; }
      while (c >= limpar) { pilha[p++] = suf[c]; c = ant[c]; }
      pilha[p++] = primeiro = suf[c];
      while (p && k < n) saida[k++] = pilha[--p];
      if (prox < 4096) {
        ant[prox] = velho;
        suf[prox++] = primeiro;
        if (prox === 1 << tam && tam < 12) tam++;
      }
      velho = atual;
      if (k >= n) return saida;
    }
  }
  class Gif {
    constructor(g) {
      this.tipo = 'gif';
      this.g = g;
      this.largura = g.w;
      this.altura = g.h;
      this.c = tela(g.w, g.h);
      this.x = ctx2d(this.c);
      this.feito = -1;
      let t = 0;
      this.fins = [];
      for (const q of g.q) { t += q.ms / 1000; this.fins.push(t); if (t >= MAX) break; }
      this.n = Math.max(1, Math.round(Math.min(t, MAX) * FPS));
    }
    total() { return this.n; }
    quadro(i) {
      let k = 0;
      while (k < this.fins.length - 1 && this.fins[k] <= i / FPS + 1e-6) k++;
      if (k < this.feito) this.feito = -1;
      while (this.feito < k) this.#avancar();
      return this.c;
    }
    #avancar() {
      const {x, g} = this;
      if (this.feito < 0) x.clearRect(0, 0, g.w, g.h);
      else {
        const a = g.q[this.feito];
        if (a.descarte === 2) x.clearRect(a.x, a.y, a.w, a.h);
        else if (a.descarte === 3 && this.antes) x.putImageData(this.antes, 0, 0);
      }
      const q = g.q[++this.feito];
      this.antes = q.descarte === 3 ? x.getImageData(0, 0, g.w, g.h) : null;
      const px = pixelsGif(g.u, q), im = x.getImageData(q.x, q.y, q.w, q.h), d = im.data;
      const linhas = [];
      if (q.entre) for (const [a, b] of [[0, 8], [4, 8], [2, 4], [1, 2]]) for (let y = a; y < q.h; y += b) linhas.push(y);
      for (let y = 0, s = 0; y < q.h; y++) {
        let o = (q.entre ? linhas[y] : y) * q.w * 4;
        for (let z = 0; z < q.w; z++, s++, o += 4) {
          const c = px[s];
          if (c === q.transp) continue;
          d[o] = q.cores[c * 3];
          d[o + 1] = q.cores[c * 3 + 1];
          d[o + 2] = q.cores[c * 3 + 2];
          d[o + 3] = 255;
        }
      }
      x.putImageData(im, q.x, q.y);
    }
    fechar() {}
  }

  class Video {
    static abrir(blob) {
      return new Promise((ok, falha) => {
        const v = document.createElement('video'), eu = new Video();
        eu.url = URL.createObjectURL(blob);
        v.muted = v.playsInline = true;
        v.preload = 'auto';
        v.className = 'fora';          // fora da tela, mas na página: senão o iPhone não decodifica
        document.body.append(v);
        eu.v = v;
        eu.tipo = 'video';
        const prazo = setTimeout(() => v.onerror(), 20000);
        v.onerror = () => { clearTimeout(prazo); eu.fechar(); falha(new Error('Não consegui abrir este vídeo.')); };
        v.onloadeddata = () => {
          clearTimeout(prazo);
          v.onerror = v.onloadeddata = null;
          eu.largura = v.videoWidth;
          eu.altura = v.videoHeight;
          if (!eu.largura || !Number.isFinite(v.duration)) { eu.fechar(); falha(new Error('Este vídeo não tem imagem que eu consiga ler.')); return; }
          eu.duracao = v.duration;
          ok(eu);
        };
        v.src = eu.url;
        v.load();
      });
    }
    total(a) { return Math.max(1, Math.round(Math.min(a.segundos, this.duracao - a.inicio) * FPS)); }
    quadro() { return this.v; }        // na prévia o vídeo corre sozinho
    previa(a) {
      const {v} = this, fim = Math.min(this.duracao, a.inicio + a.segundos);
      if (v.currentTime < a.inicio - 0.1 || v.currentTime >= fim - 0.02 || v.ended) v.currentTime = a.inicio;
      if (v.paused) v.play().catch(() => {});
    }
    async parar() { this.v.pause(); }
    ir(t) {                            // leva o vídeo ao instante t e espera a imagem estar pronta
      const {v} = this;
      return new Promise((ok, falha) => {
        const prazo = setTimeout(() => falha(new Error('O celular parou de ler o vídeo. Tente um trecho menor.')), 15000);
        v.addEventListener('seeked', () => {
          clearTimeout(prazo);
          if (v.requestVideoFrameCallback) {
            const r = setTimeout(ok, 120);
            v.requestVideoFrameCallback(() => { clearTimeout(r); ok(); });
          } else requestAnimationFrame(() => ok());
        }, {once: true});
        v.currentTime = Math.min(t, Math.max(0, this.duracao - 0.001));
      });
    }
    async exato(i, a) { await this.ir(a.inicio + i / FPS + 0.001); return this.v; }
    fechar() { this.v.pause(); this.v.removeAttribute('src'); this.v.load(); this.v.remove(); URL.revokeObjectURL(this.url); }
  }

  async function abrir(arquivo) {
    const ext = (/\.([^.]+)$/.exec(arquivo.name) || ['', ''])[1].toLowerCase();
    if (Modelo.tipos.includes(ext)) return Modelo.abrir(await arquivo.arrayBuffer(), ext);
    if (/^video\//.test(arquivo.type) || /^(mp4|mov|m4v|webm|mkv|3gp)$/.test(ext)) return Video.abrir(arquivo);
    if (ext === 'gif' || arquivo.type === 'image/gif') {
      const g = lerGif(await arquivo.arrayBuffer());
      if (g.q.length > 1) return new Gif(g);
    }
    if (/^image\//.test(arquivo.type) || /^(png|jpe?g|webp|bmp|gif|heic|heif|avif)$/.test(ext)) return new Imagem(await carregarImagem(arquivo));
    throw new Error('Não conheço este tipo de arquivo. Use imagem, GIF, vídeo, STL, 3MF, OBJ ou GLB.');
  }

  // ---- composição
  function semFundo(x, w, h, tolerancia) {          // apaga a cor das bordas, só onde encosta na borda
    const im = x.getImageData(0, 0, w, h), d = im.data, borda = [];
    for (let i = 0; i < w; i++) borda.push(i, (h - 1) * w + i);
    for (let i = 0; i < h; i++) borda.push(i * w, i * w + w - 1);
    const cor = [0, 1, 2].map(k => { const v = borda.map(p => d[p * 4 + k]).sort((a, b) => a - b); return v[v.length >> 1]; });
    const igual = p => Math.max(Math.abs(d[p * 4] - cor[0]), Math.abs(d[p * 4 + 1] - cor[1]), Math.abs(d[p * 4 + 2] - cor[2])) <= tolerancia;
    const marca = new Uint8Array(w * h), pilha = new Int32Array(w * h);
    let n = 0;
    const por = p => { if (!marca[p] && igual(p)) { marca[p] = 1; pilha[n++] = p; } };
    borda.forEach(por);
    while (n) {
      const p = pilha[--n], c = p % w;
      if (c) por(p - 1);
      if (c < w - 1) por(p + 1);
      if (p >= w) por(p - w);
      if (p < w * (h - 1)) por(p + w);
    }
    for (let y = 0, p = 0; y < h; y++) for (let c = 0; c < w; c++, p++) {
      let f = marca[p];                             // come 1 pixel da borda do desenho, onde sobra a cor do fundo
      for (let a = Math.max(0, y - 1); !f && a <= Math.min(h - 1, y + 1); a++)
        for (let b = Math.max(0, c - 1); !f && b <= Math.min(w - 1, c + 1); b++) f = marca[a * w + b];
      if (f) d[p * 4] = d[p * 4 + 1] = d[p * 4 + 2] = 0;
    }
    x.putImageData(im, 0, 0);
  }

  class Compositor {
    constructor() { this.c = tela(LADO, LADO); this.x = ctx2d(this.c); this.sf = null; }
    // desenha na tela interna e devolve os pixels prontos (LADO x LADO x 4)
    compor(fonte, origem, a) {
      const {x} = this;
      let w = fonte.largura, h = fonte.altura;
      if (a.tirarFundo && fonte.tipo !== 'modelo') origem = this.#recortar(fonte, origem, a);
      const esc = a.zoom * {preencher: LADO / Math.min(w, h), inteira: LADO / Math.max(w, h), circulo: LADO / Math.hypot(w, h)}[fonte.tipo === 'modelo' ? 'inteira' : a.encaixe];
      x.setTransform(1, 0, 0, 1, 0, 0);
      x.fillStyle = '#000';
      x.fillRect(0, 0, LADO, LADO);
      x.imageSmoothingEnabled = true;
      x.imageSmoothingQuality = 'high';
      x.translate(LADO / 2 + a.dx * LADO, LADO / 2 + a.dy * LADO);
      x.rotate(a.girar * Math.PI / 180);
      x.scale(esc, esc);
      x.drawImage(origem, -w / 2, -h / 2, w, h);
      const im = x.getImageData(0, 0, LADO, LADO), d = im.data, s = a.saturacao, b = a.brilho;
      if (s !== 1 || b !== 1) {
        for (let i = 0; i < d.length; i += 4) {     // Uint8ClampedArray já limita entre 0 e 255
          const c = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
          d[i] = (c + (d[i] - c) * s) * b;
          d[i + 1] = (c + (d[i + 1] - c) * s) * b;
          d[i + 2] = (c + (d[i + 2] - c) * s) * b;
        }
      }
      return im;
    }
    #recortar(fonte, origem, a) {
      const f = Math.min(1, 640 / Math.max(fonte.largura, fonte.altura)), w = Math.max(1, Math.round(fonte.largura * f)), h = Math.max(1, Math.round(fonte.altura * f));
      if (fonte.tipo === 'imagem' && this.sf && this.sf.fonte === fonte && this.sf.tol === a.tolerancia) return this.sf.c;
      if (!this.sf || this.sf.c.width !== w || this.sf.c.height !== h) { const c = tela(w, h); this.sf = {c, x: ctx2d(c)}; }
      const {c, x} = this.sf;
      x.fillStyle = '#000';
      x.fillRect(0, 0, w, h);
      x.drawImage(origem, 0, 0, w, h);
      semFundo(x, w, h, a.tolerancia);
      this.sf.fonte = fonte;
      this.sf.tol = a.tolerancia;
      return c;
    }
  }

  // suaviza de leve (3x3, sigma 0,6) para os LEDs não serrilharem
  const G = (() => { const e = Math.exp(-1 / (2 * 0.36)), t = 1 + 2 * e; return [e / t, 1 / t]; })();
  function suavizar(d, t) {
    const [a, b] = G, L = LADO * 4;
    for (let y = 0, o = 0; y < LADO; y++) for (let x = 0; x < LADO; x++, o += 4) {
      const e = x ? o - 4 : o + 4, r = x < LADO - 1 ? o + 4 : o - 4;
      for (let k = 0; k < 3; k++) t[o + k] = a * (d[e + k] + d[r + k]) + b * d[o + k];
    }
    for (let y = 0, o = 0; y < LADO; y++) {
      const c = y ? -L : L, f = y < LADO - 1 ? L : -L;
      for (let x = 0; x < LADO; x++, o += 4) for (let k = 0; k < 3; k++) d[o + k] = a * (t[o + c + k] + t[o + f + k]) + b * t[o + k];
    }
  }

  async function converter(fonte, a, cfg, progresso, cancelar) {
    const n = fonte.total(a), copias = fonte.tipo === 'imagem' ? Math.max(1, Math.round(a.segundos * FPS)) : n;
    const saida = F.novoArquivo(copias), conv = new F.Conversor(-cfg.girar, cfg.espelhar), comp = new Compositor(), tmp = new Float32Array(LADO * LADO * 4);
    let folga = performance.now();
    for (let i = 0; i < n; i++) {
      if (cancelar && cancelar()) return null;
      const im = comp.compor(fonte, fonte.exato ? await fonte.exato(i, a) : fonte.quadro(i, a), a);
      suavizar(im.data, tmp);
      conv.quadro(im.data, saida, F.CAB + i * F.QUADRO);
      if (progresso) progresso(i + 1, n);
      if (performance.now() - folga > 60) { await new Promise(r => setTimeout(r)); folga = performance.now(); }
    }
    for (let i = n; i < copias; i++) saida.copyWithin(F.CAB + i * F.QUADRO, F.CAB, F.CAB + F.QUADRO);
    return F.fecharArquivo(saida);
  }
  return {MAX, abrir, ajustesPadrao, Compositor, converter};
})();
