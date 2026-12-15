"""Aprender um Molde (e um estilo) a partir de um vídeo de referência.

Etapas: ffprobe -> PySceneDetect (cortes) -> volume (LUFS) -> 1 quadro por cena
-> faster-whisper (narração) -> IA de visão -> Molde sugerido para o usuário revisar.
Sem a chave do Claude, tudo roda igual e a parte visual é estimada pelos números.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import statistics
import threading
import uuid
from pathlib import Path
from typing import Callable, Literal

from pydantic import BaseModel

from lampworks import estilos, midia, moldes
from lampworks.config import ler_chave, pasta_dados
from lampworks.db import Analise, CustoIA, sessao
from lampworks.provedores import texto

ETAPAS = ["Lendo o vídeo", "Medindo os cortes", "Medindo o volume", "Tirando quadros",
          "Transcrevendo a narração", "Analisando as imagens com IA", "Montando o Molde"]
MAX_QUADROS = 8
EXTENSOES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def pasta_referencias() -> Path:
    p = pasta_dados() / "referencias"
    p.mkdir(exist_ok=True)
    return p


# ---------- Medições ----------

def medir_cenas(caminho: Path, duracao: float) -> list[tuple[float, float]]:
    """Cortes com o PySceneDetect; sem ele (app empacotado), com o filtro 'scene' do FFmpeg."""
    try:
        from scenedetect import ContentDetector, detect
    except ImportError:
        return cenas_ffmpeg(caminho, duracao)
    cenas = [(a.seconds, b.seconds)
             for a, b in detect(str(caminho), ContentDetector(threshold=27.0, min_scene_len=8))]
    return cenas or [(0.0, duracao)]


def cenas_ffmpeg(caminho: Path, duracao: float, limiar: float = 0.3) -> list[tuple[float, float]]:
    import re

    proc = midia.ffmpeg("-i", str(caminho), "-an", "-filter:v", f"select='gt(scene,{limiar})',showinfo",
                        "-f", "null", "-", tempo_limite=1800)
    cortes = [float(t) for t in re.findall(r"pts_time:([\d.]+)", proc.stderr)]
    marcas = [0.0] + [t for t in cortes if 0.25 < t < duracao - 0.25] + [duracao]
    limpas = [marcas[0]]
    for t in marcas[1:]:
        if t - limpas[-1] >= 0.25:  # ignora cortes colados (menos de 8 quadros)
            limpas.append(t)
    if limpas[-1] != duracao:
        limpas[-1] = duracao
    return [(a, b) for a, b in zip(limpas, limpas[1:])] or [(0.0, duracao)]


def tirar_quadros(caminho: Path, cenas: list[tuple[float, float]], destino: Path) -> list[Path]:
    destino.mkdir(parents=True, exist_ok=True)
    passo = max(1, len(cenas) / MAX_QUADROS)
    escolhidas = [cenas[int(i * passo)] for i in range(min(MAX_QUADROS, len(cenas)))]
    quadros = []
    for n, (ini, fim) in enumerate(escolhidas):
        saida = destino / f"quadro_{n:02d}.jpg"
        midia.ffmpeg("-ss", f"{(ini + fim) / 2:.3f}", "-i", str(caminho), "-frames:v", "1",
                     "-vf", "scale='min(512,iw)':-2", "-q:v", "4", str(saida), tempo_limite=60)
        if saida.exists():
            quadros.append(saida)
    return quadros


def cores_dos_quadros(quadros: list[Path], quantidade: int = 4) -> tuple[list[str], float]:
    """Paleta dominante e saturação média (0 a 1) dos quadros."""
    from PIL import Image

    if not quadros:
        return [], 0.5
    miniaturas = [Image.open(q).convert("RGB").resize((96, 54)) for q in quadros]
    mosaico = Image.new("RGB", (96, 54 * len(miniaturas)))
    for i, m in enumerate(miniaturas):
        mosaico.paste(m, (0, 54 * i))
    import numpy as np

    saturacao = float(np.asarray(mosaico.convert("HSV").getchannel("S")).mean()) / 255
    reduzida = mosaico.quantize(colors=quantidade * 2, method=Image.Quantize.MEDIANCUT)
    paleta = reduzida.getpalette() or []
    contagem = sorted(reduzida.getcolors() or [], reverse=True)
    cores = []
    for _, idx in contagem:
        r, g, b = paleta[idx * 3: idx * 3 + 3]
        hexa = f"#{r:02X}{g:02X}{b:02X}"
        if hexa not in cores:
            cores.append(hexa)
    return cores[:quantidade], round(saturacao, 3)


def transcrever(caminho: Path) -> dict:
    """Transcreve com faster-whisper. Na 1ª vez baixa o modelo (cerca de 150 MB)."""
    try:
        from faster_whisper import WhisperModel

        nome = ler_chave("LAMPWORKS_WHISPER_MODELO") or "base"
        modelo = WhisperModel(nome, device="cpu", compute_type="int8",
                              download_root=str(pasta_dados() / "modelos"))
        segmentos, info = modelo.transcribe(str(caminho), vad_filter=True)
        partes = [s.text.strip() for s in segmentos]
        return {"texto": " ".join(p for p in partes if p), "idioma": info.language}
    except Exception as e:  # sem internet para baixar o modelo, áudio estranho etc.
        nome_erro = f"{type(e).__module__}.{type(e).__name__}".lower()
        if any(p in nome_erro for p in ("huggingface", "proxy", "connection", "timeout", "requests", "http")):
            return {"erro": "Não deu para baixar o modelo de transcrição (cerca de 150 MB). Confira sua internet."}
        return {"erro": f"Não deu para transcrever a narração ({type(e).__name__})."}


# ---------- IA de visão ----------

class DescricaoVisual(BaseModel):
    tipo_imagem: str
    movimento_camera: str
    legendas: str
    cores: str
    transicoes: str
    narracao: str


class SugestaoIA(BaseModel):
    descricao: DescricaoVisual
    nome_canal_sugerido: str
    nicho: str
    publico: str
    tom_voz: str
    estilo_edicao: str
    blocos: int
    final: Literal["loop", "cta"]
    clima_musica: str
    legenda_posicao: Literal["topo", "centro", "baixo"]
    legenda_caixa_alta: bool
    movimento: Literal["zoom_in", "zoom_out", "pan_esquerda", "pan_direita", "tremor", "alternar", "nenhum"]
    transicoes: list[str]
    thumb_elemento: Literal["rosto", "objeto", "cena"]


SISTEMA = (
    "Você analisa vídeos de canais faceless do YouTube para descobrir o ESTILO deles "
    "(edição, ritmo, legendas, narração), nunca para copiar o conteúdo. Recebe quadros do vídeo, "
    "medidas técnicas e a transcrição. Descreva o que vê de forma objetiva e preencha o perfil "
    "do canal. Escreva em português do Brasil."
)


def _pedido(metricas: dict, transcricao: str) -> str:
    catalogo = "\n".join(f"- {e.slug}: {e.descricao}" for e in estilos.listar() if not e.personalizado)
    return (
        f"Medidas do vídeo: {json.dumps(metricas, ensure_ascii=False)}\n\n"
        f"Transcrição (trecho): {transcricao[:4000] or '(sem narração)'}\n\n"
        f"Escolha em estilo_edicao o slug mais parecido desta lista:\n{catalogo}\n\n"
        f"Em transicoes use só nomes desta lista: {', '.join(sorted(estilos.TRANSICOES))}.\n"
        "Os quadros acima são 1 por cena, em ordem."
    )


def _estimar_sem_ia(metricas: dict, saturacao: float) -> SugestaoIA:
    media = metricas["duracao_media_cena_s"]
    if saturacao < 0.08:
        estilo = "cartoon-1930"
    elif media < 2.5:
        estilo = "dinamico"
    elif media > 4.5:
        estilo = "documentario"
    else:
        estilo = "3d"
    return SugestaoIA(
        descricao=DescricaoVisual(
            tipo_imagem="(estimado sem IA)", movimento_camera="(estimado sem IA)",
            legendas="(estimado sem IA)", cores=f"saturação média {saturacao:.0%}",
            transicoes=f"{metricas['cortes_por_minuto']} cortes por minuto",
            narracao=(f"{metricas['palavras_por_minuto']} palavras por minuto"
                      if metricas.get("palavras_por_minuto") else "sem narração detectada")),
        nome_canal_sugerido="", nicho="", publico="", tom_voz="curioso, direto e animado",
        estilo_edicao=estilo, blocos=3 if metricas["formato"] == "short" else 6,
        final="loop" if metricas["formato"] == "short" else "cta", clima_musica="curiosa e animada",
        legenda_posicao="centro" if metricas["formato"] == "short" else "baixo",
        legenda_caixa_alta=True, movimento="alternar" if media < 3 else "zoom_in",
        transicoes=[], thumb_elemento="objeto")


# ---------- Pipeline ----------

def analisar(caminho: Path, pasta_quadros: Path,
             avisar: Callable[[str], None] = lambda etapa: None, nome: str = "") -> dict:
    """Analisa o vídeo e devolve métricas, descrição, Molde e estilo sugeridos."""
    avisos: list[str] = []
    avisar(ETAPAS[0])
    info = midia.sondar(caminho)
    duracao = info["duracao_s"]
    if duracao <= 0:
        raise midia.ErroMidia("Não deu para ler a duração do vídeo.")

    avisar(ETAPAS[1])
    cenas = medir_cenas(caminho, duracao)
    duracoes = [max(0.01, b - a) for a, b in cenas]

    avisar(ETAPAS[2])
    lufs = loudness_seguro(caminho) if info["tem_audio"] else None

    avisar(ETAPAS[3])
    quadros = tirar_quadros(caminho, cenas, pasta_quadros)
    paleta, saturacao = cores_dos_quadros(quadros)

    avisar(ETAPAS[4])
    transcricao = transcrever(caminho) if info["tem_audio"] else {"texto": "", "idioma": None}
    if "erro" in transcricao:
        avisos.append(transcricao["erro"] + " O Molde foi montado sem ela.")
        transcricao = {"texto": "", "idioma": None}
    palavras = len(transcricao["texto"].split())

    vertical = info["altura"] > info["largura"]
    metricas = {
        "duracao_s": round(duracao, 1), "largura": info["largura"], "altura": info["altura"],
        "fps": info["fps"], "formato": "short" if vertical and duracao <= 180 else "longo",
        "cenas": len(cenas), "duracao_media_cena_s": round(statistics.mean(duracoes), 2),
        "cortes_por_minuto": round(len(cenas) / (duracao / 60), 1),
        "volume_lufs": lufs, "tem_audio": info["tem_audio"],
        "palavras_por_minuto": round(palavras / (duracao / 60)) if palavras else None,
        "idioma_detectado": transcricao["idioma"], "saturacao_media": saturacao,
    }

    avisar(ETAPAS[5])
    custo = 0.0
    if texto.provedor_disponivel() and quadros:
        imagens = [q.read_bytes() for q in quadros]
        try:
            resp = asyncio.run(texto.gerar_estruturado(
                SISTEMA, _pedido(metricas, transcricao["texto"]), SugestaoIA,
                nivel="barato", esforco="low", imagens=imagens))
            sugestao, custo = resp.dados, resp.custo_brl
            with sessao() as s:
                s.add(CustoIA(provedor=resp.provedor, tarefa="visao:referencia", valor_brl=custo))
                s.commit()
        except (texto.ErroIA, texto.SemProvedor) as e:
            avisos.append(f"{e} A parte visual foi estimada pelos números.")
            sugestao = _estimar_sem_ia(metricas, saturacao)
    else:
        avisos.append("A parte visual foi estimada pelos números. No modo agente, o Hermes pode olhar os quadros "
                      "e completar o Molde." if texto.modo_ia() == "agente" else
                      "Sem a chave do Claude, a parte visual foi estimada pelos números.")
        sugestao = _estimar_sem_ia(metricas, saturacao)

    avisar(ETAPAS[6])
    molde, estilo = montar(metricas, sugestao, paleta, nome_arquivo=nome or caminho.stem)
    return {"metricas": metricas, "descricao": sugestao.descricao.model_dump(),
            "molde": json.loads(molde.model_dump_json()), "estilo": estilos.para_dict(estilo),
            "avisos": avisos, "custo_brl": custo, "quadros": [q.name for q in quadros],
            "transcricao": transcricao["texto"][:2000]}


def loudness_seguro(caminho: Path) -> float | None:
    try:
        valor = midia.loudness(caminho)
    except midia.ErroMidia:
        return None
    return None if valor is None or valor < -70 else round(valor, 1)


def montar(metricas: dict, sug: SugestaoIA, paleta: list[str],
           nome_arquivo: str = "") -> tuple[moldes.MoldeDados, estilos.EstiloPacote]:
    """Junta medidas + sugestão num Molde válido e num estilo aprendido."""
    base = estilos.obter(sug.estilo_edicao) or estilos.obter("dinamico")
    idioma = metricas.get("idioma_detectado") if metricas.get("idioma_detectado") in moldes.VOZES_PADRAO else "pt"
    formato = metricas["formato"]
    duracao = int(round(metricas["duracao_s"]))
    duracao = min(max(duracao, 10), 180 if formato == "short" else 3600)
    nome = (sug.nome_canal_sugerido or nome_arquivo or "Canal novo").strip()[:80]
    paleta_final = (paleta or base.paleta)[:5]

    media = metricas["duracao_media_cena_s"]
    transicoes = [t for t in sug.transicoes if t in estilos.TRANSICOES] or base.transicoes
    estilo = base.model_copy(update={
        "slug": estilos.slug_de(f"{nome}-ref"),
        "nome": f"Aprendido: {nome}"[:60],
        "descricao": f"{sug.descricao.tipo_imagem}. {sug.descricao.movimento_camera}."[:300],
        "duracao_cena": (round(max(0.8, media * 0.7), 2), round(max(1.2, media * 1.3), 2)),
        "transicoes": transicoes[:4],
        "movimento": estilos.MovimentoCfg(tipo=sug.movimento, intensidade=base.movimento.intensidade or 0.15),
        "paleta": paleta_final,
        "legenda": base.legenda.model_copy(update={"posicao": sug.legenda_posicao,
                                                   "caixa_alta": sug.legenda_caixa_alta}),
        "personalizado": True,
    })
    estilo = estilos.EstiloPacote.model_validate(estilo.model_dump())

    molde = moldes.padrao(
        nome, idioma, nicho=sug.nicho[:120], publico=sug.publico[:200],
        tom_voz=(sug.tom_voz or "curioso, direto e animado")[:200], formato=formato,
        duracao_alvo_s=duracao,
        estrutura=moldes.Estrutura(gancho_3s=True, blocos=min(max(sug.blocos, 1), 12), final=sug.final),
        estilo_edicao=base.slug, paleta=paleta_final,
        legenda=moldes.LegendaMolde(fonte=base.fonte, posicao=sug.legenda_posicao,
                                    caixa_alta=sug.legenda_caixa_alta),
        clima_musica=(sug.clima_musica or "curiosa e animada")[:120],
        # Texto de thumbnail precisa de contraste: amarelo e branco, não a paleta do vídeo.
        thumbnail=moldes.RegrasThumb(elemento=sug.thumb_elemento),
    )
    return molde, estilo


# ---------- Tarefa em segundo plano ----------

def iniciar(caminho_origem: Path, nome_original: str = "", copiar: bool = True,
            em_segundo_plano: bool = True) -> int:
    """Registra a análise e roda numa thread (a tela acompanha o progresso)."""
    if caminho_origem.suffix.lower() not in EXTENSOES:
        raise ValueError("Formato não suportado. Envie MP4, MOV, MKV, WEBM, AVI ou M4V.")
    if copiar:
        destino = pasta_referencias() / f"{uuid.uuid4().hex}{caminho_origem.suffix.lower()}"
        shutil.copyfile(caminho_origem, destino)
    else:
        destino = caminho_origem
    with sessao() as s:
        a = Analise(arquivo=str(destino), nome_original=nome_original or caminho_origem.name)
        s.add(a)
        s.commit()
        s.refresh(a)
        analise_id = a.id
    if em_segundo_plano:
        threading.Thread(target=executar, args=(analise_id,), daemon=True).start()
    else:
        executar(analise_id)
    return analise_id


def _atualizar(analise_id: int, **campos) -> None:
    with sessao() as s:
        a = s.get(Analise, analise_id)
        for k, v in campos.items():
            setattr(a, k, v)
        s.add(a)
        s.commit()


def executar(analise_id: int) -> None:
    with sessao() as s:
        a = s.get(Analise, analise_id)
        arquivo, nome = Path(a.arquivo), Path(a.nome_original).stem
    _atualizar(analise_id, status="processando")
    try:
        resultado = analisar(arquivo, pasta_quadros(analise_id),
                             avisar=lambda etapa: _atualizar(analise_id, etapa=etapa), nome=nome)
        _atualizar(analise_id, status="pronta", etapa="Pronto", resultado=json.dumps(resultado))
    except Exception as e:  # mostra o erro na tela em vez de travar
        msg = str(e) if isinstance(e, (midia.ErroMidia, ValueError)) else f"Erro inesperado: {type(e).__name__}: {e}"
        _atualizar(analise_id, status="erro", erro=msg)


def recentes(quantidade: int = 8) -> list[Analise]:
    from sqlmodel import col, select

    with sessao() as s:
        return list(s.exec(select(Analise).order_by(col(Analise.id).desc()).limit(quantidade)))


def pasta_quadros(analise_id: int) -> Path:
    return pasta_referencias() / f"analise_{analise_id}"


def obter(analise_id: int) -> Analise | None:
    with sessao() as s:
        return s.get(Analise, analise_id)


def resultado(analise_id: int) -> dict | None:
    a = obter(analise_id)
    return json.loads(a.resultado) if a and a.status == "pronta" and a.resultado else None


def para_agente(analise_id: int) -> dict:
    """Resultado da análise com o caminho completo dos quadros, para o agente olhar as imagens."""
    a = obter(analise_id)
    if a is None:
        raise ValueError("Análise não encontrada.")
    if a.status != "pronta":
        return {"analise_id": analise_id, "status": a.status, "erro": a.erro}
    res = resultado(analise_id)
    return {"analise_id": analise_id, "status": "pronta", "metricas": res["metricas"],
            "transcricao": res["transcricao"], "molde_sugerido": res["molde"],
            "quadros": [str(pasta_quadros(analise_id) / q) for q in res["quadros"]],
            "estilos_disponiveis": [e.slug for e in estilos.listar() if not e.personalizado],
            "depois": ("Olhe os quadros, decida nicho, público, tom de voz, estilo_edicao, legenda e thumbnail, "
                       "e salve com criar_molde_da_analise(analise_id, campos).")}


def salvar_molde(analise_id: int, dados: moldes.MoldeDados, usar_estilo_aprendido: bool):
    """Salva o Molde revisado. Opcionalmente cria o estilo aprendido e usa ele."""
    if usar_estilo_aprendido:
        res = resultado(analise_id)
        if res is None:
            raise ValueError("Análise não encontrada ou ainda não terminou.")
        novo = estilos.salvar_personalizado(estilos.EstiloPacote.model_validate(res["estilo"]))
        dados = dados.model_copy(update={"estilo_edicao": novo.slug})
    return moldes.criar(dados)
