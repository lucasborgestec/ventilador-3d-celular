
// ---- só na compilação de teste: abre um modelo 3D e envia, como a pessoa faria
(async () => {
  try {
    const v = [], f = [[1, 2, 4, 3], [5, 7, 8, 6], [1, 5, 6, 2], [3, 4, 8, 7], [1, 3, 7, 5], [2, 6, 8, 4]];
    for (const x of [-1, 1]) for (const y of [-1, 1]) for (const z of [-1, 1]) v.push(`v ${x} ${y} ${z}`);
    await V.dormir(3000);
    await abrir(new File([v.join('\n') + '\n' + f.map(q => 'f ' + q.join(' ')).join('\n')], 'cubo.obj'));
    if (!fonte) throw new Error('modelo não abriu');
    aj.segundos = 1;
    mostrarAjustes();
    await V.dormir(1000);
    await enviar();
  } catch (e) { dizer('TESTE FALHOU: ' + e.message, 'erro'); }
})();
