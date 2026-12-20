# .venv\\Scripts\\python -m PyInstaller --noconfirm Ventilador3D.spec   ->  dist\\Ventilador3D.exe
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

a = Analysis(
    ["app.py"],
    datas=[("icone.ico", "."), ("fundos", "fundos")] + collect_data_files("trimesh"),
    hiddenimports=["glcontext"] + collect_submodules("trimesh.exchange"),
    excludes=["tkinter", "matplotlib", "pandas", "IPython", "pytest", "torch", "PySide6.QtWebEngineCore",
              "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtPdf", "PySide6.QtNetwork",
              "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtMultimedia"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="Ventilador3D", console=False, icon="icone.ico", upx=False)
