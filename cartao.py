"""Grava o .bin direto no cartão microSD do ventilador, colocado no leitor do computador (Windows)."""
import ctypes
import os
import shutil
import string

REMOVIVEL = 2


def cartoes():
    """Unidades removíveis com mídia dentro: [(raiz, rótulo, bytes livres)]."""
    k, achados = ctypes.windll.kernel32, []
    antes = k.SetErrorMode(1)               # leitor vazio não deve abrir janela pedindo um disco
    try:
        mascara = k.GetLogicalDrives()
        for i, letra in enumerate(string.ascii_uppercase):
            raiz = f"{letra}:\\"
            if not mascara >> i & 1 or k.GetDriveTypeW(raiz) != REMOVIVEL:
                continue
            rotulo = ctypes.create_unicode_buffer(261)
            if not k.GetVolumeInformationW(raiz, rotulo, 261, None, None, None, None, 0):
                continue
            achados.append((raiz, rotulo.value, shutil.disk_usage(raiz).free))
    finally:
        k.SetErrorMode(antes)
    return achados


def pasta(raiz):
    """Pasta do cartão onde já estão os arquivos do ventilador (a com mais .bin) ou, sem nenhum, a raiz."""
    quantos = {raiz: 0}
    for e in [None, *os.scandir(raiz)]:
        if e is not None and (not e.is_dir() or e.name.startswith((".", "$", "System Volume"))):
            continue
        p = raiz if e is None else e.path
        try:
            quantos[p] = sum(n.lower().endswith(".bin") for n in os.listdir(p))
        except OSError:
            pass
    return max(quantos, key=quantos.get)


def existente(raiz, nome):
    """Nome como está no cartão, se já houver um arquivo igual (sem diferenciar maiúsculas)."""
    return next((n for n in os.listdir(raiz) if n.lower() == nome.lower()), None)


def gravar(dados, raiz, nome, progresso=None, cancelar=None):
    """Grava na pasta indicada. Só troca o arquivo antigo depois que o novo está inteiro. False se cancelar."""
    destino, parcial = os.path.join(raiz, nome), os.path.join(raiz, nome[:-4] + ".tmp")
    if shutil.disk_usage(raiz).free < len(dados):
        raise ValueError(f"Não cabe no cartão: o arquivo tem {len(dados) / 1e6:.0f} MB.")
    passo = 1 << 20
    try:
        with open(parcial, "wb") as f:
            for i in range(0, len(dados), passo):
                if cancelar and cancelar():
                    return False
                f.write(dados[i:i + passo])
                f.flush()
                os.fsync(f.fileno())        # progresso de verdade, e nada fica só na memória do Windows
                if progresso:
                    progresso(min(i + passo, len(dados)), len(dados))
        os.replace(parcial, destino)
        return True
    except OSError as e:
        raise ValueError(f"Não consegui gravar no cartão ({e.strerror or e}). Veja se ele não está travado "
                         "contra gravação.") from e
    finally:
        try:
            os.remove(parcial)
        except OSError:
            pass
