# espera o ventilador de mentira receber o arquivo; depois dá tempo de o app pedir para mostrá-lo
for _ in $(seq 90); do [ -f saida/recebido.bin ] && grep -q "c31c37" saida/falso.log && break; sleep 2; done
sleep 4
