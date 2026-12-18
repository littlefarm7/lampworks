"""Produção por cena do projeto audiovisual (6.0).

O fluxo que o agente segue:
    dirigir_cena → produzir_cena → previa_cena (o agente ABRE a folha de quadros) → avaliar_cena
    → se reprovar: reconstruir_cena (nova técnica/motor, nova versão, comparação) → montar_no_filmcraft

Cada cena tem uma ficha de direção visual e um histórico de versões. Produzir de novo nunca apaga
a versão anterior. Sem o motor principal, o plano B entra sozinho e fica registrado no relatório.
"""

from __future__ import annotations

import json
import math
import shutil
from datetime import datetime, timezone
from pathlib import Path

from lampworks import direcao_visual, midia, motores, projeto
from lampworks.motores import ErroMotor, MotorNaoInstalado
from lampworks.motores.ffmpeg import MotorFfmpeg

CRITERIOS_QA = ("assunto_visivel", "variedade", "profundidade", "luz", "movimento_real", "sem_repeticao_generica")
CRITERIOS_QA_DESCRICAO = {
    "assunto_visivel": "o assunto da cena aparece de verdade na imagem?",
    "variedade": "a cena é visualmente diferente das vizinhas (não repete o mesmo cartão/fundo)?",
    "profundidade": "tem profundidade/camadas (não parece slide chapado)?",
    "luz": "a luz e o contraste ajudam a ler a cena?",
    "movimento_real": "tem movimento real dentro do plano (não só um zoom parado)?",
    "sem_repeticao_generica": "evita formas genéricas (círculos, cartões, títulos) no lugar do objeto?",
}


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _rel(proj: projeto.Projeto, caminho: Path) -> str:
    return str(Path(caminho).resolve().relative_to(proj.pasta.resolve()))


def _json_ler(arq: Path) -> dict | None:
    if not arq.is_file():
        return None
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except ValueError:
        return None


# ---------- direção ----------

def dirigir_cena(pid: str, n: int, ficha: dict | None = None, **campos) -> dict:
    """Salva a ficha de direção visual da cena e confere se o motor/plano B combinam com ela."""
    proj = projeto.exigir(pid)
    n = int(n)
    if n < 1:
        raise ValueError("a cena começa em 1")
    if ficha is None and not campos:
        existente = proj.ficha(n)
        if existente is None:
            raise ValueError("Informe a ficha de direção visual (ou os campos dela).")
        ficha = existente
    elif ficha is None:
        base = proj.ficha(n) or {}
        ficha = {**base, **campos}
    else:
        ficha = {**dict(ficha), **campos}
    try:
        val = direcao_visual.validar(ficha, motores.disponiveis())
    except Exception as e:
        raise ValueError(f"Ficha recusada: {e}") from e
    if not val["ok"]:
        raise ValueError("Ficha recusada: " + "; ".join(val["problemas"]))
    salva = proj.salvar_ficha(n, val["ficha"])
    return {"projeto": proj.id, "cena": n, "ficha": salva, "validacao": {k: val[k] for k in
            ("ok", "avisos", "motor", "motor_pedido", "plano_b", "usou_plano_b")},
            "motor_efetivo": val["motor"], "proximo": "produzir_cena"}


def projeto_de_roteiro(rot, titulo: str = "", formato: str = "longo", fps: int = 30,
                       largura: int | None = None, altura: int | None = None) -> dict:
    """Cria um projeto audiovisual a partir de um Roteiro e dirige cada cena (ficha → cenas/NN/ficha.json).

    Usa cenas[].direcao quando o agente escreveu a ficha; senão sugere uma ficha inicial a partir do
    visual/narração (o agente revisa com dirigir_cena antes de produzir).
    """
    from lampworks.producao import roteiro as mod_roteiro

    if isinstance(rot, dict):
        rot = mod_roteiro.Roteiro.model_validate(rot)
    proj = projeto.criar(titulo or rot.titulo, formato=formato, fps=fps, largura=largura, altura=altura,
                         descricao=rot.titulo)
    dirigidas, erros = [], []
    for k, cena in enumerate(rot.cenas):
        n = k + 1
        if cena.direcao is not None:
            ficha = cena.direcao
        else:
            ficha = direcao_visual.sugerir(visual=cena.visual, narracao=cena.narracao, busca=cena.busca_banco,
                                           duracao_s=cena.duracao_s, texto=cena.texto_tela, formato=proj.formato)
        try:
            d = dirigir_cena(proj.id, n, ficha.model_dump())
            dirigidas.append({"cena": n, "linguagem": d["ficha"]["linguagem"], "motor": d["ficha"]["motor"],
                              "plano_b": d["ficha"]["plano_b"], "busca": d["ficha"]["busca"]})
        except Exception as e:
            erros.append({"cena": n, "erro": str(e)[:400]})
    return {"projeto": proj.id, "titulo": proj.titulo, "cenas": dirigidas, "erros": erros,
            "proximo": "Revise as fichas com dirigir_cena e produza com produzir_cena (ou produzir_tudo)."}


