'use strict';
const $ = id => document.getElementById(id);
const DESLIZANTES = {zoom: 100, girar: 1, brilho: 100, saturacao: 100, tolerancia: 1, inclinacao: 1};     // divisor de cada um
let fonte = null, aj = M.ajustesPadrao(), est = null, ocupado = false, cancelado = false, i = 0;
let cfg = {girar: 0, espelhar: false};
try { cfg = {...cfg, ...JSON.parse(localStorage.getItem('correcao') || '{}')}; } catch (e) { /* usa o padrão */ }
const comp = new M.Compositor(), tela = $('previa').getContext('2d');

// ---------------------------------------------------------------- avisos
function dizer(texto, tipo = '') { $('aviso').textContent = texto; $('aviso').className = tipo; }
function perguntar(texto) {
  const d = $('pergunta');
  d.querySelector('p').textContent = texto;
  d.returnValue = 'nao';
  d.showModal();
  return new Promise(ok => {
    d.onclick = e => { if (e.target.value) d.close(e.target.value); };
    d.onclose = () => ok(d.returnValue === 'sim');
  });
}
function ocupar(sim, podeCancelar = false) {
  ocupado = sim;
  cancelado = false;
  $('barra').hidden = !sim;
  $('barra').removeAttribute('value');
  $('cancelar').hidden = !(sim && podeCancelar);
  $('cancelar').disabled = false;
  ponte('acordado', {sim}).catch(() => {});
  atualizar();
}
function progresso(etapa) {
  return (n, total) => {
    $('barra').max = total;
    $('barra').value = n;
    dizer(`${etapa}… ${Math.floor(100 * n / total)}%`);
  };
}

// ---------------------------------------------------------------- tela
function atualizar() {
  const tipo = fonte && fonte.tipo;
  $('vazio').hidden = !!fonte;
  $('dica').hidden = $('trocar').hidden = $('ajustes').hidden = !fonte;
  $('trocar').disabled = $('vazio').disabled = ocupado;
  for (const e of document.querySelectorAll('[data-para]')) {
    const p = e.dataset.para;
    e.hidden = !(p === 'fundo' ? aj.tirarFundo && tipo !== 'modelo' : p === 'cor' ? tipo === 'modelo' && fonte.semCor : p.split(' ').includes(tipo));
  }
  for (const e of $('ajustes').querySelectorAll('input, select, button')) e.disabled = ocupado;
  $('enviar').hidden = !fonte || ocupado || $('criar').hidden;
  $('envio').hidden = !fonte && !ocupado && !$('aviso').textContent;
  if (fonte) {
    const seg = tipo === 'imagem' ? aj.segundos : fonte.total(aj) / F.FPS, mb = F.tamanho(seg * F.FPS) / 1e6;
    $('resumo').textContent = `${seg.toFixed(1)} s de animação, ${mb.toFixed(1)} MB, envio de uns ${Math.max(3, Math.round(mb * 1.6))} s.`.replace(/\./g, ',').replace(/,$/, '.');
  }
  const livre = est && !ocupado;
  for (const b of $('aparelho').querySelectorAll('.fila button')) b.disabled = !(livre && est.arquivos.length);
  for (const b of $('lista').querySelectorAll('button')) b.disabled = !livre;
}
function mostrarEstado(e) {
  est = e;
  $('conexao').textContent = e ? 'Conectado' : 'Sem conexão';
  $('conexao').classList.toggle('ligado', !!e);
  const n = e ? e.arquivos.length : 0;
  $('situacao').textContent = !e ? 'Abra o WiFi do celular e entre na rede do ventilador (3D-…). Se o celular avisar que ela não tem internet, escolha continuar conectado.'
    : n ? `${n} arquivo${n > 1 ? 's' : ''} no cartão.` : 'Nenhum arquivo no cartão ainda.';
  $('lista').replaceChildren(...(e ? e.arquivos : []).map(a => {
    const li = document.createElement('li'), s = document.createElement('span');
    s.textContent = a.nome;
    li.classList.toggle('atual', a.i === e.atual);
    const b = (t, f) => { const x = document.createElement('button'); x.textContent = t; x.onclick = f; return x; };
    li.append(s, b('Mostrar', () => fazer(() => V.tocar(a.nome))), b('Apagar', async () => {
      if (await perguntar(`Apagar ${a.nome} do cartão do ventilador? Não dá para desfazer.`)) fazer(() => V.apagar(a.nome), 'Apagando…');
    }));
    return li;
  }));
  $('pausa').textContent = e && !e.tocando ? 'Continuar' : 'Pausar';
  atualizar();
}

