"""Módulo 3 — Produção: transforma ideia + Molde em vídeo pronto, em 10 etapas.

Cada etapa grava o resultado na pasta do vídeo. Se parar no meio, a próxima rodada
continua de onde parou (etapas com arquivo pronto são puladas).
"""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

import httpx
from sqlmodel import col, select

from lampworks import estilos, moldes
from lampworks.config import ler_chave, pasta_dados
from lampworks.db import CustoIA, Ideia, Producao, agora, sessao
from lampworks.producao import checagem, legendas, montagem, roteiro, thumbnail, visuais, voz
from lampworks.provedores import texto

ETAPAS = ["Roteiro", "Revisão", "Voz", "Tempos", "Visuais", "Montagem", "Render",
          "Thumbnail", "Metadados", "Checagem"]


class ErroProducao(Exception):
    pass


# ---------- Criar ----------

def criar(molde_id: int, tema: str = "", ideia_id: int | None = None, demo: bool = False,
          origem_id: int | None = None, idioma: str | None = None, auto_agendar: bool = False,
          roteiro_pronto: "roteiro.Roteiro | None" = None,
          metadados_prontos: "roteiro.Metadados | None" = None) -> Producao:
    """Põe um vídeo na fila. Com roteiro_pronto (modo agente), nenhuma IA paga é chamada."""
    m = moldes.obter(molde_id)
    if m is None:
        raise ValueError("Molde não encontrado.")
    dados = moldes.dados_de(m)
    if roteiro_pronto is not None:
        alvo = dados if not idioma or idioma == dados.idioma else dados.model_copy(update={"idioma": idioma})
        problemas = roteiro.checar_local(alvo, roteiro_pronto) + _checar_imagens(roteiro_pronto)
        if problemas:
            raise ValueError("Roteiro recusado: " + "; ".join(problemas))
        tema = tema or roteiro_pronto.titulo
    with sessao() as s:
        gancho = ""
        if ideia_id is not None:
            ideia = s.get(Ideia, ideia_id)
            if ideia is None:
                raise ValueError("Ideia não encontrada.")
            tema = tema or ideia.titulo
            gancho = ideia.gancho
            ideia.status, ideia.molde_id = "em_producao", molde_id
            s.add(ideia)
        if not tema.strip() and not demo:
            raise ValueError("Escolha uma ideia ou escreva um tema.")
        p = Producao(molde_id=molde_id, ideia_id=ideia_id, tema=(tema or "Demonstração").strip()[:300],
                     idioma=idioma or dados.idioma, demo=demo, origem_id=origem_id, auto_agendar=auto_agendar,
                     titulo=(tema or "Vídeo de demonstração")[:120])
        s.add(p)
        s.commit()
        s.refresh(p)
        p.pasta = str(_pasta_nova(p.id, p.titulo))
        s.add(p)
        s.commit()
        s.refresh(p)
        if gancho:
            (Path(p.pasta) / "gancho.txt").write_text(gancho, encoding="utf-8")
        if roteiro_pronto is not None:
            pasta = Path(p.pasta)
            _gravar(pasta / "roteiro_bruto.json", roteiro_pronto)
            _gravar(pasta / "roteiro.json", roteiro_pronto)
            _gravar(pasta / "revisao.json", {"problemas_corrigidos": [], "autor": "agente"})
            if metadados_prontos is not None:
                _gravar(pasta / "metadados_agente.json", metadados_prontos)
            p.titulo = roteiro_pronto.titulo[:120]
            s.add(p)
            s.commit()
            s.refresh(p)
        return p


def _checar_imagens(rot: "roteiro.Roteiro") -> list[str]:
    from PIL import Image

    problemas = []
    caminhos = [(f"cena {k + 1}", c.imagem) for k, c in enumerate(rot.cenas) if c.imagem]
    if rot.imagem_thumb:
        caminhos.append(("thumbnail", rot.imagem_thumb))
    for onde, caminho in caminhos:
        try:
            with Image.open(Path(caminho).expanduser()) as img:
                img.verify()
        except Exception:
            problemas.append(f"imagem da {onde} não abre: {caminho}")
    return problemas


def _pasta_nova(pid: int, titulo: str) -> Path:
    pasta = pasta_dados() / "videos" / f"{pid:05d}-{estilos.slug_de(titulo)[:30]}"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def obter(pid: int) -> Producao | None:
    with sessao() as s:
        return s.get(Producao, pid)


