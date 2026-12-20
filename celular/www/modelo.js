// Lê STL, OBJ, GLB e 3MF e desenha com a mesma luz e câmera do programa do PC (midia.py).
'use strict';
const Modelo = (() => {
  const erro = t => { throw new Error(t); };
  const I4 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];      // por colunas, como no WebGL
  function mult(a, b) {
    const r = new Array(16).fill(0);
    for (let c = 0; c < 4; c++) for (let l = 0; l < 4; l++) for (let k = 0; k < 4; k++) r[c * 4 + l] += a[k * 4 + l] * b[c * 4 + k];
    return r;
  }
  const ponto = (m, x, y, z) => [m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13],
    m[2] * x + m[6] * y + m[10] * z + m[14]];
  function transformar(pos, m) {
    const r = new Float32Array(pos.length);
    for (let i = 0; i < pos.length; i += 3) r.set(ponto(m, pos[i], pos[i + 1], pos[i + 2]), i);
    return r;
  }
  function normaisPlanas(p) {
    const n = new Float32Array(p.length);
    for (let i = 0; i < p.length; i += 9) {
      const ax = p[i + 3] - p[i], ay = p[i + 4] - p[i + 1], az = p[i + 5] - p[i + 2];
      const bx = p[i + 6] - p[i], by = p[i + 7] - p[i + 1], bz = p[i + 8] - p[i + 2];
      const x = ay * bz - az * by, y = az * bx - ax * bz, z = ax * by - ay * bx, t = Math.hypot(x, y, z) || 1;
      for (let k = 0; k < 9; k += 3) { n[i + k] = x / t; n[i + k + 1] = y / t; n[i + k + 2] = z / t; }
    }
    return n;
  }
  // vértices compartilhados + índices -> triângulos soltos com normal suave
  function suaves(vert, idx) {
    const acc = new Float64Array(vert.length), pos = new Float32Array(idx.length * 3), nor = new Float32Array(idx.length * 3);
    for (let i = 0; i < idx.length; i++) for (let k = 0; k < 3; k++) pos[i * 3 + k] = vert[idx[i] * 3 + k];
    for (let i = 0; i + 2 < idx.length; i += 3) {
      const q = i * 3, a0 = pos[q + 3] - pos[q], a1 = pos[q + 4] - pos[q + 1], a2 = pos[q + 5] - pos[q + 2];
      const b0 = pos[q + 6] - pos[q], b1 = pos[q + 7] - pos[q + 1], b2 = pos[q + 8] - pos[q + 2];
      const n0 = a1 * b2 - a2 * b1, n1 = a2 * b0 - a0 * b2, n2 = a0 * b1 - a1 * b0;
      for (let j = 0; j < 3; j++) { const v = idx[i + j] * 3; acc[v] += n0; acc[v + 1] += n1; acc[v + 2] += n2; }
    }
    for (let i = 0; i < idx.length; i++) {
      const v = idx[i] * 3, t = Math.hypot(acc[v], acc[v + 1], acc[v + 2]) || 1;
      for (let k = 0; k < 3; k++) nor[i * 3 + k] = acc[v + k] / t;
    }
    return {pos, nor};
  }

  function stl(buf) {
    const d = new DataView(buf), n = buf.byteLength >= 84 ? d.getUint32(80, true) : 0;
    let pos;
    if (n && 84 + n * 50 === buf.byteLength) {
      pos = new Float32Array(n * 9);
      for (let i = 0; i < n; i++) for (let k = 0; k < 9; k++) pos[i * 9 + k] = d.getFloat32(96 + i * 50 + k * 4, true);
    } else {
      const v = [], re = /vertex\s+(\S+)\s+(\S+)\s+(\S+)/g, t = new TextDecoder().decode(buf);
      for (let m; (m = re.exec(t));) v.push(+m[1], +m[2], +m[3]);
      pos = Float32Array.from(v.slice(0, Math.floor(v.length / 9) * 9));
    }
    return [{pos, nor: normaisPlanas(pos), cor: null}];
  }

  function obj(buf) {
    const vert = [], idx = [], vn = [], idn = [];
    for (const linha of new TextDecoder().decode(buf).split('\n')) {
      const p = linha.trim().split(/\s+/);
      if (p[0] === 'v') vert.push(+p[1], +p[2], +p[3]);
      else if (p[0] === 'vn') vn.push(+p[1], +p[2], +p[3]);
      else if (p[0] === 'f') {
        const indice = (s, n) => { const i = parseInt(s, 10); return i < 0 ? n + i : i - 1; };
        const f = p.slice(1).map(s => { const x = s.split('/'); return [indice(x[0], vert.length / 3), x[2] ? indice(x[2], vn.length / 3) : -1]; });
        for (let k = 1; k < f.length - 1; k++) for (const c of [f[0], f[k], f[k + 1]]) { idx.push(c[0]); idn.push(c[1]); }
      }
    }
    const r = suaves(vert, idx);
    for (let i = 0; i < idn.length; i++) {          // a normal do arquivo, quando existe, vale mais que a calculada
      const q = idn[i] * 3;
      if (q < 0 || q + 2 >= vn.length) continue;
      const t = Math.hypot(vn[q], vn[q + 1], vn[q + 2]) || 1;
      for (let k = 0; k < 3; k++) r.nor[i * 3 + k] = vn[q + k] / t;
    }
    return [{...r, cor: null}];
  }

  async function glb(buf) {
    const d = new DataView(buf);
    if (buf.byteLength < 20 || d.getUint32(0, true) !== 0x46546C67 || d.getUint32(4, true) !== 2) erro('Este GLB está em um formato antigo ou corrompido.');
    let o = 12, json = null, bin = 0;
    while (o + 8 <= buf.byteLength) {
      const n = d.getUint32(o, true), tipo = d.getUint32(o + 4, true);
      if (tipo === 0x4E4F534A) json = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, o + 8, n)));
      else if (tipo === 0x004E4942) bin = o + 8;
      o += 8 + n;
    }
    if ((json.extensionsRequired || []).some(e => /draco|meshopt/i.test(e))) erro('Este GLB está compactado. Exporte sem compressão (Draco ou Meshopt).');
    const LE = {5120: ['getInt8', 1, 127], 5121: ['getUint8', 1, 255], 5122: ['getInt16', 2, 32767], 5123: ['getUint16', 2, 65535],
      5125: ['getUint32', 4, 1], 5126: ['getFloat32', 4, 1]};
    const COMP = {SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4};
    function ler(i) {
      const a = json.accessors[i], [f, t, max] = LE[a.componentType], c = COMP[a.type], v = new Float64Array(a.count * c);
      if (a.bufferView !== undefined) {
        const b = json.bufferViews[a.bufferView], base = bin + (b.byteOffset || 0) + (a.byteOffset || 0), passo = b.byteStride || t * c;
        for (let k = 0; k < a.count; k++) for (let j = 0; j < c; j++) v[k * c + j] = d[f](base + k * passo + j * t, true) / (a.normalized ? max : 1);
      }
      return {v, c, n: a.count};
    }
    const imagens = {};
    async function imagem(i) {
      if (!(i in imagens)) {
        const im = json.images[i];
        if (im.bufferView !== undefined) {
          const v = json.bufferViews[im.bufferView];
          imagens[i] = await carregarImagem(new Blob([new Uint8Array(buf, bin + (v.byteOffset || 0), v.byteLength)], {type: im.mimeType}));
        } else imagens[i] = null;
      }
      return imagens[i];
    }
    const partes = [];
    async function no(i, pai) {
      const n = json.nodes[i];
      let m = n.matrix;
      if (!m) {
        const [x, y, z, w] = n.rotation || [0, 0, 0, 1], s = n.scale || [1, 1, 1], t = n.translation || [0, 0, 0];
        m = [(1 - 2 * (y * y + z * z)) * s[0], 2 * (x * y + z * w) * s[0], 2 * (x * z - y * w) * s[0], 0,
          2 * (x * y - z * w) * s[1], (1 - 2 * (x * x + z * z)) * s[1], 2 * (y * z + x * w) * s[1], 0,
          2 * (x * z + y * w) * s[2], 2 * (y * z - x * w) * s[2], (1 - 2 * (x * x + y * y)) * s[2], 0, t[0], t[1], t[2], 1];
      }
      m = mult(pai, m);
      const prims = n.mesh === undefined ? [] : json.meshes[n.mesh].primitives;
      for (const pr of prims) {
        if ((pr.mode === undefined ? 4 : pr.mode) !== 4 || pr.attributes.POSITION === undefined) continue;
        const p = ler(pr.attributes.POSITION);
        const idx = pr.indices === undefined ? Uint32Array.from({length: p.n}, (_, k) => k) : Uint32Array.from(ler(pr.indices).v);
        const parte = {...suaves(transformar(Float32Array.from(p.v), m), idx), cor: null};
        if (pr.attributes.NORMAL !== undefined) {           // normais do arquivo, giradas pela inversa transposta
          const nn = ler(pr.attributes.NORMAL).v;
          const c = [m[5] * m[10] - m[6] * m[9], m[6] * m[8] - m[4] * m[10], m[4] * m[9] - m[5] * m[8],
            m[9] * m[2] - m[10] * m[1], m[10] * m[0] - m[8] * m[2], m[8] * m[1] - m[9] * m[0],
            m[1] * m[6] - m[2] * m[5], m[2] * m[4] - m[0] * m[6], m[0] * m[5] - m[1] * m[4]];
          for (let k = 0; k < idx.length; k++) {
            const q = idx[k] * 3, x = nn[q], y = nn[q + 1], z = nn[q + 2];
            const r = [c[0] * x + c[3] * y + c[6] * z, c[1] * x + c[4] * y + c[7] * z, c[2] * x + c[5] * y + c[8] * z];
            const t = Math.hypot(r[0], r[1], r[2]) || 1;
            parte.nor.set([r[0] / t, r[1] / t, r[2] / t], k * 3);
          }
        }
        const mat = pr.material === undefined ? null : json.materials[pr.material], pbr = (mat && mat.pbrMetallicRoughness) || {};
        if (pr.attributes.COLOR_0 !== undefined) {
          const c = ler(pr.attributes.COLOR_0);
          parte.cores = new Float32Array(idx.length * 4).fill(1);
          for (let k = 0; k < idx.length; k++) for (let j = 0; j < c.c; j++) parte.cores[k * 4 + j] = c.v[idx[k] * c.c + j];
        }
        const tex = pbr.baseColorTexture, canal = tex && pr.attributes['TEXCOORD_' + (tex.texCoord || 0)];
        if (canal !== undefined) {
          const im = await imagem(json.textures[tex.index].source);
          if (im) {
            const uv = ler(canal).v;
            parte.uv = new Float32Array(idx.length * 2);
            for (let k = 0; k < idx.length; k++) { parte.uv[k * 2] = uv[idx[k] * 2]; parte.uv[k * 2 + 1] = uv[idx[k] * 2 + 1]; }
            parte.tex = im;
          }
        }
        if (pbr.baseColorFactor || parte.tex || parte.cores) parte.cor = pbr.baseColorFactor || [1, 1, 1, 1];
        partes.push(parte);
      }
      for (const f of n.children || []) await no(f, m);
    }
    const cena = json.scenes ? json.scenes[json.scene || 0].nodes : json.nodes.map((_, i) => i);
    for (const i of cena) await no(i, I4);
    return partes;
  }

  async function descompactar(buf) {       // zip -> {nome: () => Promise<texto>}
    const d = new DataView(buf), u = new Uint8Array(buf), td = new TextDecoder(), r = {};
    let f = buf.byteLength - 22;
    while (f >= 0 && d.getUint32(f, true) !== 0x06054B50) f--;
    if (f < 0) erro('Este 3MF está corrompido.');
    let o = d.getUint32(f + 16, true);
    for (let k = d.getUint16(f + 10, true); k > 0; k--) {
      const met = d.getUint16(o + 10, true), tam = d.getUint32(o + 20, true), n = d.getUint16(o + 28, true), loc = d.getUint32(o + 42, true);
      const nome = td.decode(u.subarray(o + 46, o + 46 + n)), ini = loc + 30 + d.getUint16(loc + 26, true) + d.getUint16(loc + 28, true);
      r[nome.toLowerCase()] = async () => {
        const b = new Blob([u.subarray(ini, ini + tam)]);
        if (met === 0) return b.text();
        if (typeof DecompressionStream === 'undefined') erro('Este celular é antigo demais para abrir 3MF. Use STL.');
        return new Response(b.stream().pipeThrough(new DecompressionStream('deflate-raw'))).text();
      };
      o += 46 + n + d.getUint16(o + 30, true) + d.getUint16(o + 32, true);
    }
    return r;
  }

  async function tresMF(buf) {
    const zip = await descompactar(buf), docs = {}, partes = [];
    const limpar = p => p.replace(/^\//, '').toLowerCase();
    const todos = (e, n) => e.getElementsByTagNameNS('*', n);
    async function doc(p) {
      if (!docs[p]) {
        if (!zip[p]) erro('Este 3MF está incompleto.');
        const x = new DOMParser().parseFromString(await zip[p](), 'application/xml'), ob = {};
        for (const e of todos(x, 'object')) ob[e.getAttribute('id')] = e;
        docs[p] = {x, ob};
      }
      return docs[p];
    }
    const matriz = s => {
      if (!s) return I4;
      const t = s.trim().split(/\s+/).map(Number);
      return [t[0], t[1], t[2], 0, t[3], t[4], t[5], 0, t[6], t[7], t[8], 0, t[9], t[10], t[11], 1];
    };
    const caminho = (e, padrao) => { const a = [...e.attributes].find(x => x.localName === 'path'); return a ? limpar(a.value) : padrao; };
    async function objeto(p, id, m, nivel) {
      const e = (await doc(p)).ob[id];
      if (!e || nivel > 8) return;
      const vs = todos(e, 'vertex'), ts = todos(e, 'triangle');
      if (ts.length) {
        const v = new Float32Array(vs.length * 3), pos = new Float32Array(ts.length * 9);
        let i = 0;
        for (const x of vs) { v.set(ponto(m, +x.getAttribute('x'), +x.getAttribute('y'), +x.getAttribute('z')), i); i += 3; }
        i = 0;
        for (const x of ts) for (const n of ['v1', 'v2', 'v3']) { const q = x.getAttribute(n) * 3; pos[i++] = v[q]; pos[i++] = v[q + 1]; pos[i++] = v[q + 2]; }
        partes.push({pos, nor: normaisPlanas(pos), cor: null});
      }
      for (const c of todos(e, 'component'))
        await objeto(caminho(c, p), c.getAttribute('objectid'), mult(m, matriz(c.getAttribute('transform'))), nivel + 1);
    }
    const raiz = zip['3d/3dmodel.model'] ? '3d/3dmodel.model' : Object.keys(zip).find(n => n.endsWith('.model'));
    if (!raiz) erro('Este 3MF não tem nenhum modelo.');
    for (const it of todos((await doc(raiz)).x, 'item'))
      await objeto(caminho(it, raiz), it.getAttribute('objectid'), matriz(it.getAttribute('transform')), 0);
    return partes;
  }

  const VERT = `uniform mat4 mvp; uniform mat3 rot; attribute vec3 pos, nor; attribute vec2 uv; attribute vec4 cor;
    varying vec3 n; varying vec2 t; varying vec4 c;
    void main(){ gl_Position = mvp*vec4(pos,1.0); n = rot*nor; t = uv; c = cor; }`;
  const FRAG = `precision highp float; uniform sampler2D tex; uniform bool com_tex; uniform vec4 tinta;
    varying vec3 n; varying vec2 t; varying vec4 c;
    void main(){
      vec4 base = c*tinta; if(com_tex) base *= texture2D(tex, t);
      if(base.a < 0.3) discard;
      vec3 N = normalize(n); if(N.z < 0.0) N = -N;
      float luz = 0.22 + 0.68*max(dot(N, normalize(vec3(-0.45,0.65,0.75))),0.0)
                       + 0.22*max(dot(N, normalize(vec3(0.8,-0.1,0.5))),0.0);
      float brilho = pow(max(dot(N, normalize(vec3(-0.25,0.35,0.95))),0.0), 40.0)*0.25;
      float borda = pow(1.0-N.z, 3.0)*0.25;
      gl_FragColor = vec4(min(base.rgb*luz + brilho + base.rgb*borda, 1.0), 1.0);
    }`;

  class Modelo {
    constructor(partes, ext) {
      this.tipo = 'modelo';
      this.partes = partes.filter(p => p.pos.length);
      if (!this.partes.length) erro('Este arquivo não tem nenhuma malha 3D.');
      const a = [1e30, 1e30, 1e30], b = [-1e30, -1e30, -1e30];
      for (const {pos} of this.partes) {
        for (let i = 0; i < pos.length; i++) { const k = i % 3; if (pos[i] < a[k]) a[k] = pos[i]; if (pos[i] > b[k]) b[k] = pos[i]; }
      }
      const c = this.centro = a.map((x, k) => (x + b[k]) / 2);
      let r = 1e-9;
      for (const {pos} of this.partes) {
        for (let i = 0; i < pos.length; i += 3) r = Math.max(r, Math.hypot(pos[i] - c[0], pos[i + 1] - c[1], pos[i + 2] - c[2]));
      }
      if (!Number.isFinite(r)) erro('Este modelo tem medidas inválidas.');
      this.escala = 1 / r;
      this.emPe = ext === 'stl' || ext === '3mf' ? 'z' : 'y';
      this.semCor = this.partes.some(p => !p.cor);
      this.largura = this.altura = F.LADO;
      this.#preparar();
    }

    #preparar() {
      const tela = this.tela = document.createElement('canvas');
      tela.width = tela.height = F.LADO;
      const g = this.g = tela.getContext('webgl', {antialias: true, alpha: false, preserveDrawingBuffer: true});
      if (!g) erro('Este aparelho não consegue desenhar 3D.');
      const pr = g.createProgram();
      for (const [t, s] of [[g.VERTEX_SHADER, VERT], [g.FRAGMENT_SHADER, FRAG]]) {
        const h = g.createShader(t);
        g.shaderSource(h, s);
        g.compileShader(h);
        if (!g.getShaderParameter(h, g.COMPILE_STATUS)) erro(g.getShaderInfoLog(h));
        g.attachShader(pr, h);
      }
      ['pos', 'nor', 'uv', 'cor'].forEach((n, i) => g.bindAttribLocation(pr, i, n));
      g.linkProgram(pr);
      g.useProgram(pr);
      g.enable(g.DEPTH_TEST);
      g.clearColor(0, 0, 0, 1);
      this.u = Object.fromEntries(['mvp', 'rot', 'com_tex', 'tinta'].map(n => [n, g.getUniformLocation(pr, n)]));
      const vbo = d => {
        const b = g.createBuffer();
        g.bindBuffer(g.ARRAY_BUFFER, b);
        g.bufferData(g.ARRAY_BUFFER, d, g.STATIC_DRAW);
        return b;
      };
      for (const p of this.partes) {
        const q = new Float32Array(p.pos.length);
        for (let i = 0; i < q.length; i++) q[i] = (p.pos[i] - this.centro[i % 3]) * this.escala;
        p.n = q.length / 3;
        p.bpos = vbo(q);
        p.bnor = vbo(p.nor);
        p.buv = p.uv && vbo(p.uv);
        p.bcor = p.cores && vbo(p.cores);
        if (p.tex) {                   // WebGL 1 só faz mipmap e repetição com lados potência de 2
          const c = document.createElement('canvas'), lado = v => Math.min(1024, 2 ** Math.round(Math.log2(Math.max(1, v))));
          c.width = lado(p.tex.naturalWidth);
          c.height = lado(p.tex.naturalHeight);
          c.getContext('2d').drawImage(p.tex, 0, 0, c.width, c.height);
          p.gtex = g.createTexture();
          g.bindTexture(g.TEXTURE_2D, p.gtex);
          g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, c);
          g.generateMipmap(g.TEXTURE_2D);
          g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.LINEAR_MIPMAP_LINEAR);
        }
        p.pos = p.nor = p.uv = p.cores = p.tex = null;      // já estão na placa de vídeo
      }
    }

    total(a) { return Math.max(1, Math.round(a.segundos * F.FPS)); }

    quadro(i, a) {
      const {g, u} = this, giro = 2 * Math.PI * i / this.total(a), cy = Math.cos(giro), sy = Math.sin(giro);
      const inc = a.inclinacao * Math.PI / 180, cx = Math.cos(inc), sx = Math.sin(inc);
      const ry = [cy, 0, -sy, 0, 0, 1, 0, 0, sy, 0, cy, 0, 0, 0, 0, 1], rx = [1, 0, 0, 0, 0, cx, sx, 0, 0, -sx, cx, 0, 0, 0, 0, 1];
      const pe = {y: I4, z: [1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1], x: [0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]}[a.emPe];
      const r = mult(mult(rx, ry), pe), mv = r.slice(), perto = 2.5, longe = 5.5, f = 3.8;
      mv[14] = -4;                     // perspectiva suave: câmera a 4 raios do centro
      const proj = [f, 0, 0, 0, 0, f, 0, 0, 0, 0, (longe + perto) / (perto - longe), -1, 0, 0, 2 * longe * perto / (perto - longe), 0];
      g.viewport(0, 0, F.LADO, F.LADO);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
      g.uniformMatrix4fv(u.mvp, false, mult(proj, mv));
      g.uniformMatrix3fv(u.rot, false, [r[0], r[1], r[2], r[4], r[5], r[6], r[8], r[9], r[10]]);
      const atributo = (k, b, n, padrao) => {
        if (!b) { g.disableVertexAttribArray(k); g.vertexAttrib4f(k, ...padrao); return; }
        g.bindBuffer(g.ARRAY_BUFFER, b);
        g.enableVertexAttribArray(k);
        g.vertexAttribPointer(k, n, g.FLOAT, false, 0, 0);
      };
      for (const p of this.partes) {
        atributo(0, p.bpos, 3);
        atributo(1, p.bnor, 3);
        atributo(2, p.buv, 2, [0, 0, 0, 0]);
        atributo(3, p.bcor, 4, [1, 1, 1, 1]);
        g.uniform4f(u.tinta, ...(p.cor || [a.cor[0] / 255, a.cor[1] / 255, a.cor[2] / 255, 1]));
        g.uniform1i(u.com_tex, p.gtex ? 1 : 0);
        if (p.gtex) g.bindTexture(g.TEXTURE_2D, p.gtex);
        g.drawArrays(g.TRIANGLES, 0, p.n);
      }
      return this.tela;
    }

    fechar() {
      const e = this.g.getExtension('WEBGL_lose_context');
      if (e) e.loseContext();
    }
  }

  const LEITORES = {stl, obj, glb, '3mf': tresMF};
  return {tipos: Object.keys(LEITORES), abrir: async (buf, ext) => new Modelo(await LEITORES[ext](buf), ext)};
})();