// ---------------------------------------------------------------- ventilador
async function consultar() {
  if (ocupado || V.ocupado() || document.hidden) return;
  try { mostrarEstado(await V.estado()); } catch (e) { mostrarEstado(null); }
}
async function fazer(f, texto = 'Falando com o ventilador…') {
  if (ocupado) return;
  ocupar(true);
  dizer(texto);
  try { mostrarEstado(await f()); dizer(''); } catch (e) { dizer(e.message, 'erro'); }
  ocupar(false);
}
async function enviar() {
  if (ocupado || !fonte) return;
  const nome = V.nomeSeguro($('nome').value + '.x');
  $('nome').value = nome.slice(0, -4);
  ocupar(true, true);
  dizer('Procurando o ventilador…');
  try {
    const e = await V.estado();
    mostrarEstado(e);
    if (V.achar(e, nome) && !await perguntar(`Já existe ${nome} no ventilador. Substituir?`)) { dizer(''); ocupar(false); return; }
    if (fonte.parar) await fonte.parar();
    const dados = await M.converter(fonte, {...aj}, cfg, progresso('Convertendo'), () => cancelado);
    if (!dados) throw new V.Erro('Envio cancelado.');
    mostrarEstado(await V.publicar(dados, nome, {
      progresso: progresso('Enviando'), cancelar: () => cancelado, encerrando: progresso('Encerrando o envio interrompido'),
    }));
    dizer(`${nome} enviado e na tela do ventilador.`, 'ok');
  } catch (e) { dizer(e.message, 'erro'); }
  ocupar(false);
  consultar();
}

// ---------------------------------------------------------------- abrir e ajustar
async function abrir(arquivo) {
  if (ocupado) return;
  ocupar(true);
  dizer('Abrindo…');
  try {
    const nova = await M.abrir(arquivo);
    if (fonte) fonte.fechar();
    fonte = nova;
    i = 0;
    aj = M.ajustesPadrao();
    if (fonte.tipo === 'modelo') aj.emPe = fonte.emPe;
    if (fonte.tipo === 'video') aj.segundos = Math.max(0.5, Math.floor(Math.min(fonte.duracao, 15) * 10) / 10);
    $('nome').value = V.nomeSeguro(arquivo.name).slice(0, -4);
    mostrarAjustes();
    dizer('');
  } catch (e) { dizer(e.message, 'erro'); }
  ocupar(false);
}
function mostrarAjustes() {
  for (const k in DESLIZANTES) $(k).value = Math.round(aj[k] * DESLIZANTES[k]);
  for (const k of ['encaixe', 'emPe', 'inicio', 'segundos']) $(k).value = aj[k];
  $('tirarFundo').checked = aj.tirarFundo;
  $('cor').value = '#' + aj.cor.map(x => x.toString(16).padStart(2, '0')).join('');
  atualizar();
}
function lerAjustes() {
  for (const k in DESLIZANTES) aj[k] = $(k).value / DESLIZANTES[k];
  aj.encaixe = $('encaixe').value;
  aj.emPe = $('emPe').value;
  aj.tirarFundo = $('tirarFundo').checked;
  aj.cor = [1, 3, 5].map(k => parseInt($('cor').value.slice(k, k + 2), 16));
  const dur = fonte && fonte.tipo === 'video' ? fonte.duracao : 1e9, num = k => { const v = parseFloat($(k).value); return Number.isFinite(v) ? v : aj[k]; };
  aj.inicio = Math.max(0, Math.min(num('inicio'), dur - 0.1));
  aj.segundos = Math.max(0.5, Math.min(num('segundos'), M.MAX));
  atualizar();
}
$('ajustes').addEventListener('input', lerAjustes);
$('ajustes').addEventListener('change', e => { lerAjustes(); if (e.target.type === 'number') $(e.target.id).value = aj[e.target.id]; });
$('zerar').onclick = () => {
  const {segundos, inicio} = aj;
  aj = {...M.ajustesPadrao(), segundos, inicio, emPe: fonte.emPe || 'y'};
  mostrarAjustes();
};

