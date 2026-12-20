# Instalar no celular

Baixe os instaladores em [versões](https://github.com/lucasborgestec/ventilador-3d-celular/releases/latest).

## Android (8 ou mais novo)

1. Baixe `Ventilador3D.apk` pelo próprio celular, ou mande do computador para ele.
2. Toque no arquivo. O Android vai pedir para permitir instalar aplicativos dessa origem: permita e volte.
3. Toque em **Instalar**. Se o Play Protect avisar que não conhece o app, escolha **Instalar assim mesmo**.

## iPhone (iOS 15 ou mais novo)

A Apple só deixa instalar apps fora da App Store se forem assinados com um Apple ID. Pelo computador:

1. Baixe o Sideloadly no site oficial dele, sideloadly.io, e instale. Se ele pedir, instale também o iTunes do site da Apple.
2. Ligue o iPhone no computador pelo cabo e toque em **Confiar** no iPhone.
3. No Sideloadly, arraste `Ventilador3D.ipa`, escolha o iPhone, digite seu Apple ID e clique em **Start**. Quem preferir pode criar um Apple ID só para isso.
4. No iPhone, em **Ajustes > Privacidade e Segurança > Modo de Desenvolvedor**, ative. Ele vai reiniciar.
5. Em **Ajustes > Geral > VPN e Gerenciamento de Dispositivo**, toque no seu Apple ID e em **Confiar**.
6. Abra o app. Quando ele pedir para encontrar dispositivos na **rede local**, permita. Sem isso ele não acha o ventilador.

Com Apple ID gratuito o app para de abrir depois de 7 dias: repita o passo 3 para renovar. Com a conta de desenvolvedor da Apple (US$ 99 por ano) ele dura 1 ano.

## Usar

1. No WiFi do celular, entre na rede do ventilador (`3D-…`). Se o celular avisar que não há internet, escolha continuar conectado.
2. Abra o app, escolha o arquivo, ajuste e toque em **Enviar para o ventilador**.
3. Deixe o app aberto na tela até terminar.

## Compilar

Cada mudança em `celular/` compila os dois apps no GitHub, em **Actions**. Para compilar em uma cópia do projeto, crie a sua chave de assinatura (PKCS12, com o nome `ventilador`) e guarde nos segredos `CHAVE` (arquivo em base64) e `CHAVE_SENHA`.