# ---------- produção por cena ----------

def _cartao_de_texto(proj: projeto.Projeto, ficha: direcao_visual.FichaCena, destino: Path) -> Path:
    """Reserva extrema: cartão com o texto da cena (para nunca ficar sem vídeo)."""
    from PIL import Image, ImageDraw

    from lampworks import fontes

    w, h = proj.largura, proj.altura
    fundo = (ficha.paleta[-1] if ficha.paleta else "#141414")
    texto_cor = (ficha.paleta[0] if ficha.paleta else "#F2F2F2")
    img = Image.new("RGB", (w, h), fundo)
    d = ImageDraw.Draw(img)
    texto = (ficha.texto or ficha.o_que_ver or ficha.objetivo or "Cena").strip()
    fonte = fontes.pillow("Montserrat", max(28, int(min(w, h) * 0.055)))
    palavras = texto.split()
    linhas, atual = [], ""
    for p in palavras:
        teste = (atual + " " + p).strip()
        if d.textlength(teste, font=fonte) <= w * 0.82:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    linhas = linhas[:5]
    altura_linha = int(min(w, h) * 0.075)
    y = h // 2 - (len(linhas) * altura_linha) // 2
    for linha in linhas:
        largura = d.textlength(linha, font=fonte)
        d.text(((w - largura) / 2, y), linha, fill=texto_cor, font=fonte)
        y += altura_linha
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "PNG")
    return destino


def _executar_ffmpeg(cena_dir: Path, ops: list[dict]) -> list[dict]:
    motor = motores.obter("ffmpeg")
    motor.limpar_cancelamento(cena_dir)
    return motor.executar(cena_dir, ops)