// um dedo move, dois dedos dão zoom
const dedos = new Map(), distancia = () => { const [a, b] = [...dedos.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
const previa = $('previa'), limite = v => Math.max(-1, Math.min(1, v));
previa.onpointerdown = e => { previa.setPointerCapture(e.pointerId); dedos.set(e.pointerId, {x: e.clientX, y: e.clientY}); };
previa.onpointerup = previa.onpointercancel = e => dedos.delete(e.pointerId);
previa.onpointermove = e => {
  const d = dedos.get(e.pointerId);
  if (!d || !fonte || ocupado) return;
  const antes = dedos.size === 2 ? distancia() : 0, lado = previa.clientWidth;
  if (dedos.size === 1) { aj.dx = limite(aj.dx + (e.clientX - d.x) / lado); aj.dy = limite(aj.dy + (e.clientY - d.y) / lado); }
  d.x = e.clientX;
  d.y = e.clientY;
  if (antes > 0) { aj.zoom = Math.max(0.1, Math.min(5, aj.zoom * distancia() / antes)); $('zoom').value = Math.round(aj.zoom * 100); }
};

setInterval(() => {
  if (!fonte || ocupado || document.hidden || $('criar').hidden) return;
  try {
    if (fonte.previa) fonte.previa(aj);
    i = (i + 1) % fonte.total(aj);
    tela.putImageData(comp.compor(fonte, fonte.quadro(i, aj), aj), 0, 0);
  } catch (e) { dizer('Não consegui mostrar este arquivo: ' + e.message, 'erro'); }
}, 1000 / F.FPS);

// ---------------------------------------------------------------- botões
$('vazio').onclick = $('trocar').onclick = () => $('arquivo').click();
$('arquivo').onchange = e => { const f = e.target.files[0]; e.target.value = ''; if (f) abrir(f); };
$('enviar').onclick = enviar;
$('cancelar').onclick = () => { cancelado = true; $('cancelar').disabled = true; };
$('conexao').onclick = consultar;
$('pausa').onclick = () => fazer(() => V.comando(est.tocando ? V.cod.PAUSAR : V.cod.TOCAR));
for (const b of document.querySelectorAll('[data-cod]')) b.onclick = () => fazer(() => V.comando(V.cod[b.dataset.cod]));
for (const b of document.querySelectorAll('[data-aba]')) {
  b.onclick = () => {
    for (const x of document.querySelectorAll('[data-aba]')) { x.classList.toggle('ativa', x === b); $(x.dataset.aba).hidden = x !== b; }
    if (fonte && fonte.parar && $('criar').hidden) fonte.parar();
    atualizar();
    consultar();
  };
}
$('cgirar').value = cfg.girar;
$('cespelhar').checked = cfg.espelhar;
$('cgirar').onchange = $('cespelhar').onchange = () => {
  cfg = {girar: Math.max(-180, Math.min(180, parseFloat($('cgirar').value) || 0)), espelhar: $('cespelhar').checked};
  $('cgirar').value = cfg.girar;
  localStorage.setItem('correcao', JSON.stringify(cfg));
};
document.addEventListener('visibilitychange', consultar);
atualizar();
consultar();
setInterval(consultar, 10000);
