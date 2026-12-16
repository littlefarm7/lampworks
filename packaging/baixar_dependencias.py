"""Baixa os programas e modelos que vão DENTRO dos instaladores (pasta vendor/).

Uso (no CI, num sistema igual ao do instalador, com Node.js 22 no PATH):
    python packaging/baixar_dependencias.py packaging/vendor

Coloca em <saida>/:
    node/node[.exe]                    Node.js (o mesmo binário do PATH, MIT)
    hyperframes/node_modules/...       hyperframes + gsap, versões fixas (Apache-2.0 / licença gratuita GSAP)
    chrome/...                         Chrome headless shell estável (Chrome for Testing, BSD + terceiros)
    modelos/whisper-base/              faster-whisper base (MIT)
    modelos/piper/pt_BR-faber-medium.* voz Piper (dados CC0)
    modelos/u2netp.onnx                U²-Net pequeno para recorte (Apache-2.0)
    FONTES.md                          de onde veio cada coisa
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from lampworks.hyperframes import VERSAO_GSAP, VERSAO_HYPERFRAMES  # noqa: E402

WHISPER = "https://huggingface.co/Systran/faster-whisper-base/resolve/main/"
PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/pt/pt_BR/faber/medium/"
U2NETP = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
WINDOWS = sys.platform.startswith("win")


def baixar(url: str, destino: Path, tentativas: int = 5) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists() and destino.stat().st_size > 0:
        return
    for n in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LampWorks-build"})
            with urllib.request.urlopen(req, timeout=300) as r, open(destino.with_suffix(".parcial"), "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            destino.with_suffix(".parcial").replace(destino)
            print(f"ok  {destino.name} ({destino.stat().st_size // 1024} KB)")
            return
        except Exception as e:  # rede instável no CI: tenta de novo
            print(f"tentativa {n + 1} falhou para {url}: {e}")
    raise SystemExit(f"Não deu para baixar {url}")


def rodar(cmd: list[str], cwd: Path) -> None:
    print("$", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True, shell=WINDOWS)


def main(saida: Path) -> None:
    saida.mkdir(parents=True, exist_ok=True)
    fontes = []

    # Node.js
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js 22 não está no PATH.")
    versao = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    (saida / "node").mkdir(exist_ok=True)
    shutil.copy2(node, saida / "node" / Path(node).name)
    fontes.append(f"- Node.js {versao} — https://nodejs.org (MIT)")

    # HyperFrames + GSAP
    hf = saida / "hyperframes"
    hf.mkdir(exist_ok=True)
    (hf / "package.json").write_text(json.dumps({"name": "lampworks-hyperframes", "private": True}), encoding="utf-8")
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    rodar([npm, "install", "--no-fund", "--no-audit", "--save-exact", "--omit=dev",
           f"hyperframes@{VERSAO_HYPERFRAMES}", f"gsap@{VERSAO_GSAP}"], hf)
    fontes.append(f"- hyperframes {VERSAO_HYPERFRAMES} (Apache-2.0) e gsap {VERSAO_GSAP} (licença gratuita) — npm")

    # Chrome headless shell (mesmo navegador que o HyperFrames/Puppeteer usam)
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    canal = os.environ.get("LAMPWORKS_CHROME_VERSAO", "stable")  # ex.: 158.0.8127.88 para fixar a versão
    rodar([npx, "--yes", "@puppeteer/browsers@2", "install", f"chrome-headless-shell@{canal}",
           "--path", str((saida / "chrome").resolve())], saida)
    fontes.append("- Chrome headless shell (Chrome for Testing, estável) — https://googlechromelabs.github.io/chrome-for-testing/")

    # Modelos
    for nome in ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"):
        baixar(WHISPER + nome, saida / "modelos" / "whisper-base" / nome)
    fontes.append("- faster-whisper base — https://huggingface.co/Systran/faster-whisper-base (MIT)")
    for nome in ("pt_BR-faber-medium.onnx", "pt_BR-faber-medium.onnx.json"):
        baixar(PIPER + nome, saida / "modelos" / "piper" / nome)
    fontes.append("- Piper pt_BR faber medium — https://huggingface.co/rhasspy/piper-voices (dados CC0)")
    baixar(U2NETP, saida / "modelos" / "u2netp.onnx")
    fontes.append("- U²-Net pequeno (u2netp) — https://github.com/xuebinqin/U-2-Net (Apache-2.0), via rembg")

    (saida / "FONTES.md").write_text("# O que vem dentro do LampWorks\n\n" + "\n".join(fontes) + "\n", encoding="utf-8")
    total = sum(f.stat().st_size for f in saida.rglob("*") if f.is_file())
    print(f"vendor pronto: {total / 1e6:.0f} MB em {saida}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else RAIZ / "packaging" / "vendor"))
