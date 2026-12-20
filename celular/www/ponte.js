// Fala com a parte nativa, que só faz duas coisas: conexão TCP com o ventilador e manter a tela acesa.
// ponte('conectar', {porta}) -> id; 'enviar' {id, dados}; 'receber' {id, ms} -> base64 ('' = nada); 'fechar' {id}; 'acordado' {sim}
'use strict';
const ponte = (() => {
  const esperando = new Map();
  let n = 0;
  window.respostaPonte = (id, ok, valor) => {
    const p = esperando.get(id);
    if (!p) return;
    esperando.delete(id);
    ok ? p[0](valor) : p[1](new Error(valor));
  };
  const ios = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.ponte;
  if (ios || window.Nativo) {
    return (metodo, args) => new Promise((ok, falha) => {
      const id = ++n;
      esperando.set(id, [ok, falha]);
      const pedido = {...args, metodo, pedido: id};
      if (ios) ios.postMessage(pedido); else window.Nativo.pedir(JSON.stringify(pedido));
    });
  }
  // no computador, só para testar: celular/testar.py faz o papel da parte nativa
  return async (metodo, args) => {
    const r = await (await fetch('ponte', {method: 'POST', body: JSON.stringify({...args, metodo})})).json();
    if (r.erro) throw new Error(r.erro);
    return r.valor;
  };
})();