def _produzir_arquivo(proj: projeto.Projeto, n: int, ficha: direcao_visual.FichaCena, cena_dir: Path) -> dict:
    """Filmagem/foto real do banco com licença + FFmpeg para virar cena do tamanho certo."""
    arq_motor = motores.obter("arquivo")
    arq_motor.limpar_cancelamento(cena_dir)
    dados = dict(ficha.dados or {})
    midia_rel = dados.get("midia")
    aquisicao: dict | None = None
    erros_aquisicao: list[str] = []
    if not midia_rel:
        tipos = [dados.get("tipo_midia")] if dados.get("tipo_midia") else ["video", "imagem"]
        if dados.get("preferir_video") is False:
            tipos = ["imagem", "video"]
        for tipo in tipos:
            res = arq_motor.executar(cena_dir, [{
                "op": "adquirir", "consulta": ficha.busca, "tipo": tipo,
                "destino": f"assets/cena_{n:02d}_midia", "vertical": proj.altura > proj.largura,
                "evitar": list(dados.get("evitar") or []),
            }])
            if res and res[0].get("ok"):
                aquisicao = res[0]["resultado"]
                midia_rel = aquisicao["arquivo"]
                break
            erros_aquisicao.append(f"{tipo}: {res[0].get('erro') if res else 'sem resposta'}")
        if not midia_rel:
            raise ErroMotor("não achei mídia real com licença para a cena: " + " | ".join(erros_aquisicao))
    caminho_midia = (cena_dir / str(midia_rel)).resolve()
    if not caminho_midia.is_file():
        raise ErroMotor(f"mídia da cena não encontrada: {midia_rel}")
    eh_imagem = caminho_midia.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    ops = [{"op": "cena_de_midia", "entrada": str(midia_rel), "saida": "render.mp4",
            "duracao_s": ficha.duracao_s, "largura": proj.largura, "altura": proj.altura, "fps": proj.fps,
            "zoom": dados.get("zoom", 0.05 if eh_imagem else 0.0)}]
    res = _executar_ffmpeg(cena_dir, ops)
    if not res or not res[0].get("ok"):
        raise ErroMotor(f"FFmpeg não montou a cena: {res[0].get('erro') if res else 'sem resposta'}")
    credito = None
    if aquisicao:
        credito = {k: aquisicao.get(k) for k in ("fonte", "id", "titulo", "licenca", "autor", "credito",
                                                  "url_pagina", "precisa_credito")}
        meta = _json_ler(caminho_midia.with_suffix(".json"))
        if meta and meta.get("licenca"):
            (cena_dir / "assets").mkdir(exist_ok=True)
            arquivo_licencas = cena_dir / "assets" / "LICENCAS.json"
            atuais = _json_ler(arquivo_licencas) or {}
            atuais[Path(str(midia_rel)).name] = {**meta, "arquivo": str(midia_rel)}
            arquivo_licencas.write_text(json.dumps(atuais, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"midia": str(midia_rel), "aquisicao": aquisicao, "credito": credito,
            "ffmpeg": res[0].get("resultado"), "erros_aquisicao": erros_aquisicao}


def _produzir_ffmpeg(proj: projeto.Projeto, n: int, ficha: direcao_visual.FichaCena, cena_dir: Path) -> dict:
    """Reserva: usa mídia que já esteja em assets/ ou, no último caso, um cartão com o texto da cena."""
    dados = dict(ficha.dados or {})
    if dados.get("midia"):
        caminho = (cena_dir / str(dados["midia"])).resolve()
        if not caminho.is_file():
            raise ErroMotor(f"mídia da cena não encontrada: {dados['midia']}")
        ops = [{"op": "cena_de_midia", "entrada": str(dados["midia"]), "saida": "render.mp4",
                "duracao_s": ficha.duracao_s, "largura": proj.largura, "altura": proj.altura, "fps": proj.fps,
                "zoom": dados.get("zoom", 0.05)}]
        res = _executar_ffmpeg(cena_dir, ops)
        if not res or not res[0].get("ok"):
            raise ErroMotor(f"FFmpeg não montou a cena: {res[0].get('erro') if res else 'sem resposta'}")
        return {"midia": dados["midia"], "ffmpeg": res[0].get("resultado"), "cartao": False}
    cartao = _cartao_de_texto(proj, ficha, cena_dir / "motor" / f"cartao_{n:02d}.png")
    res = _executar_ffmpeg(cena_dir, [{"op": "cena_de_midia", "entrada": str(cartao.relative_to(cena_dir)),
                                       "saida": "render.mp4",
                                       "duracao_s": ficha.duracao_s, "largura": proj.largura, "altura": proj.altura,
                                       "fps": proj.fps, "zoom": 0.03}])
    if not res or not res[0].get("ok"):
        raise ErroMotor(f"FFmpeg não montou a cena: {res[0].get('erro') if res else 'sem resposta'}")
    return {"cartao": True, "ffmpeg": res[0].get("resultado")}


def _produzir_blender(proj: projeto.Projeto, n: int, ficha: direcao_visual.FichaCena, cena_dir: Path) -> dict:
    motor = motores.obter("blender")
    motor.exigir_instalado()
    cena_3d = (ficha.dados or {}).get("cena_3d")
    if not isinstance(cena_3d, dict):
        raise ErroMotor("a ficha não traz dados.cena_3d para o Blender")
    motor.limpar_cancelamento(cena_dir)
    res = motor.executar(cena_dir, [{"op": "cena_3d", "cena": cena_3d}])
    if not res or not res[0].get("ok"):
        raise ErroMotor(f"cena 3D recusada: {res[0].get('erro') if res else 'sem resposta'}")
    saida = motor.renderizar(cena_dir, largura=proj.largura, altura=proj.altura, duracao_s=ficha.duracao_s,
                             fps=proj.fps, saida="render.mp4")
    info = _json_ler(cena_dir / "motor" / "render_3d.json") or {}
    return {"cena_3d": res[0].get("resultado"), "render": str(saida.name), "info": info}


def _operacoes_da_ficha(ficha: direcao_visual.FichaCena, prefixo: bool = True) -> list[dict]:
    ops = []
    for item in (ficha.dados or {}).get("operacoes") or []:
        if not isinstance(item, dict):
            continue
        if "op" in item:
            ops.append(dict(item))
        elif "comando" in item:
            ops.append({"op": "exec", "comando": item["comando"], "params": item.get("params") or {},
                        **({"salvar": item["salvar"]} if "salvar" in item else {})})
    return ops


def _produzir_effectcraft(proj: projeto.Projeto, n: int, ficha: direcao_visual.FichaCena, cena_dir: Path) -> dict:
    motor = motores.obter("effectcraft")
    motor.exigir_instalado()
    motor.limpar_cancelamento(cena_dir)
    info = motor.criar_projeto(cena_dir, arquivo="motor/cena.ecproj", comp="Main", largura=proj.largura,
                               altura=proj.altura)
    ops = _operacoes_da_ficha(ficha)
    for op in ops:
        op.setdefault("projeto", "motor/cena.ecproj")
        op.setdefault("comp", "Main")
    resultados = motor.executar(cena_dir, ops) if ops else []
    falhou = next((r for r in resultados if not r.get("ok")), None)
    if falhou:
        raise ErroMotor(f"EffectCraft recusou operação: {falhou.get('erro')}")
    saida = motor.renderizar(cena_dir, comp="Main", arquivo_proj="motor/cena.ecproj", saida="render.mp4")
    return {"projeto": info.get("projeto"), "operacoes": len(ops), "render": str(saida.name)}


def _produzir_anicraft(proj: projeto.Projeto, n: int, ficha: direcao_visual.FichaCena, cena_dir: Path) -> dict:
    motor = motores.obter("anicraft")
    motor.exigir_instalado()
    motor.limpar_cancelamento(cena_dir)
    info = motor.criar_projeto(cena_dir, arquivo="motor/cena.anicraft", largura=proj.largura, altura=proj.altura,
                               fps=proj.fps)
    ops = _operacoes_da_ficha(ficha)
    for op in ops:
        op.setdefault("projeto", "motor/cena.anicraft")
    resultados = motor.executar(cena_dir, ops) if ops else []
    falhou = next((r for r in resultados if not r.get("ok")), None)
    if falhou:
        raise ErroMotor(f"AniCraft recusou operação: {falhou.get('erro')}")
    saida = motor.renderizar(cena_dir, arquivo_proj="motor/cena.anicraft", saida="render.mp4", fps=proj.fps)
    return {"projeto": info.get("projeto"), "operacoes": len(ops), "render": str(saida.name)}


def _produzir_hyperframes(proj: projeto.Projeto, n: int, ficha: direcao_visual.FichaCena, cena_dir: Path) -> dict:
    motor = motores.obter("hyperframes")
    motor.exigir_instalado()
    motor.limpar_cancelamento(cena_dir)
    motor.criar_projeto(cena_dir, largura=proj.largura, altura=proj.altura)
    ops = _operacoes_da_ficha(ficha)
    html = (ficha.dados or {}).get("html")
    if html and not any(o.get("op") == "escrever_arquivo" and o.get("arquivo") == "index.html" for o in ops):
        ops.insert(0, {"op": "escrever_arquivo", "arquivo": "index.html", "conteudo": html})
    if not ops:
        raise ErroMotor("a ficha não traz dados.html nem dados.operacoes para o HyperFrames")
    resultados = motor.executar(cena_dir, ops)
    falhou = next((r for r in resultados if not r.get("ok")), None)
    if falhou:
        raise ErroMotor(f"HyperFrames recusou operação: {falhou.get('erro')}")
    saida = motor.renderizar(cena_dir, saida="render.mp4", fps=proj.fps)
    return {"operacoes": len(ops), "render": str(saida.name)}


_PRODUZIR = {
    "arquivo": _produzir_arquivo,
    "blender": _produzir_blender,
    "effectcraft": _produzir_effectcraft,
    "anicraft": _produzir_anicraft,
    "hyperframes": _produzir_hyperframes,
    "ffmpeg": _produzir_ffmpeg,
}


def _produzir_com(proj: projeto.Projeto, n: int, ficha: direcao_visual.FichaCena, motor_nome: str,
                  cena_dir: Path, versao_dir: Path) -> dict:
    saida = cena_dir / "render.mp4"
    if saida.exists():
        saida.unlink()
    info = _PRODUZIR[motor_nome](proj, n, ficha, cena_dir)
    if not saida.is_file():
        raise ErroMotor(f"o motor '{motor_nome}' terminou sem deixar render.mp4")
    shutil.copyfile(saida, versao_dir / "render.mp4")
    folha = _gerar_folha(versao_dir, n, perfil_motor=motor_nome)
    info["folha"] = folha
    return info


def produzir_cena(pid: str, n: int, ficha: dict | None = None, motor: str | None = None,
                  motivo: str = "") -> dict:
    """Produz a cena com o motor da ficha (ou o plano B, se o principal faltar/falhar)."""
    proj = projeto.exigir(pid)
    n = int(n)
    if n < 1:
        raise ValueError("a cena começa em 1")
    if ficha is not None:
        dirigir_cena(pid, n, ficha)
        proj = projeto.exigir(pid)
    ficha_d = proj.ficha(n)
    if ficha_d is None:
        raise ValueError("Cena sem ficha de direção visual: chame dirigir_cena antes de produzir.")
    ficha_obj = direcao_visual.FichaCena.model_validate(ficha_d)
    disponiveis = motores.disponiveis()
    val = direcao_visual.validar(ficha_obj, disponiveis)
    if not val["ok"]:
        raise ValueError("Ficha recusada: " + "; ".join(val["problemas"]))
    pedido = (motor or ficha_obj.motor).strip().lower()
    if pedido not in direcao_visual.MOTORES_CENA:
        raise ValueError(f"Motor desconhecido: {motor!r}. Use um de: {', '.join(direcao_visual.MOTORES_CENA)}")
    cadeia = [pedido, ficha_obj.plano_b, *direcao_visual.MOTORES_POR_LINGUAGEM[ficha_obj.linguagem],
              *direcao_visual.MOTORES_POR_LINGUAGEM["hibrida"], "ffmpeg"]
    candidatos: list[str] = []
    for m in cadeia:
        if m in disponiveis and m not in candidatos:
            candidatos.append(m)
    if not candidatos:
        raise ErroMotor("nenhum motor disponível para produzir a cena")

    versao = proj.nova_versao(n, ficha_obj, motor=pedido, motivo=motivo)
    numero = versao["numero"]
    versao_dir = proj.versao_dir(n, numero)
    cena_dir = proj.cena_dir(n)
    cena_dir.mkdir(parents=True, exist_ok=True)
    tentativas: list[dict] = []
    for candidato in candidatos:
        try:
            info = _produzir_com(proj, n, ficha_obj, candidato, cena_dir, versao_dir)
        except (ErroMotor, MotorNaoInstalado) as e:
            tentativas.append({"motor": candidato, "ok": False, "erro": str(e)[:500]})
            continue
        except Exception as e:  # falha inesperada de motor: registra e tenta o próximo
            tentativas.append({"motor": candidato, "ok": False, "erro": f"{type(e).__name__}: {e}"[:500]})
            continue
        tentativas.append({"motor": candidato, "ok": True})
        rel = {"projeto": proj.id, "cena": n, "versao": numero, "motor": candidato, "motor_pedido": pedido,
               "plano_b": candidato != pedido, "linguagem": ficha_obj.linguagem, "ficha": ficha_obj.model_dump(),
               "tentativas": tentativas, "info": info, "quando": _agora()}
        (versao_dir / "resultado.json").write_text(json.dumps(rel, ensure_ascii=False, indent=2), encoding="utf-8")
        proj.atualizar_versao(n, numero, status="produzida", motor=candidato, plano_b=candidato != pedido,
                              erro="", produzido_em=_agora())
        return {"projeto": proj.id, "cena": n, "versao": numero, "motor": candidato, "motor_pedido": pedido,
                "plano_b": candidato != pedido, "render": str(versao_dir / "render.mp4"),
                "previa": info.get("folha", {}).get("previa"), "folha": info.get("folha", {}).get("folha"),
                "tentativas": tentativas, "info": {k: v for k, v in info.items() if k != "folha"},
                "proximo": "previa_cena (abra a folha de quadros) e avaliar_cena"}

    erro_txt = " | ".join(f"{t['motor']}: {t['erro']}" for t in tentativas)[:1500]
    (versao_dir / "resultado.json").write_text(json.dumps({
        "projeto": proj.id, "cena": n, "versao": numero, "motor_pedido": pedido, "tentativas": tentativas,
        "erro": erro_txt, "quando": _agora()}, ensure_ascii=False, indent=2), encoding="utf-8")
    proj.atualizar_versao(n, numero, status="erro", erro=erro_txt)
    raise ErroMotor(f"Não consegui produzir a cena {n}: {erro_txt}")


def produzir_tudo(pid: str) -> dict:
    """Produz todas as cenas que têm ficha e ainda não foram aprovadas."""
    proj = projeto.exigir(pid)
    feitos, puladas, erros = [], [], []
    for cena in proj.cenas():
        n = int(cena["n"])
        if proj.ficha(n) is None:
            puladas.append({"cena": n, "motivo": "sem ficha"})
            continue
        if cena.get("aprovada") is True:
            puladas.append({"cena": n, "motivo": "já aprovada"})
            continue
        try:
            feitos.append(produzir_cena(pid, n))
        except Exception as e:
            erros.append({"cena": n, "erro": str(e)[:500]})
    return {"projeto": proj.id, "produzidas": feitos, "puladas": puladas, "erros": erros}


# ---------- prévia, folha de quadros e QA visual ----------

def _extrair_quadros(video: Path, destino_pasta: Path, quantidade: int = 6, largura: int = 480) -> list[Path]:
    destino_pasta.mkdir(parents=True, exist_ok=True)
    for velho in destino_pasta.glob("q*.jpg"):
        velho.unlink()
    try:
        info = midia.sondar(video)
        duracao = float(info.get("duracao_s") or 0.0)
    except Exception:
        duracao = 0.0
    if duracao <= 0:
        duracao = 1.0
    quantidade = max(1, int(quantidade))
    quadros: list[Path] = []
    for i in range(quantidade):
        t = max(0.0, min(duracao - 0.1, duracao * (i + 0.5) / quantidade * 0.98))
        arq = destino_pasta / f"q{i + 1}.jpg"
        for segundo in (t, max(0.0, min(t, duracao * 0.5))):
            try:
                midia.ffmpeg("-y", "-ss", f"{segundo:.3f}", "-i", str(video), "-frames:v", "1", "-vf",
                             f"scale={largura}:-2", "-q:v", "4", str(arq), tempo_limite=120)
            except Exception:
                continue
            if arq.is_file() and arq.stat().st_size > 0:
                break
        if arq.is_file() and arq.stat().st_size > 0:
            quadros.append(arq)
    if not quadros:
        raise ErroMotor("não consegui extrair quadros do render para a folha de prévia")
    return quadros


def _gerar_folha(versao_dir: Path, n: int, perfil_motor: str = "", quantidade: int = 6) -> dict:
    from PIL import Image, ImageDraw

    from lampworks import fontes

    video = versao_dir / "render.mp4"
    if not video.is_file():
        raise ErroMotor("a versão ainda não tem render.mp4")
    quadros = _extrair_quadros(video, versao_dir / "quadros", quantidade=quantidade)
    previa = versao_dir / "previa.jpg"
    shutil.copyfile(quadros[len(quadros) // 2], previa)
    amostras = [Image.open(q).convert("RGB") for q in quadros]
    qw, qh = amostras[0].size
    barra = 30
    colunas = 3
    linhas = math.ceil(len(amostras) / colunas)
    folha = Image.new("RGB", (qw * colunas, (qh + barra) * linhas), (12, 12, 12))
    d = ImageDraw.Draw(folha)
    try:
        fonte = fontes.pillow("Montserrat", 15)
    except Exception:
        fonte = None
    for i, img in enumerate(amostras):
        x, y = (i % colunas) * qw, (i // colunas) * (qh + barra)
        folha.paste(img, (x, y))
        rotulo = f"cena {n:02d} · quadro {i + 1}/{len(amostras)}" + (f" · {perfil_motor}" if perfil_motor else "")
        d.text((x + 6, y + qh + 5), rotulo, fill=(230, 230, 230), font=fonte)
    arq = versao_dir / "folha.jpg"
    folha.save(arq, quality=85)
    return {"previa": str(previa), "folha": str(arq), "quadros": [str(q) for q in quadros],
            "criterios": list(CRITERIOS_QA), "criterios_descricao": dict(CRITERIOS_QA_DESCRICAO)}


def previa_cena(pid: str, n: int, versao: int | None = None) -> dict:
    """Devolve (e refaz, se preciso) a prévia e a folha de quadros da versão atual da cena."""
    proj = projeto.exigir(pid)
    n = int(n)
    v = proj.versao(n, versao)
    if v is None:
        raise ValueError(f"A cena {n} ainda não foi produzida.")
    versao_dir = proj.versao_dir(n, int(v["numero"]))
    if not (versao_dir / "render.mp4").is_file():
        raise ValueError(f"A versão {v['numero']} da cena {n} não tem render.mp4 (status: {v.get('status')}).")
    folha = _gerar_folha(versao_dir, n, perfil_motor=str(v.get("motor") or ""))
    av = _json_ler(versao_dir / "avaliacao.json")
    return {"projeto": proj.id, "cena": n, "versao": int(v["numero"]), "motor": v.get("motor"),
            "status": v.get("status"), "render": str(versao_dir / "render.mp4"),
            "previa": folha["previa"], "folha": folha["folha"], "quadros": folha["quadros"],
            "criterios": folha["criterios"], "criterios_descricao": folha["criterios_descricao"],
            "avaliacao": av, "lembrete": "ABRA a folha de quadros e avalie com avaliar_cena; P0/reprovada = nova técnica."}


def avaliar_cena(pid: str, n: int, nota: int, aprovado: bool, problemas: list[str] | None = None,
                 evidencias: list[str] | None = None, criterios: dict | None = None,
                 versao: int | None = None) -> dict:
    """Registra a nota do QA visual da cena (quem olha é o agente ou a pessoa)."""
    proj = projeto.exigir(pid)
    n = int(n)
    if not isinstance(nota, int) or isinstance(nota, bool) or not 0 <= nota <= 10:
        raise ValueError("A nota precisa ser um inteiro de 0 a 10.")
    v = proj.versao(n, versao)
    if v is None:
        raise ValueError(f"A cena {n} ainda não foi produzida.")
    criterios = dict(criterios or {})
    invalidos = [k for k in criterios if k not in CRITERIOS_QA]
    if invalidos:
        raise ValueError(f"Critério desconhecido: {', '.join(invalidos)}. Use: {', '.join(CRITERIOS_QA)}")
    numero = int(v["numero"])
    versao_dir = proj.versao_dir(n, numero)
    av = {"versao": numero, "motor": v.get("motor"), "nota": int(nota), "aprovado": bool(aprovado),
          "problemas": [str(x)[:300] for x in (problemas or [])][:30],
          "evidencias": [str(x)[:300] for x in (evidencias or [])][:30],
          "criterios": {k: str(val)[:200] for k, val in criterios.items()}, "quando": _agora()}
    (versao_dir / "avaliacao.json").write_text(json.dumps(av, ensure_ascii=False, indent=2), encoding="utf-8")
    historico = _json_ler(versao_dir / "avaliacoes.json") or []
    historico.append(av)
    (versao_dir / "avaliacoes.json").write_text(json.dumps(historico, ensure_ascii=False, indent=2), encoding="utf-8")
    proj.atualizar_versao(n, numero, nota=int(nota), aprovada=bool(aprovado),
                          status="aprovada" if aprovado else "reprovada")
    return {**av, "projeto": proj.id, "cena": n, "status": "aprovada" if aprovado else "reprovada",
            "proximo": "montar_no_filmcraft" if aprovado else "reconstruir_cena"}


def reconstruir_cena(pid: str, n: int, linguagem: str | None = None, motor: str | None = None,
                     motivo: str = "", ficha: dict | None = None, dados: dict | None = None) -> dict:
    """Reprovada a cena: escolhe outra técnica/motor, cria uma versão NOVA e compara com a anterior."""
    proj = projeto.exigir(pid)
    n = int(n)
    atual_d = proj.ficha(n)
    if atual_d is None:
        raise ValueError(f"A cena {n} ainda não tem ficha de direção visual.")
    atual = direcao_visual.FichaCena.model_validate(atual_d)
    v_ant = proj.versao(n)
    disponiveis = motores.disponiveis()
    nova_d = dict(atual_d)
    if ficha:
        nova_d.update(ficha)
    if linguagem:
        if linguagem not in direcao_visual.LINGUAGENS:
            raise ValueError(f"linguagem precisa ser uma de: {', '.join(direcao_visual.LINGUAGENS)}")
        nova_d["linguagem"] = linguagem
    if dados:
        nova_d["dados"] = {**(nova_d.get("dados") or {}), **dados}

    if motor:
        motor_novo = motor.strip().lower()
        if motor_novo not in direcao_visual.MOTORES_CENA:
            raise ValueError(f"motor desconhecido: {motor!r}")
        if not linguagem:
            for ling, cadeia in direcao_visual.MOTORES_POR_LINGUAGEM.items():
                if motor_novo in cadeia:
                    nova_d["linguagem"] = ling
                    break
            else:
                raise ValueError(f"o motor {motor_novo!r} não combina com nenhuma linguagem de cena")
    elif linguagem:
        cadeia = direcao_visual.MOTORES_POR_LINGUAGEM[linguagem]
        motor_novo = next((m for m in cadeia if m in disponiveis and m != atual.motor), cadeia[0])
    else:
        motor_novo, ling_nova = _proximo_motor(atual, disponiveis)
        nova_d["linguagem"] = ling_nova
    nova_d["motor"] = motor_novo
    cadeia = direcao_visual.MOTORES_POR_LINGUAGEM[nova_d["linguagem"]]
    plano_b = next((m for m in (atual.plano_b, *cadeia) if m != motor_novo), "ffmpeg")
    if motor_novo == "ffmpeg" and atual.motor == "ffmpeg":
        plano_b = "ffmpeg"
    nova = direcao_visual.FichaCena.model_validate({**nova_d, "plano_b": plano_b})
    val = direcao_visual.validar(nova, disponiveis)
    if not val["ok"]:
        raise ValueError("Nova ficha recusada: " + "; ".join(val["problemas"]))
    res = produzir_cena(pid, n, ficha=nova.model_dump(), motivo=motivo or "reconstrução")
    proj = projeto.exigir(pid)
    comparacao = [{"versao": v.get("numero"), "motor": v.get("motor"), "status": v.get("status"),
                   "nota": v.get("nota"), "aprovada": v.get("aprovada"), "motivo": v.get("motivo", "")}
                  for v in proj.versoes(n)]
    return {"projeto": proj.id, "cena": n, "anterior": ({"versao": v_ant.get("numero"), "motor": v_ant.get("motor"),
                                                          "nota": v_ant.get("nota")} if v_ant else None),
            "nova": res, "comparacao": comparacao,
            "lembrete": "Abra a folha da versão nova (previa_cena) e avalie; compare com a anterior."}


def _proximo_motor(atual: direcao_visual.FichaCena, disponiveis: list[str]) -> tuple[str, str]:
    """Escolhe outra técnica/motor diferente do atual, entre os instalados."""
    cadeia = direcao_visual.MOTORES_POR_LINGUAGEM[atual.linguagem]
    if atual.motor in cadeia:
        for m in cadeia[cadeia.index(atual.motor) + 1:]:
            if m in disponiveis and m != atual.motor:
                return m, atual.linguagem
    alternativas = [
        ("blender", "reconstrucao_3d"), ("effectcraft", "motion_graphics"), ("anicraft", "animacao_2d"),
        ("arquivo", "arquivo"), ("hyperframes", "motion_graphics"), ("ffmpeg", "hibrida"),
    ]
    for m, ling in alternativas:
        if m in disponiveis and m != atual.motor:
            return m, ling
    return "ffmpeg", atual.linguagem


def cancelar_cena(pid: str, n: int) -> dict:
    """Pede para a cena parar antes da próxima operação do motor."""
    proj = projeto.exigir(pid)
    cena_dir = proj.cena_dir(int(n))
    resultados = []
    for motor in motores.todos():
        if (cena_dir / "motor").exists():
            resultados.append(motor.cancelar(cena_dir))
    proj.atualizar_cena(int(n), cancelamento_pedido=_agora())
    return {"projeto": proj.id, "cena": int(n), "cancelado": True}


# ---------- montagem ----------

def _cenas_para_montar(proj: projeto.Projeto) -> list[dict]:
    saida = []
    for cena in proj.cenas():
        n = int(cena["n"])
        v = proj.versao(n)
        if v is None or v.get("status") == "erro":
            # usa a última versão produzida, se existir (não apaga o histórico)
            produzidas = [x for x in proj.versoes(n) if x.get("status") in ("produzida", "aprovada", "reprovada")]
            v = produzidas[-1] if produzidas else None
        if v is None:
            continue
        arq = proj.versao_dir(n, int(v["numero"])) / "render.mp4"
        if not arq.is_file():
            continue
        ficha_d = proj.ficha(n) or {}
        dur = float(ficha_d.get("duracao_s") or 4.0)
        try:
            dur_real = float(midia.sondar(arq).get("duracao_s") or dur)
        except Exception:
            dur_real = dur
        saida.append({"n": n, "versao": int(v["numero"]), "motor": v.get("motor"), "nota": v.get("nota"),
                      "aprovada": v.get("aprovada"), "arquivo": str(arq.relative_to(proj.pasta.resolve())),
                      "duracao_s": round(dur_real, 3)})
    return saida


def montar(pid: str, perfil: str = "padrao", saida: str = "final.mp4", forcar_ffmpeg: bool = False) -> dict:
    """Monta o vídeo final: FilmCraft (se instalado) com plano B automático em FFmpeg."""
    proj = projeto.exigir(pid)
    cenas = _cenas_para_montar(proj)
    if not cenas:
        raise ValueError("Nenhuma cena produzida ainda: produza pelo menos uma cena antes de montar.")
    if Path(saida).name != saida:
        raise ValueError("a saída da montagem precisa ser um nome de arquivo dentro do projeto (ex.: final.mp4)")
    final = proj.pasta / saida
    if final.exists():
        final.unlink()
    erro_fc = None
    usado = None
    if not forcar_ffmpeg and "filmcraft" in motores.disponiveis():
        try:
            fc = motores.obter("filmcraft")
            fcproj = "montagem.fcproj"
            alvo_fc = proj.pasta / fcproj
            if alvo_fc.exists():
                alvo_fc.unlink()
            fc.criar_projeto(proj.pasta, arquivo=fcproj)
            res = fc.executar(proj.pasta, [{"op": "importar", "arquivo": fcproj,
                                            "arquivos": [c["arquivo"] for c in cenas]}])
            if not res or not res[0].get("ok"):
                raise ErroMotor(res[0].get("erro") if res else "import falhou")
            inicio = 0.0
            comandos = []
            for i, c in enumerate(cenas):
                comandos.append({"id": "timeline.place", "params": {
                    "item": i + 1, "track": "V1", "seconds": round(inicio, 3), "duration": c["duracao_s"]}})
                inicio += c["duracao_s"]
            res2 = fc.executar(proj.pasta, [{"op": "executar", "arquivo": fcproj, "comandos": comandos}])
            if not res2 or not res2[0].get("ok"):
                raise ErroMotor(res2[0].get("erro") if res2 else "executar falhou")
            preset = "YouTube 1080p Full HD" if perfil == "youtube" else None
            freq = [{"op": "exportar", "arquivo": fcproj, "saida": saida, **({"preset": preset} if preset else {})}]
            res3 = fc.executar(proj.pasta, freq)
            if not res3 or not res3[0].get("ok") or not final.is_file():
                raise ErroMotor(res3[0].get("erro") if res3 else "export falhou")
            usado = "filmcraft"
            (proj.pasta / "montagem.json").write_text(json.dumps({"motor": "filmcraft", "projeto": fcproj}, indent=2),
                                                      encoding="utf-8")
        except Exception as e:
            erro_fc = f"{type(e).__name__}: {e}"[:600]
    if usado is None:
        ff = motores.obter("ffmpeg")
        ff.limpar_cancelamento(proj.pasta)
        res = ff.executar(proj.pasta, [{"op": "juntar", "entradas": [c["arquivo"] for c in cenas],
                                        "saida": saida, "fps": proj.fps}])
        if not res or not res[0].get("ok") or not final.is_file():
            raise ErroMotor(f"A montagem falhou: {res[0].get('erro') if res else 'sem resposta'}")
        usado = "ffmpeg"
        (proj.pasta / "montagem.json").write_text(json.dumps({
            "motor": "ffmpeg (reserva)", "cenas": [c["arquivo"] for c in cenas],
            "erro_filmcraft": erro_fc}, ensure_ascii=False, indent=2), encoding="utf-8")
    info = {"projeto": proj.id, "final": str(final), "saida": saida, "motor": usado, "perfil": perfil,
            "cenas": cenas, "erro_filmcraft": erro_fc, "quando": _agora(),
            "bytes": final.stat().st_size}
    (proj.pasta / "final.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    proj.registrar_montagem(info)
    return info
