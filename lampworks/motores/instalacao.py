"""Instalação dos motores externos (FilmCraft, EffectCraft, AniCraft) na pasta do LampWorks.

Cada motor tem uma versão FIXA e o SHA-256 do pacote oficial. O download só acontece com o "sim"
da pessoa (a mesma regra do HyperFrames e das capacidades aprendidas). O pacote é conferido pelo
SHA-256 antes de ser extraído; se não bater, nada é instalado. O que vem dentro do pacote é
extraído para `pasta_dados()/ferramentas/<motor>/` e o executável fica em `.../bin/`.

Os três projetos são alfa e mudam entre versões: por isso a versão é fixa e cada adaptador tem
testes próprios e reserva no FFmpeg/HyperFrames.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

from lampworks.config import pasta_dados
from lampworks.motores.base import ErroMotor

# Versões fixas (conferidas em 18/12/2026) e SHA-256 dos pacotes oficiais de cada plataforma.
# chave de plataforma: linux-x86_64, linux-aarch64, linux-riscv64, macos, windows-x86_64, windows-arm64
MOTORES_EXTERNOS: dict[str, dict] = {
    "filmcraft": {
        "titulo": "FilmCraft",
        "versao": "0.21.1",
        "binario": "filmcraft-cli",
        "licenca": "MIT OU Apache-2.0",
        "repo": "storytold/filmcraft",
        "site": "https://github.com/storytold/filmcraft",
        "descricao": "Editor não linear em Rust: montagem, cor, mixagem e export final (H.264).",
        "pacotes": {
            "linux-x86_64": {
                "arquivo": "filmcraft-0.21.1-linux-x86_64.tar.gz",
                "sha256": "899e882e0b09ecbb7f3903b3babc61e774fb9c517074e3f0c47afb1b91b9a172",
            },
            "linux-aarch64": {
                "arquivo": "filmcraft-0.21.1-linux-aarch64.tar.gz",
                "sha256": "1d4904136260dc566dc7335a7d7f2c101ba52f455aca1e43f45c2651dc296432",
            },
            "macos": {
                "arquivo": "filmcraft-cli-0.21.1-macos-universal.zip",
                "sha256": "97580c16a9ec5f45ca2748fd5d59d689317f947a4776b17a7e236401db877b75",
            },
            "windows-x86_64": {
                "arquivo": "filmcraft-0.21.1-windows-x64-portable.zip",
                "sha256": "f30e9b77f48a443ad7a226b2a61e7eae12cb72a7cfa242213a768f46f6a14890",
            },
        },
    },
    "effectcraft": {
        "titulo": "EffectCraft",
        "versao": "0.26.0",
        "binario": "effectcraft-cli",
        "licenca": "MIT OU Apache-2.0",
        "repo": "storytold/effectcraft",
        "site": "https://github.com/storytold/effectcraft",
        "descricao": "Composição, VFX e motion graphics: 308 efeitos, câmeras e luzes 3D, partículas.",
        "pacotes": {
            "linux-x86_64": {
                "arquivo": "effectcraft-0.26.0-linux-x86_64.tar.gz",
                "sha256": "d176035efd5abb0a8b55e387504aa9cf71d00b4fbd562d20f68fadf6fec73757",
            },
            "linux-aarch64": {
                "arquivo": "effectcraft-0.26.0-linux-aarch64.tar.gz",
                "sha256": "4a91cf28ab393173e5fee65db7d83b35ca0bf7ac2fa9d1294217603d12973fce",
            },
            "macos": {
                "arquivo": "effectcraft-cli-0.26.0-macos-universal.zip",
                "sha256": "07bab56824ada3801cefee396beb901b275196fcbe9da80dc967744dc1703a90",
            },
            "windows-x86_64": {
                "arquivo": "effectcraft-0.26.0-windows-x64-portable.zip",
                "sha256": "f644a1b66f91051e338f01370fb05932f6115dbfefb197f82d8fa6afa5bea20d",
            },
        },
    },
    "anicraft": {
        "titulo": "AniCraft",
        "versao": "0.3.0",
        "binario": "anicraft-cli",
        "licenca": "MIT OU Apache-2.0",
        "repo": "storytold/anicraft",
        "site": "https://github.com/storytold/anicraft",
        "descricao": "Animação 2D vetorial (estilo Animate): timeline, tweens, símbolos, importa SVG e XFL.",
        "pacotes": {
            "linux-x86_64": {
                "arquivo": "anicraft-0.3.0-linux-x86_64.tar.gz",
                "sha256": "c83b78c1293bf37920aefe8bdca4443cf1d53fec450499872fc7fe5243eb114d",
            },
            "linux-aarch64": {
                "arquivo": "anicraft-0.3.0-linux-aarch64.tar.gz",
                "sha256": "3244bd8b26ffd96602559524a9f3a068777a0f421ce870d5c57dd578a6d30e82",
            },
            "macos": {
                "arquivo": "anicraft-cli-0.3.0-macos-universal.zip",
                "sha256": "98cad0029ea455448c737bcefa0abac257dd8728fb25147d349a2af52e688607",
            },
            "windows-x86_64": {
                "arquivo": "anicraft-0.3.0-windows-x64-portable.zip",
                "sha256": "0517bb09cd3ba8a053b7f8d44d3c34b5cda834f27501fcb8279b1ae2b6828514",
            },
        },
    },
}

# Tamanho aproximado de cada download, para mostrar à pessoa antes do "sim".
TAMANHOS_MB = {"filmcraft": 121, "effectcraft": 101, "anicraft": 36}


def plataforma_atual() -> str:
    """Chave de plataforma usada na tabela de pacotes."""
    maq = platform.machine().lower()
    if sys.platform.startswith("win"):
        return "windows-arm64" if maq in ("arm64", "aarch64") else "windows-x86_64"
    if sys.platform == "darwin":
        return "macos"
    if maq in ("aarch64", "arm64"):
        return "linux-aarch64"
    if maq in ("riscv64",):
        return "linux-riscv64"
    return "linux-x86_64"


def pacote_de(nome: str, plataforma: str | None = None) -> dict:
    """URL oficial + arquivo + SHA-256 do pacote da versão fixa para esta plataforma."""
    if nome not in MOTORES_EXTERNOS:
        raise ErroMotor(f"motor externo desconhecido: {nome}")
    info = MOTORES_EXTERNOS[nome]
    plat = plataforma or plataforma_atual()
    pacote = info["pacotes"].get(plat)
    if pacote is None:
        raise ErroMotor(f"{info['titulo']} não tem pacote oficial para a plataforma '{plat}'")
    url = f"https://github.com/{info['repo']}/releases/download/v{info['versao']}/{pacote['arquivo']}"
    return {"nome": nome, "versao": info["versao"], "plataforma": plat, "arquivo": pacote["arquivo"],
            "sha256": pacote["sha256"], "url": url, "tamanho_mb": TAMANHOS_MB.get(nome, 0)}


def pasta_ferramentas() -> Path:
    pasta = pasta_dados() / "ferramentas"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def pasta_motor(nome: str) -> Path:
    return pasta_ferramentas() / nome


def sha256_de(arquivo: Path) -> str:
    h = hashlib.sha256()
    with Path(arquivo).open("rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def conferir_sha256(arquivo: Path, esperado: str) -> bool:
    return sha256_de(arquivo).lower() == str(esperado).lower()


def _membro_seguro(nome: str, destino: Path) -> Path:
    """Extrai para dentro de `destino`; recusa caminhos absolutos ou com '..' (zip/tar malicioso)."""
    destino = Path(destino).resolve()
    alvo = (destino / nome.replace("\\", "/")).resolve()
    try:
        alvo.relative_to(destino)
    except ValueError:
        raise ErroMotor(f"pacote recusado: caminho suspeito dentro do arquivo ({nome})") from None
    return alvo


def extrair(pacote: Path, destino: Path) -> None:
    """Extrai .tar.gz ou .zip conferindo que nenhum membro escapa de `destino`."""
    destino.mkdir(parents=True, exist_ok=True)
    nome = pacote.name.lower()
    if nome.endswith(".tar.gz") or nome.endswith(".tgz"):
        with tarfile.open(pacote, "r:gz") as tar:
            for membro in tar.getmembers():
                _membro_seguro(membro.name, destino)
                if membro.issym() or membro.islnk():
                    alvo_link = Path(membro.linkname)
                    alvo = (destino / alvo_link) if not alvo_link.is_absolute() else alvo_link
                    try:
                        alvo.resolve().relative_to(destino.resolve())
                    except ValueError:
                        raise ErroMotor(f"pacote recusado: link suspeito ({membro.name})") from None
            tar.extractall(destino, filter="data")
    elif nome.endswith(".zip"):
        with zipfile.ZipFile(pacote) as zf:
            for info in zf.infolist():
                _membro_seguro(info.filename, destino)
            zf.extractall(destino)
    else:
        raise ErroMotor(f"formato de pacote não aceito: {pacote.name}")


def _achar_binario(raiz: Path, binario: str) -> Path | None:
    exe = binario + (".exe" if sys.platform.startswith("win") else "")
    candidatos = sorted(raiz.rglob(exe))
    if not candidatos:
        return None
    # prefere o que está em .../bin/ ou na raiz extraída
    candidatos.sort(key=lambda p: (0 if p.parent.name == "bin" else 1, len(p.parts)))
    return candidatos[0]


def instalar_arquivo(nome: str, pacote: Path, sha256_esperado: str | None = None, destino: Path | None = None) -> dict:
    """Valida o SHA-256, extrai e deixa o executável em `destino/bin/` (usado também nos testes)."""
    if nome not in MOTORES_EXTERNOS:
        raise ErroMotor(f"motor externo desconhecido: {nome}")
    info = MOTORES_EXTERNOS[nome]
    pacote = Path(pacote)
    esperado = sha256_esperado or pacote_de(nome).get("sha256")
    if not pacote.is_file():
        raise ErroMotor(f"pacote não encontrado: {pacote}")
    obtido = sha256_de(pacote)
    if esperado and obtido.lower() != esperado.lower():
        raise ErroMotor(
            f"SHA-256 do pacote de {info['titulo']} não confere (esperado {esperado[:12]}…, obtido {obtido[:12]}…). "
            "Nada foi instalado."
        )
    destino = Path(destino) if destino is not None else pasta_motor(nome)
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True, exist_ok=True)
    extrair(pacote, destino)
    achado = _achar_binario(destino, info["binario"])
    if achado is None:
        shutil.rmtree(destino, ignore_errors=True)
        raise ErroMotor(f"o pacote de {info['titulo']} não trouxe o executável '{info['binario']}'")
    pasta_bin = destino / "bin"
    pasta_bin.mkdir(exist_ok=True)
    final = pasta_bin / achado.name
    if achado.resolve() != final.resolve():
        shutil.copy2(achado, final)
    if os.name == "posix":
        final.chmod(final.stat().st_mode | 0o755)
    registro = {
        "motor": nome, "titulo": info["titulo"], "versao": info["versao"], "binario": str(final),
        "sha256": obtido, "licenca": info["licenca"], "repo": info["repo"], "site": info["site"],
        "instalado_em": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    (destino / "motor.json").write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    return registro


def baixar_pacote(nome: str, plataforma: str | None = None, cliente=None, progresso=None) -> Path:
    """Baixa o pacote oficial para uma pasta temporária (sem instalar)."""
    import httpx

    pacote = pacote_de(nome, plataforma)
    temp_dir = Path(tempfile.mkdtemp(prefix=f"lampworks-{nome}-"))
    destino = temp_dir / pacote["arquivo"]
    proprio = cliente is None
    cli = cliente or httpx.Client(timeout=httpx.Timeout(30.0, read=600.0), follow_redirects=True)
    try:
        with cli.stream("GET", pacote["url"]) as resp:
            resp.raise_for_status()
            baixado = 0
            with destino.open("wb") as f:
                for bloco in resp.iter_bytes(1024 * 256):
                    f.write(bloco)
                    baixado += len(bloco)
                    if progresso:
                        progresso(baixado, resp.headers.get("content-length"))
    except Exception as e:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise ErroMotor(f"não consegui baixar {pacote_de(nome)['arquivo']}: {e}") from e
    finally:
        if proprio:
            cli.close()
    return destino


def instalar(nome: str, confirmar: bool = False, plataforma: str | None = None, cliente=None) -> dict:
    """Instala um motor externo. Sem `confirmar=True` não baixa nada: devolve o pedido de confirmação."""
    if nome not in MOTORES_EXTERNOS:
        raise ErroMotor(f"motor externo desconhecido: {nome}")
    pacote = pacote_de(nome, plataforma)
    if not confirmar:
        return {
            "precisa_confirmar": True, "motor": nome, "titulo": MOTORES_EXTERNOS[nome]["titulo"],
            "versao": pacote["versao"], "tamanho_mb": pacote["tamanho_mb"], "url": pacote["url"],
            "sha256": pacote["sha256"],
            "aviso": f"Instalar o {MOTORES_EXTERNOS[nome]['titulo']} {pacote['versao']} baixa cerca de "
                     f"{pacote['tamanho_mb']} MB do GitHub (versão fixa, conferida por SHA-256) para a pasta do "
                     "LampWorks. Confirme com 'sim' para baixar e instalar.",
        }
    arquivo = baixar_pacote(nome, plataforma, cliente=cliente)
    try:
        return instalar_arquivo(nome, arquivo, pacote["sha256"])
    finally:
        shutil.rmtree(arquivo.parent, ignore_errors=True)


def registro_instalado(nome: str) -> dict | None:
    arq = pasta_motor(nome) / "motor.json"
    if not arq.exists():
        return None
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except ValueError:
        return None