def listar(limite: int = 100) -> list[Producao]:
    with sessao() as s:
        return list(s.exec(select(Producao).order_by(col(Producao.id).desc()).limit(limite)))


def _atualizar(pid: int, **campos) -> None:
    with sessao() as s:
        p = s.get(Producao, pid)
        for k, v in campos.items():
            setattr(p, k, v)
        p.atualizado_em = agora()
        s.add(p)
        s.commit()


def _custo(pid: int, provedor: str, tarefa: str, valor: float) -> None:
    if valor <= 0:
        return
    with sessao() as s:
        s.add(CustoIA(producao_id=pid, provedor=provedor, tarefa=tarefa, valor_brl=valor))
        p = s.get(Producao, pid)
        p.custo_brl = round(p.custo_brl + valor, 6)
        s.add(p)
        s.commit()


def _ler(caminho: Path, modelo):
    return modelo.model_validate_json(caminho.read_text(encoding="utf-8"))


def _gravar(caminho: Path, obj) -> None:
    caminho.write_text(obj.model_dump_json(indent=2) if hasattr(obj, "model_dump_json")
                       else json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _molde_do_video(p: Producao) -> moldes.MoldeDados:
    """Molde do canal; para canal irmão, troca idioma, nome e voz."""
    dados = moldes.dados_de(moldes.obter(p.molde_id))
    if p.idioma == dados.idioma:
        return dados
    irmao = next((c for c in dados.canais_irmaos if c.idioma == p.idioma), None)
    voz_ = dados.voz.model_copy(update={"voz": irmao.voz} if irmao and irmao.voz else
                                {"provedor": "edge", "voz": moldes.VOZES_PADRAO.get(p.idioma, "en-US-GuyNeural")})
    return dados.model_copy(update={"idioma": p.idioma, "voz": voz_,
                                    "nome_canal": irmao.nome_canal if irmao else dados.nome_canal,
                                    "canais_irmaos": []})


def _usar_ia(p: Producao) -> bool:
    return not p.demo and texto.provedor_disponivel() is not None


# ---------- Executar ----------

def executar(pid: int, qualidade: str | None = None, usar_whisper: bool = True) -> Producao:
    """Roda (ou retoma) todas as etapas de um vídeo. Erros ficam gravados no vídeo."""
    p = obter(pid)
    if p is None:
        raise ValueError("Produção não encontrada.")
    qualidade = qualidade or ler_chave("LAMPWORKS_QUALIDADE") or "final"
    _atualizar(pid, status="produzindo", erro="")
    try:
        asyncio.run(_pipeline(pid, qualidade, usar_whisper))
        if obter(pid).auto_agendar:
            _agendar_sozinho(pid)
    except Exception as e:
        mensagem = str(e) if isinstance(e, (ErroProducao, voz.ErroVoz, texto.ErroIA, texto.SemProvedor,
                                            ValueError)) else f"{type(e).__name__}: {e}"
        if "FFmpeg" in mensagem or type(e).__name__ == "ErroMidia":
            mensagem = f"Falha na montagem do vídeo. {mensagem}"
        _atualizar(pid, status="erro", erro=mensagem[:2000])
    return obter(pid)


async def _pipeline(pid: int, qualidade: str, usar_whisper: bool) -> None:
    p = obter(pid)
    pasta = Path(p.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    m = _molde_do_video(p)
    estilo = estilos.obter(m.estilo_edicao) or estilos.obter("dinamico")
    largura, altura = montagem.resolucao(m.formato, qualidade)

    # 1. Roteiro
    bruto = pasta / "roteiro_bruto.json"
    if not bruto.exists():
        _atualizar(pid, etapa=ETAPAS[0])
        if not p.demo and texto.provedor_disponivel() is None:
            if texto.modo_ia() == "agente":
                raise ErroProducao(texto.MENSAGEM_AGENTE)
            raise ErroProducao("Cole a chave do Claude em Configurações para produzir (ou use o vídeo de demonstração).")
        if p.origem_id is not None:
            origem = obter(p.origem_id)
            orig = _ler(Path(origem.pasta) / "roteiro.json", roteiro.Roteiro)
            if _usar_ia(p):
                r = await roteiro.adaptar(orig, p.idioma, m.nome_canal)
                _custo(pid, r.provedor, "texto:adaptar", r.custo_brl)
                rot = r.dados
            else:
                rot = roteiro.roteiro_demo(m)
        elif _usar_ia(p):
            gancho_arq = pasta / "gancho.txt"
            r = await roteiro.gerar(m, p.tema, gancho_arq.read_text(encoding="utf-8") if gancho_arq.exists() else "")
            _custo(pid, r.provedor, "texto:roteiro", r.custo_brl)
            rot = r.dados
        else:
            rot = roteiro.roteiro_demo(m)
        _gravar(bruto, rot)
        if p.origem_id is None and (p.demo or _usar_ia(p)):
            _criar_irmaos(p, m)  # no modo agente, o agente produz cada idioma com o roteiro dele

    # 2. Revisão
    final = pasta / "roteiro.json"
    if not final.exists():
        _atualizar(pid, etapa=ETAPAS[1])
        rot = _ler(bruto, roteiro.Roteiro)
        problemas: list[str] = []
        if _usar_ia(p):
            r = await roteiro.revisar(m, rot)
            _custo(pid, r.provedor, "texto:revisao", r.custo_brl)
            problemas = r.dados.problemas
            if not r.dados.aprovado and r.dados.roteiro.cenas:
                rot = r.dados.roteiro
        locais = roteiro.checar_local(m, rot)
        if locais:
            raise ErroProducao("O roteiro não passou na revisão: " + "; ".join(locais))
        _gravar(pasta / "revisao.json", {"problemas_corrigidos": problemas})
        _gravar(final, rot)
        _atualizar(pid, titulo=rot.titulo[:120])
    rot = _ler(final, roteiro.Roteiro)
    n = len(rot.cenas)

    async with httpx.AsyncClient(timeout=60) as cliente:
        # 3. Voz
        pasta_voz = pasta / "voz"
        pasta_voz.mkdir(exist_ok=True)
        falas: list[voz.Fala] = []
        provedor = ler_chave("LAMPWORKS_VOZ_FORCADA") or m.voz.provedor
        for k, cena in enumerate(rot.cenas):
            info = pasta_voz / f"cena_{k:02d}.json"
            if info.exists():
                d = json.loads(info.read_text(encoding="utf-8"))
                falas.append(voz.Fala(Path(d["arquivo"]), d["duracao"],
                                      [voz.Palavra(**x) for x in d["palavras"]], d["provedor"]))
                continue
            _atualizar(pid, etapa=f"{ETAPAS[2]} ({k + 1}/{n})")
            f = await voz.falar(cena.narracao, provedor, m.voz.voz, m.idioma, m.voz.velocidade,
                                pasta_voz / f"cena_{k:02d}.mp3", cliente)
            _custo(pid, f.provedor, "voz", f.custo_brl)
            info.write_text(json.dumps({"arquivo": str(f.arquivo), "duracao": f.duracao, "provedor": f.provedor,
                                        "palavras": [x.__dict__ for x in f.palavras]}), encoding="utf-8")
            falas.append(f)

        # 4. Tempos
        pasta_t = pasta / "tempos"
        pasta_t.mkdir(exist_ok=True)
        tempos: list[list[voz.Palavra]] = []
        for k, (cena, f) in enumerate(zip(rot.cenas, falas)):
            arq = pasta_t / f"cena_{k:02d}.json"
            if not arq.exists():
                _atualizar(pid, etapa=f"{ETAPAS[3]} ({k + 1}/{n})")
                palavras, fonte = voz.alinhar(cena.narracao, f, usar_whisper)
                voz.salvar_tempos(arq, palavras, fonte)
            tempos.append(voz.ler_tempos(arq))

        # 5. Visuais
        pasta_vis = pasta / "visuais"
        pasta_vis.mkdir(exist_ok=True)
        creditos_arq = pasta_vis / "creditos.json"
        creditos = json.loads(creditos_arq.read_text(encoding="utf-8")) if creditos_arq.exists() else {}
        usados: set = set(creditos.get("_usados", []))
        imagens: list[Path] = []
        for k, cena in enumerate(rot.cenas):
            destino = pasta_vis / f"cena_{k:02d}.jpg"
            if not destino.exists():
                _atualizar(pid, etapa=f"{ETAPAS[4]} ({k + 1}/{n})")
                if cena.imagem and Path(cena.imagem).expanduser().is_file():
                    v = visuais.do_agente(Path(cena.imagem).expanduser(), destino)
                else:
                    v = await visuais.obter(cena, estilo, largura, altura, k, destino, usados, cliente,
                                            m.legenda.posicao)
                if v.arquivo != destino:
                    shutil.copyfile(v.arquivo, destino)
                _custo(pid, v.fonte, "imagem", v.custo_brl)
                creditos[str(k)] = {"fonte": v.fonte, "credito": v.credito}
                creditos["_usados"] = sorted(usados)
                creditos_arq.write_text(json.dumps(creditos, ensure_ascii=False), encoding="utf-8")
            imagens.append(destino)

    # 6. Montagem (cenas com estilo + legendas)
    td = min(estilo.duracao_transicao, 0.6)
    durs, inicios, total = montagem.linha_do_tempo([f.duracao for f in falas], td)
    pasta_c = pasta / "cenas"
    pasta_c.mkdir(exist_ok=True)
    clipes = []
    for k, (img, d) in enumerate(zip(imagens, durs)):
        clipe = pasta_c / f"cena_{k:02d}.mp4"
        if not clipe.exists():
            _atualizar(pid, etapa=f"{ETAPAS[5]} ({k + 1}/{n})")
            parcial = clipe.with_suffix(".tmp.mp4")
            montagem.render_cena(img, estilo, largura, altura, d, k, parcial)
            parcial.rename(clipe)
        clipes.append(clipe)
    cfg = legendas.config(estilo, m, altura, largura)
    ass = pasta / "legendas.ass"
    info_leg = legendas.gerar_ass([(ini + montagem.ENTRADA, t) for ini, t in zip(inicios, tempos)],
                                  cfg, largura, altura, ass)

    # 7. Render
    video = pasta / "video.mp4"
    if not video.exists():
        _atualizar(pid, etapa=ETAPAS[6])
        mudo = montagem.juntar_video(clipes, durs, estilo, td, ass if cfg.animacao != "nenhuma" else None,
                                     pasta / "video_mudo.mp4")
        sfx = inicios[1:] if estilo.efeitos_sonoros else []
        musica = montagem.escolher_musica(m.clima_musica, f"{pid}-{p.tema}")
        audio = montagem.trilha([f.arquivo for f in falas], inicios, total, musica, sfx, pasta / "audio.m4a")
        parcial = pasta / "video.tmp.mp4"
        montagem.juntar_audio_video(mudo, audio, parcial)
        parcial.rename(video)
        _gravar(pasta / "trilha.json", {"musica": musica.name if musica else None, "efeitos": len(sfx)})

    # 8. Thumbnail
    if not (pasta / "thumb_2.jpg").exists():
        _atualizar(pid, etapa=ETAPAS[7])
        texto_thumb = roteiro.ajustar_thumb(rot.texto_thumb or rot.titulo, m.thumbnail.max_palavras)
        base_thumb = list(imagens)
        if rot.imagem_thumb and Path(rot.imagem_thumb).expanduser().is_file():
            base_thumb = [Path(rot.imagem_thumb).expanduser()] + base_thumb
        thumbnail.gerar(base_thumb, texto_thumb, m.thumbnail.cores, m.legenda.fonte or "Anton", pasta)

    # 9. Metadados
    meta_arq = pasta / "metadados.json"
    if not meta_arq.exists():
        _atualizar(pid, etapa=ETAPAS[8])
        do_agente = pasta / "metadados_agente.json"
        if do_agente.exists():
            meta = _ler(do_agente, roteiro.Metadados)
        elif _usar_ia(p):
            r = await roteiro.metadados(m, rot)
            _custo(pid, r.provedor, "texto:metadados", r.custo_brl)
            meta = r.dados
        elif p.demo:
            meta = roteiro.metadados_demo(m, rot)
        else:
            meta = roteiro.metadados_basicos(m, rot)
        _gravar(meta_arq, _completar_metadados(meta, m, rot, inicios, creditos))

    # 10. Checagem
    _atualizar(pid, etapa=ETAPAS[9])
    resultado = checagem.checar(video, m.duracao_alvo_s, m.formato, info_leg["cabe_na_tela"])
    _gravar(pasta / "checagem.json", resultado)
    if not resultado["ok"]:
        falhas = [f"{i['nome']}: {i['detalhe']}" for i in resultado["itens"] if not i["ok"] and i["grave"]]
        _atualizar(pid, duracao_s=resultado["duracao_s"])
        raise ErroProducao("A checagem final encontrou problemas: " + "; ".join(falhas))
    _atualizar(pid, status="pronto", etapa="Pronto", duracao_s=resultado["duracao_s"])
    if p.ideia_id:
        with sessao() as s:
            ideia = s.get(Ideia, p.ideia_id)
            if ideia:
                ideia.status = "produzida"
                s.add(ideia)
                s.commit()


def _agendar_sozinho(pid: int) -> None:
    """Piloto automático: assim que fica pronto, vai para a fila de publicação."""
    from lampworks import trabalhos, upload

    try:
        upload.agendar(pid)
        trabalhos.iniciar_tudo()
    except upload.ErroUpload as e:
        _atualizar(pid, etapa=f"Pronto (não agendou: {e})"[:300])


def _completar_metadados(meta: roteiro.Metadados, m: moldes.MoldeDados, rot: roteiro.Roteiro,
                         inicios: list[float], creditos: dict) -> dict:
    descricao = meta.descricao.strip()
    if m.formato == "longo":
        caps = roteiro.capitulos(rot.cenas, inicios)
        if caps:
            descricao += "\n\n" + caps
    if m.produto or m.link_afiliado:
        descricao += "\n\n" + " ".join(x for x in (m.produto, m.link_afiliado) if x)
    fontes_vis = {v.get("fonte") for k, v in creditos.items() if k != "_usados"}
    # imagem do agente pode ser gerada por IA: na dúvida, marca como sintética
    fontes_vis = {"ia" if f == "agente" else f for f in fontes_vis}
    nomes = sorted({v["credito"] for k, v in creditos.items()
                    if k != "_usados" and v.get("fonte") in ("pexels", "pixabay")})
    if nomes:
        descricao += "\n\nImagens: " + "; ".join(nomes[:15])
    hashtags = [h if h.startswith("#") else f"#{h}" for h in meta.hashtags][:5]
    if hashtags:
        descricao += "\n\n" + " ".join(hashtags)
    return {
        "titulos": [t[:100] for t in meta.titulos][:3],
        "titulo_escolhido": 0,
        "descricao": descricao[:4900],
        "tags": [t[:30] for t in meta.tags][:15],
        "hashtags": hashtags,
        "idioma": m.idioma,
        "feito_para_criancas": m.feito_para_criancas,
        # Imagem realista feita por IA precisa do aviso de conteúdo sintético no upload.
        "midia_sintetica": "ia" in fontes_vis,
        "thumb_escolhida": 1,
    }


def _criar_irmaos(p: Producao, m: moldes.MoldeDados) -> None:
    for irmao in m.canais_irmaos:
        criar(p.molde_id, tema=p.tema, demo=p.demo, origem_id=p.id, idioma=irmao.idioma,
              auto_agendar=p.auto_agendar)


# ---------- Resultado ----------

def arquivos(p: Producao) -> dict:
    pasta = Path(p.pasta)

    def ler(nome):
        a = pasta / nome
        return json.loads(a.read_text(encoding="utf-8")) if a.exists() else None

    return {"video": (pasta / "video.mp4").exists(), "thumbs": [t.name for t in sorted(pasta.glob("thumb_*.jpg"))],
            "metadados": ler("metadados.json"), "checagem": ler("checagem.json"), "roteiro": ler("roteiro.json")}


def refazer(pid: int, desde: str = "montagem") -> None:
    """Apaga os arquivos a partir de uma etapa e põe o vídeo de volta na fila."""
    p = obter(pid)
    if p is None:
        raise ValueError("Produção não encontrada.")
    pasta = Path(p.pasta)
    alvos = {
        "roteiro": ["roteiro_bruto.json", "roteiro.json", "revisao.json", "voz", "tempos", "visuais"],
        "voz": ["voz", "tempos"],
        "montagem": ["cenas"],
    }.get(desde, []) + ["video_mudo.mp4", "audio.m4a", "video.mp4", "legendas.ass", "thumb_1.jpg",
                        "thumb_2.jpg", "metadados.json", "checagem.json"]
    for nome in alvos:
        alvo = pasta / nome
        if alvo.is_dir():
            shutil.rmtree(alvo)
        elif alvo.exists():
            alvo.unlink()
    _atualizar(pid, status="na_fila", etapa="", erro="")


def escolher(pid: int, titulo: int | None = None, thumb: int | None = None) -> dict:
    p = obter(pid)
    arq = Path(p.pasta) / "metadados.json"
    meta = json.loads(arq.read_text(encoding="utf-8"))
    if titulo is not None and 0 <= titulo < len(meta["titulos"]):
        meta["titulo_escolhido"] = titulo
        _atualizar(pid, titulo=meta["titulos"][titulo])
    if thumb in (1, 2):
        meta["thumb_escolhida"] = thumb
    arq.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta
