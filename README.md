# Ventilador 3D

Programas para mandar imagens, GIFs, vídeos e modelos 3D para o ventilador holográfico T40, sempre direto para ele: pelo WiFi do próprio ventilador (computador e celular) ou pelo cartão microSD (só no computador). Nada passa pela internet.

**Baixar:** [Windows, Android e iPhone](https://github.com/lucasborgestec/ventilador-3d-celular/releases/latest). Para o celular, veja [como instalar](INSTALAR%20NO%20CELULAR.md).

> Projeto independente, sem ligação com o fabricante. Feito e testado em um único aparelho: T40 de 40 cm, 112 LEDs por braço, que se identifica como `HM1` e cria uma rede WiFi `3D-…`. Outros modelos usam arquivos de outro tamanho e a imagem pode sair errada. Use por sua conta e risco.

## No computador

1. Conecte o PC no WiFi do ventilador (a rede que começa com `3D-`).
2. Abra `Ventilador3D.exe`. Ele funciona sozinho, sem instalar nada. Na primeira vez o Windows pode avisar que não conhece o programa: **Mais informações**, **Executar assim mesmo**.
3. Arraste um arquivo para a janela ou clique em **Abrir arquivo...**
4. Ajuste o que quiser olhando a prévia e clique em **Enviar para o ventilador**.

Sem WiFi: desligue o ventilador, ponha o cartão microSD dele no computador e use **Gravar no cartão SD...**. Antes de tirar o cartão, use **Ejetar** no Windows.

Aceita imagens, GIF, vídeo (até 60 segundos) e modelos 3D (STL, 3MF, OBJ, GLB, GLTF e PLY). O 3D vira uma animação dando uma volta completa.

**Fundo:** quando a imagem não cobre o círculo, escolha em **Fundo** um disco de vinil girando (galáctico ou clássico) ou uma imagem, GIF ou vídeo seu. Ele também aparece nas partes transparentes e onde **Tirar o fundo liso** apagou. O giro é acertado sozinho para a animação recomeçar sem pulo. Só no programa do computador, por enquanto.

**Repetir:** o ventilador não guarda repetição por arquivo. Com **Passar todos**, cada um toca uma vez e dá lugar ao próximo. Para um vídeo curto, GIF ou modelo 3D ficar mais tempo na tela, aumente **Repetir** antes de enviar: as voltas vão gravadas no arquivo, até 60 segundos no total. Para mudar depois, é preciso enviar de novo. Também só no programa do computador, por enquanto.

## No celular

1. No WiFi do celular, entre na rede do ventilador. Se o celular avisar que ela não tem internet, escolha continuar conectado.
2. Abra o app, escolha o arquivo, ajuste na prévia (um dedo move, dois dão zoom) e toque em **Enviar para o ventilador**.
3. Deixe o app aberto até terminar.

Aceita imagens, GIF, vídeo (até 30 segundos) e modelos 3D (STL, 3MF, OBJ e GLB). Na aba **No ventilador** dá para trocar, pausar e apagar o que está no cartão.

## Dicas

- Preto fica transparente no ventilador. Fundo branco acende tudo: use **Tirar o fundo liso**.
- Desenhos simples, grandes e com cores fortes ficam melhores. Cada braço tem só 112 LEDs.
- Modelo 3D deitado: troque **Lado de cima**.
- Tudo aparece torto: use **Correção do ventilador...** e envie de novo.
- Cada 5 segundos de animação ocupam 11,6 MB e levam uns 20 segundos para enviar.
- Vídeos com mais de 30 segundos são divididos em partes (`VIDEO_1`, `VIDEO_2`), porque arquivos longos travam o ventilador. As partes tocam em sequência com **Passar todos**, junto com tudo o que estiver no cartão.
- O nome do arquivo no ventilador tem no máximo 8 letras: com nome comprido ele trava. O programa já corta sozinho.
- Não deixe o ventilador sem nenhum arquivo: vazio, ele recusa envios até ser desligado da tomada e ligado de novo. Envie os vídeos novos antes de apagar os antigos.
- Tela apagada, mas o programa diz que está tocando: vimos isso duas vezes, sempre depois de apagar ou substituir arquivos no ventilador (a causa ainda não está provada). Resolveu formatar o cartão, religar da tomada e enviar tudo de novo. Formatar apaga tudo, então guarde os originais. Na dúvida, prefira só acrescentar vídeos.
- Enviar pelo programa não apaga os outros arquivos do cartão.
- Cancelar demora um pouco: o programa precisa completar o arquivo, senão o ventilador trava e recusa envios.
- Se o WiFi cair ou o programa fechar no meio de um envio, o próximo envio destrava o ventilador sozinho (leva uns 20 segundos a mais, ou perto de 1 minuto se faltava um vídeo grande).

## Formato do arquivo (para manutenção)

Está descrito em `ventilador.py`. Foi medido em vídeo neste aparelho: cabeçalho de 579 bytes, quadros de 115.000 bytes e 100.000 zeros no fim. O programa calcula a duração com 20 quadros por segundo (`FPS`).

**Nunca envie o comando 88 ao ventilador: ele formata o cartão.** O programa não usa esse comando.

Preparar: `python -m venv .venv` e `.venv\Scripts\pip install -r requirements.txt pyinstaller`

Testes sem o ventilador: `.venv\Scripts\python testes.py`

Gerar o `.exe` de novo: `.venv\Scripts\python -m PyInstaller --noconfirm Ventilador3D.spec`

App do celular: a pasta `celular/www` é o app inteiro, igual no Android e no iPhone. `celular/android` e `celular/ios` são cascas pequenas que só abrem essa página e fazem a conexão com o ventilador. `python celular/testar.py` abre o mesmo app no navegador do computador (http://localhost:8765). Os instaladores são compilados por `.github/workflows/celular.yml`.

## Agradecimentos

Os comandos de rede foram entendidos com a ajuda de projetos sobre ventiladores parecidos: [HoloFan](https://github.com/192-164-1-1/HoloFan) e [z3-led-fan](https://github.com/Just-Bax/z3-led-fan).

O `.exe` inclui PySide6/Qt (LGPL), OpenCV, NumPy, SciPy, Pillow, ModernGL, trimesh, NetworkX e lxml, cada um com a sua licença.
