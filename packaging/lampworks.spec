# -*- mode: python -*-
# Empacota o LampWorks com o PyInstaller: dois executáveis na mesma pasta.
#   LampWorks       -> abre o app no navegador (sem terminal no Windows/macOS)
#   lampworks-cli   -> comandos de terminal e servidor MCP
# Uso: LAMPWORKS_FFMPEG_EMBUTIR=/pasta/com/o/ffmpeg pyinstaller packaging/lampworks.spec
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

RAIZ = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, RAIZ)
from lampworks import __version__ as VERSAO  # noqa: E402
ICONES = os.path.join(RAIZ, "packaging", "icones")
WINDOWS = sys.platform.startswith("win")
MAC = sys.platform == "darwin"

datas = collect_data_files("lampworks", excludes=["**/__pycache__/**"])
datas += [(os.path.join(RAIZ, "skills"), "skills")]
# o Blender executa este arquivo direto do disco (motor 3D), então ele vai como arquivo, não só compilado
datas += [(os.path.join(RAIZ, "lampworks", "producao", "blender_cena.py"), os.path.join("lampworks", "producao"))]
# programas e modelos embutidos (Node.js, HyperFrames+GSAP, Chrome headless, Whisper, voz Piper, U²-Net):
# gerados por packaging/baixar_dependencias.py. Sem eles o app ainda abre, mas baixa/pede na primeira vez.
VENDOR = os.path.join(RAIZ, "packaging", "vendor")
if os.path.isdir(VENDOR):
    # No macOS o PyInstaller reescreve pastas dentro do .app (troca "." por "__dot__" e separa arquivos), o que
    # quebra o Chrome. Lá o vendor é copiado intacto depois (ditto → Contents/Resources/vendor; ver desktop.yml).
    if sys.platform != "darwin":
        datas += [(VENDOR, "vendor")]
elif os.environ.get("LAMPWORKS_EXIGIR_VENDOR"):
    raise SystemExit("packaging/vendor não existe: rode packaging/baixar_dependencias.py antes")
for pacote in ("faster_whisper", "piper_tts", "certifi", "rapidocr_onnxruntime"):
    datas += collect_data_files(pacote)
for dist in ("mcp", "edge-tts", "google-auth-oauthlib", "APScheduler", "uvicorn", "fastapi",
             "sqlmodel", "pydantic", "typer", "keyring", "httpx", "faster-whisper", "piper-tts", "lampworks"):
    try:
        datas += copy_metadata(dist)
    except Exception:
        pass

binaries = []
pasta_ffmpeg = os.environ.get("LAMPWORKS_FFMPEG_EMBUTIR")
if pasta_ffmpeg:
    # ffmpeg e ffprobe (o HyperFrames usa o ffprobe para ler as mídias do projeto)
    for nome in ("ffmpeg", "ffprobe"):
        arq = os.path.join(pasta_ffmpeg, nome + (".exe" if WINDOWS else ""))
        if not os.path.exists(arq):
            raise SystemExit(f"FFmpeg não encontrado: {arq}")
        binaries.append((arq, "ffmpeg"))

hidden = (collect_submodules("lampworks") + collect_submodules("uvicorn") + collect_submodules("keyring.backends")
          + collect_submodules("apscheduler") + ["edge_tts", "piper_tts", "faster_whisper", "resvg_py", "numpy",
                                                  "rapidocr_onnxruntime", "cv2", "onnxruntime"])
# OpenCV vai junto (OCR de texto na tela e recorte); o PySceneDetect não (os cortes saem do FFmpeg/numpy).
excluir = ["tkinter", "matplotlib", "pytest", "IPython", "notebook", "torch", "tensorflow", "scenedetect"]


def analise(script):
    return Analysis([os.path.join(RAIZ, "packaging", script)], pathex=[RAIZ], binaries=binaries, datas=datas,
                    hiddenimports=hidden, excludes=excluir, noarchive=False)


a_janela = analise("entrada_janela.py")
a_cli = analise("entrada_cli.py")

exe_janela = EXE(PYZ(a_janela.pure), a_janela.scripts, [], exclude_binaries=True, name="LampWorks",
                 console=not (WINDOWS or MAC), icon=os.path.join(ICONES, "lampworks.ico" if WINDOWS else "lampworks.icns"),
                 upx=False)
exe_cli = EXE(PYZ(a_cli.pure), a_cli.scripts, [], exclude_binaries=True, name="lampworks-cli", console=True,
              icon=os.path.join(ICONES, "lampworks.ico") if WINDOWS else None, upx=False)

coll = COLLECT(exe_janela, a_janela.binaries, a_janela.datas, exe_cli, a_cli.binaries, a_cli.datas,
               name="LampWorks", upx=False)

if MAC:
    app = BUNDLE(coll, name="LampWorks.app", icon=os.path.join(ICONES, "lampworks.icns"),
                 bundle_identifier="io.github.littlefarm7.lampworks",
                 info_plist={"CFBundleDisplayName": "LampWorks", "CFBundleShortVersionString": VERSAO,
                             "NSHighResolutionCapable": True, "LSMinimumSystemVersion": "12.0"})
