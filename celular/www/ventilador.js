// Conversa com o ventilador. Espelho da parte de rede de ventilador.py.
// O código 88 formata o cartão de memória e, de propósito, não existe aqui.
'use strict';
const V = (() => {
  const CONTROLE = 5233, ENVIO = 5499, FIM = 'a4a8c2e3', BLOCO = 1440;
  const cod = {PROXIMO: '32', ANTERIOR: '33', PAUSAR: '34', TOCAR: '35', TODOS: '36', UM: '37'};
  const tempo = {pedido: 8000, dados: 15000, pausa: 1500};
  const TRAVADO = 'O ventilador travou e não aceita arquivo novo. Desligue da tomada, espere 10 segundos, ligue, ' +
    'reconecte no WiFi dele e envie de novo.';
  const FORA = 'Não encontrei o ventilador. Ele está ligado e o celular está no WiFi dele (3D-…)?';
  const CAIU = 'A conexão com o ventilador caiu.';
  class Erro extends Error {}
  const dormir = ms => new Promise(r => setTimeout(r, ms));
  const latin = s => Uint8Array.from(s, c => c.charCodeAt(0));
  function base64(u8) {
    let s = '';
    for (let i = 0; i < u8.length; i += 8192) s += String.fromCharCode.apply(null, u8.subarray(i, i + 8192));
    return btoa(s);
  }

  // uma conversa por vez: o ventilador não atende duas
  let fila = Promise.resolve(), ocupadas = 0;
  function naVez(f) {
    ocupadas++;
    const p = fila.then(f);
    fila = p.catch(() => {}).then(() => { ocupadas--; });
    return p;
  }

  class Canal {
    static async abrir(porta) {
      const c = new Canal();
      try { c.id = await ponte('conectar', {porta}); } catch (e) { throw new Erro(FORA); }
      return c;
    }
    async mandar(d) {
      try {
        await ponte('enviar', {id: this.id, dados: base64(typeof d === 'string' ? latin(d) : d)});
      } catch (e) { throw new Erro(CAIU); }
    }
    async receber(ms) {                // '' = nada chegou nesse tempo
      try {
        return atob(await ponte('receber', {id: this.id, ms: Math.max(1, Math.round(ms))}));
      } catch (e) { throw new Erro(CAIU); }
    }
    async confirmar(prefixo, ms, falha) {
      const limite = Date.now() + ms;
      let buf = '';
      while (Date.now() < limite) {
        buf += await this.receber(limite - Date.now());
        const i = buf.indexOf(prefixo);
        if (i >= 0 && buf.indexOf(FIM, i) >= 0) return;
      }
      throw new Erro(falha);
    }
    fechar() { return ponte('fechar', {id: this.id}).catch(() => {}); }
  }
  async function com(porta, f) {
    const c = await Canal.abrir(porta);
    try { return await f(c); } finally { await c.fechar(); }
  }

  function interpretar(bruto) {
    const ini = bruto.lastIndexOf('c30c38');
    if (ini < 0) return null;
    const m = /^c30c38...([^]*)(\d\d)(H..)([01])a4a8c2e3/.exec(bruto.slice(ini));
    if (!m) return null;
    const lista = m[1], nome = s => new TextDecoder('gbk').decode(latin(s));
    let arquivos = [], p = 0, ok = true;
    while (p < lista.length) {
      const cab = lista.slice(p, p + 4), n = +cab.slice(0, 2);
      if (!/^\d{4}$/.test(cab) || n < 2 || p + 2 + n > lista.length) { ok = false; break; }
      const s = nome(lista.slice(p + 4, p + 2 + n));
      if (s !== 'no file!') arquivos.push({i: +cab.slice(2), nome: s});
      p += 2 + n;
    }
    if (!ok) {
      arquivos = [...lista.matchAll(/\d\d(\d\d)([^]+?\.bin)/gi)].map(x => ({i: +x[1], nome: nome(x[2])}));
      if (!arquivos.length && lista) return null;
    }
    return {arquivos, atual: +m[2], tocando: m[4] === '1', modelo: m[3]};
  }

  function comando(codigo, indice) {
    return com(CONTROLE, async c => {
      if (codigo) {
        await c.mandar('c31c' + codigo + (indice === undefined ? 'abc' : 'abe' + String(indice).padStart(2, '0')) + FIM);
        await dormir(1000);
      }
      for (let k = 0; k < 4; k++) {
        await c.mandar('c31c38abc' + FIM);
        const limite = Date.now() + 2000;
        let buf = '';
        while (Date.now() < limite) {
          buf += await c.receber(200);
          const e = interpretar(buf);
          if (e) return e;
        }
      }
      throw new Erro('O ventilador não respondeu a lista de arquivos.');
    });
  }
  const estado = () => comando();
  const achar = (e, nome) => e.arquivos.find(a => a.nome.toLowerCase() === nome.toLowerCase());

  async function tocar(nome) {
    const a = achar(await estado(), nome);
    if (!a) throw new Erro(nome + ' não está no ventilador.');
    for (let k = 0; k < 3; k++) {      // logo depois de um envio ele às vezes ignora o pedido
      if ((await comando('40', a.i)).atual === a.i) break;
    }
    return comando(cod.UM);
  }
  async function apagar(nome) {        // os índices mudam depois de cada exclusão: a lista é sempre relida
    const a = achar(await estado(), nome);
    if (!a) return estado();
    await comando('39', a.i);
    await dormir(3000);
    const e = await estado();
    if (achar(e, nome)) throw new Erro('O ventilador não apagou ' + nome + '.');
    return e;
  }

  // ---- envio. Um envio abandonado trava o ventilador até receber o número exato de blocos que faltam.
  const PEND = 'envio_pendente';
  const anotar = p => { try { localStorage.setItem(PEND, JSON.stringify(p)); } catch (e) { /* só perde o reparo */ } };
  const esquecer = () => localStorage.removeItem(PEND);
  function pendente() {
    try {
      const p = JSON.parse(localStorage.getItem(PEND));
      return p && typeof p.nome === 'string' && p.blocos > 0 && p.mandados >= 0 ? p : null;
    } catch (e) { return null; }
  }
  const INI = latin('d31d88JMP'), RABO = latin('000' + FIM);
  function lote(dados, de, ate) {      // blocos prontos para mandar (zeros se dados for null)
    const s = new Uint8Array((ate - de) * 1460);
    for (let k = de, o = 0; k < ate; k++, o += 1460) {
      s.set(INI, o);
      if (dados) s.set(dados.subarray(k * BLOCO, (k + 1) * BLOCO), o + 9);
      s.set(RABO, o + 1449);
    }
    return s;
  }
  const mb = b => (b * BLOCO / 1e6).toFixed(1).replace('.', ',');

  async function mandarBlocos(c, dados, p, progresso, cancelar) {
    while (p.mandados < p.blocos) {
      if (cancelar && cancelar()) throw new Erro('Envio cancelado.');
      const de = p.mandados;
      p.mandados = Math.min(de + 20, p.blocos);
      anotar(p);                       // antes de mandar: numa queda, sabe-se o máximo que pode ter chegado
      await c.mandar(lote(dados, de, p.mandados));
      await c.confirmar('d30d88', tempo.dados,
        `O ventilador parou de responder depois de ${mb(p.mandados)} de ${mb(p.blocos)} MB.`);
      if (progresso) progresso(p.mandados, p.blocos);
    }
    await c.mandar('d31d88DEF' + FIM);
    await dormir(500);
  }

  async function pedir(c, nome, blocos) {
    const t = blocos * BLOCO, b = String.fromCharCode(t >>> 24 & 255, t >>> 16 & 255, t >>> 8 & 255, t & 255);
    await c.mandar('d31d66DF' + String.fromCharCode(nome.length + 0x3D) + b + nome + FIM);
    await c.confirmar('d30d66', tempo.pedido, TRAVADO);
  }

  async function destravar(velho, nome, blocos, encerrando) {
    if (velho.mandados < velho.blocos) {
      await com(ENVIO, async c => {    // completa contando que tudo que foi mandado chegou
        while (velho.blocos - velho.mandados >= 20) {
          velho.mandados += 20;
          anotar(velho);
          await c.mandar(lote(null, 0, 20));
          await c.confirmar('d30d88', tempo.dados, TRAVADO);
          if (encerrando) encerrando(velho.mandados, velho.blocos);
        }
        const resto = velho.blocos - velho.mandados;
        velho.mandados = velho.blocos;
        anotar(velho);
        if (resto) await c.mandar(lote(null, 0, resto));
        await dormir(500);
      });
    }
    for (let k = 0; k < 4; k++) {      // se algum bloco se perdeu, falta um pouco: um de cada vez e tenta de novo
      await dormir(tempo.pausa);
      const c = await Canal.abrir(ENVIO);
      try { await pedir(c, nome, blocos); return c; } catch (e) { await c.fechar(); }
      await com(ENVIO, async d => {
        for (let j = 0; j < 20; j++) {
          await d.mandar(lote(null, 0, 1));
          try { await d.confirmar('d30d88', Math.min(600, tempo.dados), ''); break; } catch (e) { /* ainda falta */ }
        }
      });
    }
    throw new Erro(TRAVADO);
  }

  async function enviar(dados, nome, {progresso, cancelar, encerrando} = {}) {
    const p = {nome, blocos: Math.ceil(dados.length / BLOCO), mandados: 0};
    let velho = null, c = await Canal.abrir(ENVIO);
    try {
      try { await pedir(c, nome, p.blocos); } catch (e) {
        velho = pendente();
        if (!velho) throw e;
        await c.fechar();
        c = await destravar(velho, nome, p.blocos, encerrando);
      }
      try { await mandarBlocos(c, dados, p, progresso, cancelar); } catch (e) {
        if (cancelar && cancelar()) {  // cancelar completa o arquivo com zeros; quem chama apaga
          await mandarBlocos(c, null, p, encerrando);
          esquecer();
        }
        throw e;
      }
      esquecer();
    } finally { await c.fechar(); }
    if (velho && velho.nome.toLowerCase() !== nome.toLowerCase()) {
      try { await dormir(tempo.pausa); await apagar(velho.nome); } catch (e) { /* fica o pedaço no cartão */ }
    }
  }

  // envio completo: substitui se preciso, confere a lista e mostra
  async function publicar(dados, nome, op) {
    if (achar(await estado(), nome)) await apagar(nome);
    try { await enviar(dados, nome, op); } catch (e) {
      try { await dormir(2000); await apagar(nome); } catch (e2) { /* o próximo envio resolve */ }
      throw e;
    }
    await dormir(1500);
    if (!achar(await estado(), nome)) throw new Erro('O envio terminou, mas o arquivo não apareceu na lista.');
    return tocar(nome);
  }

  // Com nome comprido o ventilador aceita o pedido, não confirma nenhum bloco e trava até ser desligado.
  function nomeSeguro(t) {
    t = t.replace(/^.*[\\/]/, '').replace(/\.[^.]*$/, '').normalize('NFKD').replace(/[^\x00-\x7f]/g, '');
    return (t.replace(/[^A-Za-z0-9]+/g, '_').replace(/^_+/, '').slice(0, 8).replace(/_+$/, '') || 'ARQUIVO') + '.bin';
  }
  return {
    Erro, cod, tempo, interpretar, achar, nomeSeguro, pendente, anotar, dormir, ocupado: () => ocupadas > 0,
    estado: () => naVez(estado), comando: c => naVez(() => comando(c)), tocar: n => naVez(() => tocar(n)),
    apagar: n => naVez(() => apagar(n)), enviar: (...a) => naVez(() => enviar(...a)),
    publicar: (...a) => naVez(() => publicar(...a)),
  };
})();
