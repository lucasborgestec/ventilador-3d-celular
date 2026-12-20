set -x
adb install -r celular/android/app/build/outputs/apk/debug/app-debug.apk
adb logcat -c
adb shell am start -W -n br.ventilador3d/.Principal
. celular/teste/esperar.sh
adb exec-out screencap -p > saida/tela.png
adb logcat -d | grep -E "AndroidRuntime|chromium|ventilador3d" | tail -80 > saida/celular.log
test -f saida/recebido.bin
