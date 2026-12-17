"""HyperFrames 100% local, sem login (motor de vídeo HTML → MP4).

HyperFrames (Apache-2.0, da HeyGen) renderiza páginas HTML animadas quadro a quadro num Chrome sem tela e monta o
MP4 com o FFmpeg. O LampWorks usa SÓ a parte local:

- Nunca roda `auth`, `cloud`, `lambda`, `cloudrun`, `share`, `publish`, `billing`, `usage`, `events`, `feedback`,
  nem nada que dependa de conta da HeyGen. Esses comandos são recusados aqui, antes de chegar no programa.
- Não pede nem repassa chaves: tira do ambiente qualquer variável HEYGEN_* / HYPERFRAMES_API_KEY e usa uma pasta de
  configuração própria e vazia (nenhum login salvo é lido).
- Telemetria, checagem de atualização e instalações automáticas desligadas.
- Projetos sem internet: o HTML não pode carregar nada de fora (http/https, fetch, WebSocket); o GSAP e as fontes
  vão copiados para dentro do projeto. Nada do projeto é enviado para servidores.
- Usa o Node.js, o Chrome/Chromium e o FFmpeg do computador.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from lampworks import midia
from lampworks.config import pasta_dados

VERSAO_HYPERFRAMES = "0.10.46"
VERSAO_GSAP = "3.15.1"
NODE_MINIMO = (22, 19)
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
ARQUIVO = re.compile(r"^(index\.html|compositions/[a-z0-9_-]+\.html|assets/[a-z0-9_./-]+)$")

PERMITIDOS = {"init", "lint", "check", "render", "snapshot", "timeline", "compositions", "info", "doctor",
              "preview", "keyframes", "beats", "audio", "measure", "docs", "browser"}
BLOQUEADOS = {"auth": "precisa de conta da HeyGen", "cloud": "renderiza na nuvem da HeyGen",
              "lambda": "nuvem (AWS)", "cloudrun": "nuvem (Google)", "share": "envia o vídeo para servidores",
              "publish": "envia o projeto para servidores", "billing": "conta/pagamento", "usage": "conta da HeyGen",
              "events": "envia nota de uso", "feedback": "envia dados para a HeyGen", "telemetry": "fica desligada",
              "reverse": "usa a HeyGen", "auto": "usa serviços externos", "media-use": "pode usar serviços pagos",
              "figma": "precisa de token", "templates": "recurso pago (Pro)", "capture": "baixa sites da internet",
              "add": "baixa do registro online", "catalog": "baixa do registro online", "update": "atualiza pela internet",
              "upgrade": "atualiza pela internet", "skills": "baixa skills da internet", "open": "app desktop da HeyGen",
              "catch-up": "app desktop da HeyGen", "memory": "não é necessário", "tts": "use a voz do LampWorks",
              "transcribe": "use o Whisper do LampWorks", "models": "baixa modelos", "remove-background": "baixa modelos"}
# só ferramentas que funcionam sem conta; o resto o agente faz com o próprio LampWorks (voz, trilha, Whisper)

EXTERNO = re.compile(r"""(?ix)(
    (?:src|href)\s*=\s*["']\s*(?:https?:)?//            # <script src="https://..."> / href="//..."
  | url\(\s*["']?\s*(?:https?:)?//                      # CSS url(https://...)
  | @import\s+(?:url\()?\s*["']?\s*(?:https?:)?//      # @import de fora
  | \bfetch\s*\(                                         # rede por script
  | \bXMLHttpRequest\b | \bWebSocket\b | \bEventSource\b | \bsendBeacon\b
  | \bimport\s*\(\s*["']\s*(?:https?:)?//
)""")
CDN_GSAP = re.compile(r"""https?://(?:cdn\.jsdelivr\.net/npm|unpkg\.com)/gsap@[\d.]+/dist/([A-Za-z]+\.min\.js)""")


class ErroHyperFrames(Exception):
    pass


# ---------- ambiente local ----------

def pasta_ferramenta() -> Path:
    return pasta_dados() / "ferramentas" / "hyperframes"


def pasta_projetos() -> Path:
    p = pasta_dados() / "hyperframes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _node() -> str | None:
    from lampworks import embutidos

    return embutidos.node() or shutil.which("node")


def _versao_node() -> tuple[int, int] | None:
    node = _node()
    if not node:
        return None
    try:
        v = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=20).stdout.strip().lstrip("v")
        a, b = v.split(".")[:2]
        return int(a), int(b)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _modulos() -> Path:
    """node_modules com hyperframes e gsap: o que vem no app, senão o instalado na pasta de dados."""
    from lampworks import embutidos

    return embutidos.node_modules() or pasta_ferramenta() / "node_modules"


def _cli() -> Path:
    return _modulos() / "hyperframes" / "bin" / "hyperframes.mjs"


def chrome() -> str | None:
    """Chrome/Chromium local. Ordem: LAMPWORKS_CHROME, Chrome headless shell do Playwright, Chrome/Chromium instalado."""
    from lampworks.config import ler_chave

    from lampworks import embutidos

    candidatos = [ler_chave("LAMPWORKS_CHROME") or "", embutidos.chrome() or ""]
    candidatos += sorted(str(p) for p in Path("/opt/pw-browsers").glob("chromium_headless_shell-*/*/chrome-headless-shell"))
    for nome in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        candidatos.append(shutil.which(nome) or "")
    candidatos += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                   "/Applications/Chromium.app/Contents/MacOS/Chromium",
                   r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                   r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    for c in candidatos:
        if c and Path(c).is_file() and os.access(c, os.X_OK):
            return c
    return None


def ambiente() -> dict:
    """Ambiente do processo HyperFrames: sem chaves, sem telemetria, sem atualização, configuração isolada."""
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("HEYGEN") or k.startswith("HYPERFRAMES_") or k in ("GEMINI_API_KEY", "GOOGLE_API_KEY",
                                                                                   "FIGMA_TOKEN", "OPENROUTER_API_KEY"))}
    config = pasta_ferramenta() / "config-isolada"
    config.mkdir(parents=True, exist_ok=True)
    arq = config / "config.json"  # telemetria desligada também no arquivo (a variável de ambiente já manda)
    try:
        atual = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except json.JSONDecodeError:
        atual = {}
    if atual.get("telemetryEnabled") is not False:
        atual.update({"telemetryEnabled": False, "telemetryNoticeShown": True})
        arq.write_text(json.dumps(atual, indent=2), encoding="utf-8")
    env.update({"HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1",
                "HYPERFRAMES_NO_AUTO_INSTALL": "1", "HYPERFRAMES_NO_OPTIONAL_INSTALL": "1",
                "HYPERFRAMES_NO_CAPTURE_DOTENV": "1", "HYPERFRAMES_NO_PREVIEW_DISCOVERY": "1",
                "HYPERFRAMES_CONFIG_DIR": str(config), "CI": "1"})
    c = chrome()
    if c:
        env["HYPERFRAMES_BROWSER_PATH"] = c
    # FFmpeg e FFprobe do app (o instalador traz os dois): o HyperFrames procura no PATH se não souber onde estão
    for nome, chave in (("ffmpeg", "HYPERFRAMES_FFMPEG_PATH"), ("ffprobe", "HYPERFRAMES_FFPROBE_PATH")):
        try:
            caminho = midia._binario(nome)
        except midia.ErroMidia:
            continue
        env[chave] = caminho
        pasta = str(Path(caminho).parent)
        if pasta not in env.get("PATH", "").split(os.pathsep):
            env["PATH"] = pasta + os.pathsep + env.get("PATH", "")
    return env


def status() -> dict:
    """O que existe neste computador e o que falta. Não acessa a internet."""
    v = _versao_node()
    node_ok = bool(v and v >= NODE_MINIMO)
    instalado = _cli().exists()
    gsap = (_modulos() / "gsap" / "dist" / "gsap.min.js").exists()
    try:
        ffmpeg = midia._binario("ffmpeg")
    except midia.ErroMidia:
        ffmpeg = None
    c = chrome()
    faltando = []
    if not node_ok:
        faltando.append(f"Node.js {NODE_MINIMO[0]}.{NODE_MINIMO[1]} ou mais novo (https://nodejs.org)")
    if not instalado or not gsap:
        faltando.append("HyperFrames e GSAP na pasta do LampWorks (instalar_hyperframes; baixa do npm, sem conta)")
    if not c:
        faltando.append("Chrome ou Chromium (instale o Google Chrome, ou defina LAMPWORKS_CHROME)")
    if not ffmpeg:
        faltando.append("FFmpeg")
    return {"pronto": not faltando, "faltando": faltando,
            "node": ".".join(map(str, v)) if v else None, "hyperframes": VERSAO_HYPERFRAMES if instalado else None,
            "gsap_local": gsap, "chrome": c, "ffmpeg": ffmpeg, "login_necessario": False,
            "modo": "local: sem conta da HeyGen, sem nuvem, sem telemetria",
            "comandos_bloqueados": sorted(BLOQUEADOS)}


def instalar() -> dict:
    """npm install das versões fixas numa pasta só do LampWorks (sem scripts de instalação, sem conta)."""
    v = _versao_node()
    if not v or v < NODE_MINIMO:
        raise ErroHyperFrames(f"Precisa do Node.js {NODE_MINIMO[0]}.{NODE_MINIMO[1]}+ instalado (https://nodejs.org).")
    npm = shutil.which("npm")
    if not npm:
        raise ErroHyperFrames("O npm (vem com o Node.js) não foi encontrado.")
    pasta = pasta_ferramenta()
    pasta.mkdir(parents=True, exist_ok=True)
    pacote = pasta / "package.json"
    if not pacote.exists():
        pacote.write_text(json.dumps({"name": "lampworks-hyperframes", "private": True}), encoding="utf-8")
    env = ambiente()
    proc = subprocess.run([npm, "install", "--no-fund", "--no-audit", "--save-exact",
                           f"hyperframes@{VERSAO_HYPERFRAMES}", f"gsap@{VERSAO_GSAP}"],
                          cwd=pasta, capture_output=True, text=True, timeout=1800, env=env)
    if proc.returncode != 0:
        raise ErroHyperFrames(f"npm install falhou: {(proc.stderr or proc.stdout)[-600:]}")
    return {**status(), "instalado_em": str(pasta)}


def executar(args: list[str], cwd: Path, tempo: int = 1800) -> subprocess.CompletedProcess:
    """Roda um comando do HyperFrames permitido, com o ambiente local."""
    if not args:
        raise ErroHyperFrames("Comando vazio.")
    cmd = args[0]
    if cmd in BLOQUEADOS:
        raise ErroHyperFrames(f"'{cmd}' não é usado no LampWorks: {BLOQUEADOS[cmd]}. Tudo roda local e sem login.")
    if cmd not in PERMITIDOS:
        raise ErroHyperFrames(f"Comando '{cmd}' não liberado no modo local.")
    if cmd == "browser" and (len(args) < 2 or args[1] not in ("ensure", "path")):
        raise ErroHyperFrames("Só 'browser ensure' e 'browser path' são permitidos.")
    if any(a.startswith("--describe") or a in ("--docker",) for a in args):
        raise ErroHyperFrames("Opção que depende de serviço externo ou Docker não é usada no modo local.")
    st = status()
    if not st["pronto"] and cmd not in ("doctor", "docs"):
        raise ErroHyperFrames("HyperFrames não está pronto: " + "; ".join(st["faltando"]))
    return subprocess.run([_node(), str(_cli()), *args], cwd=cwd, capture_output=True, text=True, timeout=tempo,
                          env=ambiente())


# ---------- projetos ----------

def _projeto(slug: str) -> Path:
    if not SLUG.match(slug or ""):
        raise ErroHyperFrames("Nome do projeto: letras minúsculas, números e hífen (ex.: promo-telegrafo).")
    return pasta_projetos() / slug


def checar_html(conteudo: str) -> str:
    """Troca o GSAP de CDN pelo arquivo local e recusa qualquer outra coisa que buscaria a internet."""
    conteudo = CDN_GSAP.sub(lambda m: f"assets/vendor/{m.group(1)}", conteudo)
    achado = EXTERNO.search(conteudo)
    if achado:
        trecho = conteudo[max(0, achado.start() - 30): achado.end() + 50].replace("\n", " ")
        raise ErroHyperFrames("O projeto não pode buscar nada na internet (modo local). Trecho: …" + trecho + "… "
                              "Use arquivos em assets/ (GSAP já está em assets/vendor/gsap.min.js).")
    return conteudo


def _copiar_vendor(pasta: Path) -> None:
    origem = _modulos() / "gsap" / "dist"
    destino = pasta / "assets" / "vendor"
    destino.mkdir(parents=True, exist_ok=True)
    for nome in ("gsap.min.js", "CustomEase.min.js", "MotionPathPlugin.min.js", "TextPlugin.min.js",
                 "SplitText.min.js", "DrawSVGPlugin.min.js", "MorphSVGPlugin.min.js"):
        if (origem / nome).exists() and not (destino / nome).exists():
            shutil.copyfile(origem / nome, destino / nome)


def _copiar_fontes(pasta: Path) -> list[str]:
    """Fontes livres do LampWorks dentro do projeto (sem buscar no Google Fonts)."""
    from lampworks import fontes

    destino = pasta / "assets" / "fonts"
    destino.mkdir(parents=True, exist_ok=True)
    nomes = []
    for arq in sorted(Path(fontes.PASTA).glob("*.ttf")):
        if not (destino / arq.name).exists():
            shutil.copyfile(arq, destino / arq.name)
        nomes.append(f"assets/fonts/{arq.name}")
    return nomes


def criar_projeto(slug: str, largura: int = 1920, altura: int = 1080) -> dict:
    """Pasta do projeto com GSAP e fontes locais. O agente escreve o index.html e as cenas com escrever_arquivo."""
    pasta = _projeto(slug)
    if pasta.exists() and (pasta / "index.html").exists():
        return {"projeto": slug, "pasta": str(pasta), "ja_existia": True, "arquivos": listar_arquivos(slug)}
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "compositions").mkdir(exist_ok=True)
    _copiar_vendor(pasta)
    fontes = _copiar_fontes(pasta)
    (pasta / "hyperframes.json").write_text(json.dumps({"name": slug, "width": largura, "height": altura}, indent=1),
                                            encoding="utf-8")
    return {"projeto": slug, "pasta": str(pasta), "fontes_locais": fontes, "gsap": "assets/vendor/gsap.min.js",
            "tamanho": [largura, altura], "depois": "Escreva index.html (e cenas em compositions/) com escrever_arquivo."}


def escrever_arquivo(slug: str, caminho: str, conteudo: str) -> dict:
    pasta = _projeto(slug)
    if not pasta.exists():
        raise ErroHyperFrames("Projeto não existe: crie com criar_projeto.")
    if not ARQUIVO.match(caminho) or ".." in caminho:
        raise ErroHyperFrames("Caminho permitido: index.html, compositions/<nome>.html ou assets/<arquivo>.")
    if caminho.endswith((".html", ".css", ".js", ".svg", ".json")):
        conteudo = checar_html(conteudo)
    alvo = pasta / caminho
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(conteudo, encoding="utf-8")
    return {"projeto": slug, "arquivo": caminho, "bytes": len(conteudo.encode())}


def copiar_midia(slug: str, origem: str, nome: str) -> dict:
    """Copia um arquivo local (narração, música, imagem do LampWorks) para assets/ do projeto."""
    pasta = _projeto(slug)
    o = Path(origem).expanduser()
    if not o.is_file():
        raise ErroHyperFrames("Arquivo de origem não encontrado.")
    if not re.match(r"^[a-z0-9_.-]{1,80}$", nome) or o.suffix.lower() not in (".wav", ".mp3", ".m4a", ".png", ".jpg",
                                                                                ".jpeg", ".webp", ".svg", ".mp4", ".webm",
                                                                                ".ttf", ".otf", ".woff2"):
        raise ErroHyperFrames("Nome ou tipo de arquivo não aceito.")
    destino = pasta / "assets" / nome
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(o, destino)
    return {"projeto": slug, "arquivo": f"assets/{nome}"}


def listar_arquivos(slug: str) -> list[str]:
    pasta = _projeto(slug)
    return sorted(str(p.relative_to(pasta)) for p in pasta.rglob("*")
                  if p.is_file() and "node_modules" not in p.parts and ".hyperframes" not in p.parts
                  and "assets/fonts" not in str(p.relative_to(pasta)) and "assets/vendor" not in str(p.relative_to(pasta)))


def _json_saida(proc: subprocess.CompletedProcess) -> dict | None:
    for texto in (proc.stdout, proc.stdout[proc.stdout.find("{"):] if "{" in proc.stdout else ""):
        try:
            return json.loads(texto)
        except (json.JSONDecodeError, TypeError):
            continue
    return None


def verificar(slug: str) -> dict:
    """lint + checagem em Chrome (layout, contraste, trechos parados) do HyperFrames."""
    pasta = _projeto(slug)
    # confere de novo todos os arquivos (alguém pode ter editado à mão)
    for arq in list(pasta.glob("*.html")) + list((pasta / "compositions").glob("*.html")):
        checar_html(arq.read_text(encoding="utf-8"))
    proc = executar(["check", "--json", "--no-cache"], pasta, tempo=900)
    dado = _json_saida(proc)
    return {"projeto": slug, "ok": proc.returncode == 0, "resultado": dado if dado is not None else
            (proc.stdout[-3000:] + proc.stderr[-1500:])}


def quadros(slug: str, tempos: list[float] | None = None, quantidade: int = 6) -> dict:
    """Fotos de quadros do vídeo (para o agente olhar antes de renderizar)."""
    pasta = _projeto(slug)
    saida = pasta / ".hyperframes" / "quadros"
    if saida.exists():
        shutil.rmtree(saida)
    args = ["snapshot", "--output", str(saida), "--json"]
    args += ["--at", ",".join(f"{t:g}" for t in tempos)] if tempos else ["--frames", str(max(1, min(24, quantidade)))]
    proc = executar(args, pasta, tempo=600)
    pngs = sorted(str(p) for p in saida.glob("*.png"))
    if proc.returncode != 0 and not pngs:
        raise ErroHyperFrames(f"Não deu para tirar os quadros: {(proc.stderr or proc.stdout)[-800:]}")
    folha = _folha(pngs, saida / "folha.jpg") if pngs else None
    return {"projeto": slug, "quadros": pngs, "folha": folha}


def _folha(pngs: list[str], destino: Path) -> str:
    from PIL import Image

    imgs = [Image.open(p).convert("RGB") for p in pngs[:12]]
    w = 480
    h = int(imgs[0].height * w / imgs[0].width)
    col = 3 if len(imgs) > 4 else len(imgs)
    lin = (len(imgs) + col - 1) // col
    tela = Image.new("RGB", (w * col, h * lin), (10, 10, 10))
    for i, im in enumerate(imgs):
        tela.paste(im.resize((w, h)), ((i % col) * w, (i // col) * h))
    tela.save(destino, quality=88)
    return str(destino)


def normalizar_audio(video: Path, lufs: float = -14.0) -> float | None:
    """Volume no padrão do YouTube (-14 LUFS, pico -1,5 dBTP), sem recodificar a imagem."""
    tmp = video.with_suffix(".norm.mp4")
    midia.ffmpeg("-i", str(video), "-map", "0", "-c:v", "copy", "-af",
                 f"loudnorm=I={lufs}:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(tmp),
                 tempo_limite=1800)
    tmp.replace(video)
    try:
        return midia.loudness(video)
    except midia.ErroMidia:
        return None


def renderizar(slug: str, qualidade: str = "standard", fps: int = 30, nome: str = "", normalizar: bool = True) -> dict:
    """Render local para MP4 (Chrome sem tela + FFmpeg). Sem nuvem, sem conta."""
    if qualidade not in ("draft", "looks", "standard", "high", "delivery"):
        raise ErroHyperFrames("qualidade: draft, looks, standard, high ou delivery")
    if fps not in (24, 25, 30, 50, 60):
        raise ErroHyperFrames("fps: 24, 25, 30, 50 ou 60")
    pasta = _projeto(slug)
    for arq in list(pasta.glob("*.html")) + list((pasta / "compositions").glob("*.html")):
        checar_html(arq.read_text(encoding="utf-8"))
    destino = pasta / "renders" / f"{nome or slug}.mp4"
    destino.parent.mkdir(exist_ok=True)
    proc = executar(["render", "-o", str(destino), "--quality", qualidade, "--fps", str(fps), "--quiet"], pasta,
                    tempo=3600)
    if proc.returncode != 0 or not destino.exists():
        raise ErroHyperFrames(f"O render falhou: {(proc.stderr or proc.stdout)[-1200:]}")
    info = midia.sondar(destino)
    volume = normalizar_audio(destino) if normalizar and info.get("tem_audio") else None
    return {"projeto": slug, "video": str(destino), "duracao_s": info.get("duracao_s"), "volume_lufs": volume,
            "resolucao": [info.get("largura"), info.get("altura")], "fps": info.get("fps"),
            "tem_audio": info.get("tem_audio"), "render": "local (Chrome + FFmpeg deste computador)"}


def preview(slug: str, porta: int = 3002, parar: bool = False) -> dict:
    """Prévia local (Studio do HyperFrames em http://127.0.0.1:<porta>), sem abrir navegador nem conta."""
    pasta = _projeto(slug)
    if parar:
        proc = executar(["preview", "--stop"], pasta, tempo=60)
        return {"projeto": slug, "parado": proc.returncode == 0}
    if not 1024 < porta < 65535:
        raise ErroHyperFrames("Porta inválida.")
    proc = executar(["preview", "--background", "--no-open", "--port", str(porta), "--json"], pasta, tempo=120)
    dado = _json_saida(proc) or {}
    url = dado.get("url") or f"http://127.0.0.1:{porta}"
    return {"projeto": slug, "url": url, "local": True, "detalhe": dado or proc.stdout[-600:]}



# ---------- som feito pelo LampWorks (no lugar do TTS/música pagos do HyperFrames) ----------

def narracao(slug: str, nome: str, texto: str, provedor: str = "piper", velocidade: float = 1.0,
             idioma: str = "pt") -> dict:
    """Narração grátis (Piper offline ou Edge) direto em assets/, com o tempo de cada palavra (para legendas)."""
    import asyncio

    from lampworks.producao import voz

    pasta = _projeto(slug)
    if not re.match(r"^[a-z0-9_-]{1,40}$", nome):
        raise ErroHyperFrames("nome: letras minúsculas, números, _ e -")
    if provedor not in ("piper", "edge"):
        raise ErroHyperFrames("provedor: piper (offline) ou edge (online, grátis)")
    destino = pasta / "assets" / "audio" / f"{nome}.wav"
    destino.parent.mkdir(parents=True, exist_ok=True)
    fala = asyncio.run(voz.falar(texto, provedor, "", idioma, velocidade, destino))
    arquivo = Path(fala.arquivo)
    if arquivo.suffix != ".wav":  # Edge devolve mp3
        midia.ffmpeg("-i", str(arquivo), "-ar", "44100", str(destino), tempo_limite=120)
        arquivo = destino
    palavras, fonte = voz.alinhar(texto, fala)
    return {"projeto": slug, "arquivo": str(arquivo.relative_to(pasta)), "duracao_s": round(fala.duracao, 2),
            "provedor": fala.provedor, "tempos_fonte": fonte,
            "palavras": [{"texto": p.texto, "ini": round(p.ini, 3), "fim": round(p.fim, 3)} for p in palavras]}


def trilha(slug: str, nome: str, clima: str, duracao_s: float) -> dict:
    """Trilha original sintetizada pelo LampWorks (sem direitos autorais), em assets/audio/."""
    from lampworks.producao import audio

    pasta = _projeto(slug)
    if not re.match(r"^[a-z0-9_-]{1,40}$", nome):
        raise ErroHyperFrames("nome: letras minúsculas, números, _ e -")
    if not 1 <= duracao_s <= 1800:
        raise ErroHyperFrames("duração entre 1 s e 30 min")
    arq, descricao = audio.trilha_original(clima, duracao_s, semente=slug + nome)
    destino = pasta / "assets" / "audio" / f"{nome}{Path(arq).suffix}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(arq, destino)
    return {"projeto": slug, "arquivo": str(destino.relative_to(pasta)), "descricao": descricao}


def efeito_sonoro(slug: str, nome: str) -> dict:
    """Efeito sonoro sintetizado (whoosh, impacto, clique, mecanico, sino, vapor, subida, brilho) em assets/audio/."""
    from lampworks.producao import audio

    pasta = _projeto(slug)
    if nome not in audio.EFEITOS:
        raise ErroHyperFrames(f"efeito: {', '.join(audio.EFEITOS)}")
    arq = audio.efeito(nome)
    destino = pasta / "assets" / "audio" / f"sfx-{nome}{Path(arq).suffix}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(arq, destino)
    return {"projeto": slug, "arquivo": str(destino.relative_to(pasta))}


GUIA = {
    "regras_locais": [
        "Tudo local: nunca use auth, cloud, share, publish ou qualquer recurso de conta da HeyGen (o LampWorks recusa).",
        "Nada da internet no HTML: sem http(s) em src/href/url(), sem fetch/WebSocket. GSAP: assets/vendor/gsap.min.js.",
        "Fontes: @font-face com os arquivos em assets/fonts/ (Anton, Montserrat, Poppins, Old Standard TT, Archivo Black, "
        "Abril Fatface, Audiowide, Patrick Hand...).",
        "Voz, trilha e efeitos: hyperframes_narracao, hyperframes_trilha e hyperframes_efeito (feitos pelo LampWorks).",
    ],
    "contrato": [
        "index.html é a composição raiz: <div id='root' data-composition-id='main' data-start='0' data-duration='N' "
        "data-width='1920' data-height='1080'>.",
        "Todo elemento com tempo tem class='clip', data-start e data-duration (segundos) e um id único.",
        "Uma timeline GSAP pausada por composição: const tl = gsap.timeline({paused:true}); ...; "
        "window.__timelines['main'] = tl;",
        "Sem Date.now(), Math.random() sem semente, timers, repeat:-1, play()/pause() de mídia. Tudo depende do tempo da timeline.",
        "Use fromTo (não from). Anime transform/opacity, não left/top/width/height. Não anime display/visibility em .clip.",
        "Áudio: <audio id='narracao' class='clip' src='assets/audio/x.wav' data-start='0' data-duration='N' data-volume='1'>.",
        "Cenas separadas (opcional): compositions/<cena>.html com tudo dentro de <template> e o root da cena com o mesmo id "
        "do host em index.html (data-composition-src='compositions/<cena>.html').",
        "Texto e conteúdo dentro da área segura (90%); legendas e texto-chave dentro de 80%.",
    ],
    "fluxo": ["hyperframes_status → (se faltar) hyperframes_instalar", "hyperframes_criar_projeto",
              "sons: hyperframes_narracao / hyperframes_trilha / hyperframes_efeito",
              "hyperframes_escrever_arquivo (index.html e cenas)", "hyperframes_verificar (corrija os erros)",
              "hyperframes_quadros (OLHE os quadros)", "hyperframes_preview (opcional, local)",
              "hyperframes_renderizar → MP4"],
}


def teste_rapido() -> dict:
    """Cria um projeto de 2 s e renderiza: prova que o HyperFrames embutido funciona neste computador."""
    slug = "teste-lampworks"
    criar_projeto(slug, 960, 540)
    escrever_arquivo(slug, "index.html", """<!doctype html><html><head><meta charset="UTF-8">
<script src="assets/vendor/gsap.min.js"></script><style>
@font-face{font-family:"Anton";src:url("assets/fonts/Anton-Regular.ttf")}
html,body{margin:0;width:960px;height:540px;background:#0b0b0c;overflow:hidden}
#t{position:absolute;top:200px;width:100%;text-align:center;color:#FFD400;font:110px Anton}</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="2" data-width="960" data-height="540">
<h1 id="t" class="clip" data-start="0" data-duration="2" data-track-index="0">LampWorks OK</h1></div>
<script>const tl=gsap.timeline({paused:true});
tl.fromTo("#t",{opacity:0,scale:0.8},{opacity:1,scale:1,duration:0.6,ease:"back.out(1.7)"},0);
window.__timelines["main"]=tl;</script></body></html>""")
    return renderizar(slug, qualidade="draft", fps=30, normalizar=False)
