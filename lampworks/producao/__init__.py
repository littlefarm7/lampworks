"""Módulo 3 — Produção: transforma ideia + Molde em vídeo pronto, em 10 etapas.

Cada etapa grava o resultado na pasta do vídeo. Se parar no meio, a próxima rodada
continua de onde parou (etapas com arquivo pronto são puladas).
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from pathlib import Path

import httpx
from PIL import Image
from sqlmodel import col, select

from lampworks import estilos, midia, moldes
from lampworks.config import ler_chave, pasta_dados
from lampworks.db import CustoIA, Ideia, Producao, agora, sessao
from lampworks.producao import (checagem, diretor, legendas, montagem, motor2d, motor3d, relatorio,
                                roteiro, thumbnail, visuais, voz)

ETAPAS = ["Roteiro", "Revisão", "Direção", "Voz", "Tempos", "Visuais", "Montagem", "Render",
          "Thumbnail", "Metadados", "Checagem"]


class ErroProducao(Exception):
    pass


MENSAGEM_AGENTE = ("Quem escreve o roteiro é o Claude, pelo Hermes. Peça ao Hermes: "
                   "\"produza um vídeo sobre <tema> no Molde <nome>\" (ele usa a ferramenta produzir_com_roteiro). "
                   "Para testar sem o Hermes, use o vídeo de demonstração.")


# ---------- Criar ----------

def criar(molde_id: int, tema: str = "", ideia_id: int | None = None, demo: bool = False,
          origem_id: int | None = None, idioma: str | None = None, auto_agendar: bool = False,
          roteiro_pronto: "roteiro.Roteiro | None" = None,
          metadados_prontos: "roteiro.Metadados | None" = None) -> Producao:
    """Põe um vídeo na fila. O roteiro vem pronto do agente (Hermes); demo usa o roteiro de exemplo."""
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
        mensagem = str(e) if isinstance(e, (ErroProducao, voz.ErroVoz, ValueError)) else f"{type(e).__name__}: {e}"
        if "FFmpeg" in mensagem or type(e).__name__ == "ErroMidia":
            mensagem = f"Falha na montagem do vídeo. {mensagem}"
        _atualizar(pid, status="erro", erro=mensagem[:2000])
    return obter(pid)


def _etapa(pid: int, k: int, extra: str = "") -> None:
    _atualizar(pid, etapa=ETAPAS[k] + (f" ({extra})" if extra else ""))


async def _pipeline(pid: int, qualidade: str, usar_whisper: bool) -> None:
    p = obter(pid)
    pasta = Path(p.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    relatorio.nova_rodada(pasta)
    m = _molde_do_video(p)
    estilo = estilos.obter(m.estilo_edicao) or estilos.obter("dinamico")
    perfil = m.producao.perfil
    largura, altura = montagem.resolucao(m.formato, qualidade, perfil, m.producao.resolucao_alta)
    fps = montagem.PERFIS[perfil][0]
    relatorio.geral(pasta, qualidade=qualidade, resolucao=[largura, altura], fps=fps, perfil=perfil,
                    perfil_descricao=montagem.PERFIS[perfil][1], estilo_edicao=estilo.slug, formato=m.formato)

    # 1. Roteiro (escrito pelo agente; o demo usa o roteiro de exemplo)
    bruto = pasta / "roteiro_bruto.json"
    with relatorio.Etapa(pasta, "Roteiro", "agente (Hermes)" if not p.demo else "roteiro de exemplo",
                         reaproveitada=bruto.exists()):
        if not bruto.exists():
            _etapa(pid, 0)
            if not p.demo:
                raise ErroProducao(MENSAGEM_AGENTE)
            rot = roteiro.roteiro_demo(m)
            _gravar(bruto, rot)
            if p.origem_id is None:
                _criar_irmaos(p, m)

    # 2. Revisão (conferência local; a revisão de conteúdo é feita pelo agente)
    final = pasta / "roteiro.json"
    with relatorio.Etapa(pasta, "Revisão", "conferência local", reaproveitada=final.exists()):
        if not final.exists():
            _etapa(pid, 1)
            rot = _ler(bruto, roteiro.Roteiro)
            locais = roteiro.checar_local(m, rot)
            if locais:
                raise ErroProducao("O roteiro não passou na revisão: " + "; ".join(locais))
            _gravar(pasta / "revisao.json", {"problemas_corrigidos": []})
            _gravar(final, rot)
            _atualizar(pid, titulo=rot.titulo[:120])
    rot = _ler(final, roteiro.Roteiro)
    n = len(rot.cenas)

    # 3. Direção: plano audiovisual validado antes de qualquer render
    with relatorio.Etapa(pasta, "Direção", "Director Engine") as et:
        _etapa(pid, 2)
        tem_banco = bool(ler_chave("PEXELS_API_KEY") or ler_chave("PIXABAY_API_KEY"))
        plano = diretor.planejar(m, rot, tem_banco)
        _gravar(pasta / "plano.json", plano)
        et.arquivos = ["plano.json"]
        et.detalhe = f"{n} cenas; técnicas: {', '.join(sorted({c['tecnica'] for c in plano['cenas']}))}"
        for c in plano["cenas"]:
            relatorio.cena(pasta, c["cena"] - 1, narracao=c["narracao"], visual_pedido=c["visual_pedido"],
                           tecnica=c["tecnica"], origem_planejada=c["origem"], camera=c["camera"],
                           camadas=c["camadas"], objetos_3d=c["objetos_3d"], sons=c["sons"])
        if not plano["valido"]:
            raise ErroProducao("O plano da produção tem problemas: " + " | ".join(plano["problemas"]))

    async with httpx.AsyncClient(timeout=60) as cliente:
        # 4. Voz
        pasta_voz = pasta / "voz"
        pasta_voz.mkdir(exist_ok=True)
        falas: list[voz.Fala] = []
        provedor = ler_chave("LAMPWORKS_VOZ_FORCADA") or m.voz.provedor
        with relatorio.Etapa(pasta, "Voz", f"{provedor} ({m.voz.voz or 'voz padrão'})", por_cena=True) as et:
            for k, cena in enumerate(rot.cenas):
                info = pasta_voz / f"cena_{k:02d}.json"
                if info.exists():
                    d = json.loads(info.read_text(encoding="utf-8"))
                    falas.append(voz.Fala(Path(d["arquivo"]), d["duracao"],
                                          [voz.Palavra(**x) for x in d["palavras"]], d["provedor"]))
                    continue
                _etapa(pid, 3, f"{k + 1}/{n}")
                et.gerados += 1
                f = await voz.falar(cena.narracao, provedor, m.voz.voz, m.idioma, m.voz.velocidade,
                                    pasta_voz / f"cena_{k:02d}.mp3", cliente)
                _custo(pid, f.provedor, "voz", f.custo_brl)
                info.write_text(json.dumps({"arquivo": str(f.arquivo), "duracao": f.duracao, "provedor": f.provedor,
                                            "palavras": [x.__dict__ for x in f.palavras]}), encoding="utf-8")
                falas.append(f)
            for k, f in enumerate(falas):
                relatorio.cena(pasta, k, voz_s=round(f.duracao, 2), voz_arquivo=str(f.arquivo))
            et.detalhe = f"{sum(f.duracao for f in falas):.1f} s de narração"

        # 5. Tempos
        pasta_t = pasta / "tempos"
        pasta_t.mkdir(exist_ok=True)
        tempos: list[list[voz.Palavra]] = []
        with relatorio.Etapa(pasta, "Tempos", "Edge/faster-whisper/estimado", por_cena=True) as et:
            fontes_t = set()
            for k, (cena, f) in enumerate(zip(rot.cenas, falas)):
                arq = pasta_t / f"cena_{k:02d}.json"
                if not arq.exists():
                    _etapa(pid, 4, f"{k + 1}/{n}")
                    et.gerados += 1
                    palavras, fonte = voz.alinhar(cena.narracao, f, usar_whisper)
                    voz.salvar_tempos(arq, palavras, fonte)
                fontes_t.add(json.loads(arq.read_text(encoding="utf-8")).get("fonte", "?"))
                tempos.append(voz.ler_tempos(arq))
            et.detalhe = "fonte dos tempos: " + ", ".join(sorted(fontes_t))

        # 6. Visuais (quadro-chave de cada cena; arte 3D renderizada no Blender)
        td = min(estilo.duracao_transicao, 0.6)
        durs, inicios, total = montagem.linha_do_tempo([f.duracao for f in falas], td)
        pasta_vis = pasta / "visuais"
        pasta_vis.mkdir(exist_ok=True)
        creditos_arq = pasta_vis / "creditos.json"
        creditos = json.loads(creditos_arq.read_text(encoding="utf-8")) if creditos_arq.exists() else {}
        usados: set = set(creditos.get("_usados", []))
        imagens: list[Path] = []
        quadros_3d: dict[int, list[Path]] = {}
        with relatorio.Etapa(pasta, "Visuais", "resvg (SVG) + Blender (3D) + Pexels/Pixabay", por_cena=True) as et:
            for k, cena in enumerate(rot.cenas):
                destino = pasta_vis / f"cena_{k:02d}.jpg"
                arte = cena.arte
                if arte and arte.cena_3d:
                    pasta_3d = pasta / "3d" / f"cena_{k:02d}"
                    prontos = sorted(pasta_3d.glob("q_*.png"))
                    if (pasta_3d / "render_3d.json").exists() and prontos:
                        quadros_3d[k] = prontos
                    elif motor3d.disponivel()["disponivel"]:
                        _etapa(pid, 5, f"3D da cena {k + 1}/{n}, no Blender")
                        try:
                            r3 = motor3d.renderizar(arte.cena_3d, largura, altura, durs[k], pasta_3d)
                            quadros_3d[k] = r3.quadros
                            relatorio.cena(pasta, k, render_3d={"blender": r3.blender, "quadros": len(r3.quadros),
                                                                "fps": r3.fps, "amostras": r3.amostras,
                                                                "resolucao": [r3.largura, r3.altura],
                                                                "segundos": r3.segundos})
                        except motor3d.ErroMotor3D as e:
                            relatorio.cena(pasta, k, render_3d={"erro": str(e)})
                            if not arte.camadas:
                                raise ErroProducao(f"Cena {k + 1}: {e}")
                    else:
                        relatorio.cena(pasta, k, render_3d={"erro": motor3d.disponivel()["motivo"]})
                if destino.exists():
                    imagens.append(destino)
                    continue
                _etapa(pid, 5, f"{k + 1}/{n}")
                et.gerados += 1
                if arte and (arte.camadas or k in quadros_3d):
                    prontas = motor2d.preparar(arte.camadas, largura, altura)
                    fundo = None
                    if k in quadros_3d:
                        q = quadros_3d[k]
                        fundo = Image.open(q[min(len(q) - 1, int(len(q) * 0.6))])
                    t_chave = min(durs[k] * 0.6, max([c.atraso_s for c in arte.camadas] + [0]) + 1.6)
                    try:
                        motor2d.compor_quadro(prontas, t_chave, durs[k], arte.camera, largura, altura,
                                              fundo, arte.planos).save(destino, quality=92)
                    finally:
                        for pr in prontas:
                            pr.fechar()
                    fonte_v = "arte_3d" if k in quadros_3d else "arte_2d"
                    v = visuais.Visual(destino, fonte_v, "Arte original da cena (agente + LampWorks)")
                elif cena.imagem and Path(cena.imagem).expanduser().is_file():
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
                relatorio.cena(pasta, k, visual_fonte=v.fonte, visual_credito=v.credito,
                               visual_arquivo=str(destino))
                imagens.append(destino)
            et.detalhe = ", ".join(f"cena {k}: {creditos.get(str(k - 1), {}).get('fonte', '?')}"
                                   for k in range(1, n + 1))
            usadas = {creditos.get(str(k), {}).get("fonte") for k in range(n)}
            nomes = {"arte_2d": "resvg (SVG)", "arte_3d": "Blender (3D)", "agente": "imagem do agente",
                     "pexels": "Pexels", "pixabay": "Pixabay", "codigo": "cartão desenhado (genérico)"}
            et.ferramenta = " + ".join(nomes.get(f, str(f)) for f in sorted(u for u in usadas if u))

    # 7. Montagem (cenas animadas com o estilo + legendas)
    pasta_c = pasta / "cenas"
    pasta_c.mkdir(exist_ok=True)
    clipes = []
    with relatorio.Etapa(pasta, "Montagem", "motor 2D (camadas SVG) + FFmpeg"
                         if any(c.arte for c in rot.cenas) else "FFmpeg (estilo do Molde)", por_cena=True) as et:
        from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
        import multiprocessing

        try:
            paralelas = max(1, int(ler_chave("LAMPWORKS_CENAS_PARALELAS") or min(4, os.cpu_count() or 2)))
        except ValueError:
            paralelas = 2
        _etapa(pid, 6, f"{n} cenas, {paralelas} por vez")
        pendentes = [k for k in range(n) if not (pasta_c / f"cena_{k:02d}.mp4").exists()]
        et.gerados = len(pendentes)
        com_arte = [k for k in pendentes if rot.cenas[k].arte and (rot.cenas[k].arte.camadas or k in quadros_3d)]
        sem_arte = [k for k in pendentes if k not in com_arte]
        # cenas com arte: processos separados (o rasterizador de SVG não libera o GIL); as demais: FFmpeg
        if com_arte:
            ctx = multiprocessing.get_context("spawn")
            with ProcessPoolExecutor(max_workers=min(paralelas, len(com_arte)), mp_context=ctx) as pool:
                for k in com_arte:  # a curva de câmera do Molde vale onde o roteiro não escolheu outra
                    if "curva" not in rot.cenas[k].arte.model_fields_set:
                        rot.cenas[k].arte.curva = m.producao.curva_movimento
                futuros = {k: pool.submit(motor2d.renderizar_em_processo, rot.cenas[k].arte.model_dump_json(),
                                          largura, altura, durs[k], str(pasta_c / f"cena_{k:02d}.mp4"),
                                          [str(q) for q in quadros_3d[k]] if k in quadros_3d else None, fps)
                           for k in com_arte}
                for k, fut in futuros.items():
                    r2 = fut.result()
                    relatorio.cena(pasta, k, render={"motor": "motor 2D" + (" + 3D" if k in quadros_3d else ""), **r2},
                                   clipe=str(pasta_c / f"cena_{k:02d}.mp4"), duracao_s=round(durs[k], 2),
                                   estado="renderizada")

        def fazer_cena(k: int) -> None:
            clipe = pasta_c / f"cena_{k:02d}.mp4"
            parcial = clipe.with_suffix(".tmp.mp4")
            montagem.render_cena(imagens[k], estilo, largura, altura, durs[k], k, parcial, fps)
            parcial.rename(clipe)
            relatorio.cena(pasta, k, render={"motor": f"FFmpeg (estilo {estilo.slug})"},
                           clipe=str(clipe), duracao_s=round(durs[k], 2), estado="renderizada")

        with ThreadPoolExecutor(max_workers=paralelas) as pool:
            list(pool.map(fazer_cena, sem_arte))
        clipes = [pasta_c / f"cena_{k:02d}.mp4" for k in range(n)]
        cfg = legendas.config(estilo, m, altura, largura)
        ass = pasta / "legendas.ass"
        info_leg = legendas.gerar_ass([(ini + montagem.ENTRADA, t) for ini, t in zip(inicios, tempos)],
                                      cfg, largura, altura, ass)
        et.arquivos = [str(c.name) for c in clipes] + ["legendas.ass"]

    # 8. Render (transições, legendas, voz, trilha e efeitos)
    video = pasta / "video.mp4"
    with relatorio.Etapa(pasta, "Render", "FFmpeg (H.264, -14 LUFS)", reaproveitada=video.exists()) as et:
        if not video.exists():
            _etapa(pid, 7)
            filtro_cor = ""
            if m.producao.look == "medido" and m.producao.cor_medida:
                from lampworks import cor

                medido = cor.medir_videos(clipes)
                filtro_cor = cor.filtro_para(medido, m.producao.cor_medida)
                relatorio.geral(pasta, cor_medida={"alvo": cor.alvo_valido(m.producao.cor_medida),
                                                   "antes": medido, "filtro": filtro_cor or "nenhum"})
            acabamento = montagem.cadeia_acabamento(m.producao, m.formato, largura, altura, filtro_cor)
            mudo = montagem.juntar_video(clipes, durs, estilo, td, ass if cfg.animacao != "nenhuma" else None,
                                         pasta / "video_mudo.mp4", fps, acabamento)
            gpu = midia.codificador_gpu()
            relatorio.geral(pasta, acabamento=acabamento or "nenhum",
                            codificador=("GPU: " + gpu[gpu.index("-c:v") + 1]) if gpu else "CPU (libx264)")
            eventos: list[tuple[float, str]] = [(t, "whoosh") for t in inicios[1:]] if estilo.efeitos_sonoros else []
            for k, c in enumerate(rot.cenas):
                if c.arte:
                    eventos += [(inicios[k] + cam.atraso_s, cam.som) for cam in c.arte.camadas if cam.som]
                    eventos += [(inicios[k] + s_.em_s, s_.efeito) for s_ in c.arte.sons]
            eventos = sorted(e for e in eventos if e[0] < total)[:40]
            musica = montagem.escolher_musica(m.clima_musica, f"{pid}-{p.tema}")
            desc_musica = f"faixa da pasta musicas/: {musica.name}" if musica else ""
            if musica is None and ler_chave("LAMPWORKS_TRILHA_SINTETIZADA") != "0":
                from lampworks.producao import audio

                musica, desc_musica = audio.trilha_original(m.clima_musica or m.nicho, total, p.tema)
            from lampworks.producao import audio as mod_audio

            ambs = [(inicios[k], durs[k], c.arte.ambiente) for k, c in enumerate(rot.cenas)
                    if c.arte and c.arte.ambiente in mod_audio.AMBIENCIAS]
            tensao = None
            if musica is not None and any(c.arte for c in rot.cenas):
                # arco de tensão: cada cena marca o nível (0 calma, 1 clímax) e a camada de tensão segue
                pontos = [(inicios[k] + durs[k] / 2, (c.arte.intensidade if c.arte else 0.5) ** 1.5 * 1.2)
                          for k, c in enumerate(rot.cenas)]
                tensao = (mod_audio.camada_tensao(m.clima_musica or m.nicho, total), mod_audio.envelope(pontos))
            audio_arq = montagem.trilha([f.arquivo for f in falas], inicios, total, musica, eventos,
                                        pasta / "audio.m4a", ambiencias=ambs, tensao=tensao)
            parcial = pasta / "video.tmp.mp4"
            montagem.juntar_audio_video(mudo, audio_arq, parcial)
            parcial.rename(video)
            _gravar(pasta / "trilha.json", {"musica": desc_musica or None,
                                            "arco_de_tensao": bool(tensao),
                                            "ambiencias": [{"inicio_s": round(a, 2), "duracao_s": round(b, 2), "nome": c}
                                                           for a, b, c in ambs],
                                            "efeitos": [{"em_s": round(t, 2), "efeito": e} for t, e in eventos]})
            et.detalhe = (f"trilha: {desc_musica or 'sem música'}{' com arco de tensão' if tensao else ''}; "
                          f"{len(eventos)} efeitos; {len(ambs)} ambiências; voz limpa (afftdn) e limitador")

    # 9. Thumbnail
    with relatorio.Etapa(pasta, "Thumbnail", "Pillow", reaproveitada=(pasta / "thumb_2.jpg").exists()):
        if not (pasta / "thumb_2.jpg").exists():
            _etapa(pid, 8)
            texto_thumb = roteiro.ajustar_thumb(rot.texto_thumb or rot.titulo, m.thumbnail.max_palavras)
            base_thumb = list(imagens)
            if rot.imagem_thumb and Path(rot.imagem_thumb).expanduser().is_file():
                base_thumb = [Path(rot.imagem_thumb).expanduser()] + base_thumb
            thumbnail.gerar(base_thumb, texto_thumb, m.thumbnail.cores, m.legenda.fonte or "Anton", pasta)

    # 10. Metadados
    meta_arq = pasta / "metadados.json"
    with relatorio.Etapa(pasta, "Metadados", "agente" if (pasta / "metadados_agente.json").exists() else "LampWorks",
                         reaproveitada=meta_arq.exists()):
        if not meta_arq.exists():
            _etapa(pid, 9)
            do_agente = pasta / "metadados_agente.json"
            if do_agente.exists():
                meta = _ler(do_agente, roteiro.Metadados)
            elif p.demo:
                meta = roteiro.metadados_demo(m, rot)
            else:
                meta = roteiro.metadados_basicos(m, rot)
            _gravar(meta_arq, _completar_metadados(meta, m, rot, inicios, creditos))

    # 11. Checagem (técnica, áudio e VISUAL: nada de cena genérica ou vazia)
    with relatorio.Etapa(pasta, "Checagem", "Quality Control Engine") as et:
        _etapa(pid, 10)
        resultado = checagem.checar(video, m.duracao_alvo_s, m.formato, info_leg["cabe_na_tela"],
                                    largura=largura, altura=altura, fps=fps,
                                    cenas=[{"indice": k, "fonte": creditos.get(str(k), {}).get("fonte", "?"),
                                            "quadro": str(imagens[k])} for k in range(n)],
                                    clipes=clipes, duracoes=durs)
        _gravar(pasta / "checagem.json", resultado)
        for c in resultado.get("cenas", []):
            relatorio.cena(pasta, c["indice"], qc=c)
        et.detalhe = "aprovado" if resultado["ok"] else "reprovado"
        if not resultado["ok"]:
            falhas = [f"{i['nome']}: {i['detalhe']}" for i in resultado["itens"] if not i["ok"] and i["grave"]]
            _atualizar(pid, duracao_s=resultado["duracao_s"])
            raise ErroProducao("A checagem final encontrou problemas: " + "; ".join(falhas))
    relatorio.geral(pasta, concluido=True)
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


def corrigir_cena(pid: int, indice: int, cena_nova: "roteiro.CenaRoteiro | dict") -> Producao:
    """Troca uma cena (arte, imagem, narração...) e refaz só o que depende dela.

    As outras cenas reaproveitam voz, visual e clipe já prontos. O vídeo final é remontado.
    indice começa em 1 (cena 1 = primeira).
    """
    p = obter(pid)
    if p is None:
        raise ValueError("Produção não encontrada.")
    if p.status in ("produzindo",):
        raise ValueError("O vídeo está sendo produzido agora. Espere terminar para corrigir uma cena.")
    pasta = Path(p.pasta)
    arq = pasta / "roteiro.json"
    if not arq.exists():
        raise ValueError("Este vídeo ainda não tem roteiro.")
    rot = _ler(arq, roteiro.Roteiro)
    k = indice - 1
    if not 0 <= k < len(rot.cenas):
        raise ValueError(f"Cena {indice} não existe (o vídeo tem {len(rot.cenas)} cenas).")
    atual = rot.cenas[k]
    dados = cena_nova if isinstance(cena_nova, dict) else cena_nova.model_dump()
    nova = roteiro.CenaRoteiro.model_validate({**atual.model_dump(), **dados})
    problemas = _checar_imagens(roteiro.Roteiro(titulo=rot.titulo, texto_thumb=rot.texto_thumb, cenas=[nova]))
    if problemas:
        raise ValueError("; ".join(problemas))
    mudou_fala = nova.narracao != atual.narracao
    rot.cenas[k] = nova
    _gravar(arq, rot)
    _gravar(pasta / "roteiro_bruto.json", rot)
    nome = f"cena_{k:02d}"
    alvos = [pasta / "visuais" / f"{nome}.jpg", pasta / "cenas" / f"{nome}.mp4", pasta / "3d" / nome]
    if mudou_fala:  # a duração muda: voz, tempos e todos os clipes seguintes
        alvos += [pasta / "voz" / f"{nome}.json", pasta / "voz" / f"{nome}.mp3", pasta / "voz" / f"{nome}.wav",
                  pasta / "tempos" / f"{nome}.json", pasta / "cenas"]
    alvos += [pasta / n for n in ("video_mudo.mp4", "audio.m4a", "video.mp4", "legendas.ass", "thumb_1.jpg",
                                   "thumb_2.jpg", "checagem.json", "plano.json")]
    for alvo in alvos:
        if alvo.is_dir():
            shutil.rmtree(alvo)
        elif alvo.exists():
            alvo.unlink()
    creditos = pasta / "visuais" / "creditos.json"
    if creditos.exists():
        c = json.loads(creditos.read_text(encoding="utf-8"))
        c.pop(str(k), None)
        creditos.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    relatorio.limpar_cena(pasta, k)
    relatorio.geral(pasta, concluido=False, correcoes=relatorio.ler(pasta).get("correcoes", 0) + 1)
    _atualizar(pid, status="na_fila", etapa="", erro="")
    return obter(pid)


def storyboard(molde_id: int, rot: "roteiro.Roteiro", pasta: Path, largura: int = 640) -> dict:
    """Prévia rápida: um quadro por plano de cada cena, sem voz nem render. Para revisar antes de produzir."""
    from PIL import ImageDraw

    m = moldes.obter(molde_id)
    if m is None:
        raise ValueError("Molde não encontrado.")
    dados = moldes.dados_de(m)
    w, h = (largura, largura * 9 // 16) if dados.formato == "longo" else (largura * 9 // 16, largura)
    pasta.mkdir(parents=True, exist_ok=True)
    quadros = []
    for k, c in enumerate(rot.cenas):
        if c.arte is None or not c.arte.camadas:
            quadros.append({"cena": k + 1, "plano": 1, "arquivo": None,
                            "nota": "sem camadas 2D (cena 3D ou imagem): a prévia sai na produção"})
            continue
        prontas = motor2d.preparar(c.arte.camadas, w, h)
        planos = c.arte.planos or [None]
        dur = max(2.0, c.duracao_s)
        for j, pl in enumerate(planos):
            if pl is None:
                t = min(dur * 0.6, max([cam.atraso_s for cam in c.arte.camadas] + [0]) + 1.6)
            else:
                total = sum(x.peso for x in c.arte.planos)
                ini = sum(x.peso for x in c.arte.planos[:j]) / total * dur
                t = ini + pl.peso / total * dur * 0.6
            img = motor2d.compor_quadro(prontas, t, dur, c.arte.camera, w, h, None, c.arte.planos)
            if j == len(planos) - 1:
                for pr in prontas:
                    pr.fechar()
            arq = pasta / f"sb_{k:02d}_{j}.jpg"
            img.save(arq, quality=85)
            quadros.append({"cena": k + 1, "plano": j + 1, "arquivo": str(arq), "segundo": round(t, 2),
                            "enquadramento": pl.enquadramento if pl else "câmera da cena",
                            "narracao": c.narracao})
    feitos = [q for q in quadros if q["arquivo"]]
    folha = None
    if feitos:
        colunas = 4
        linhas = (len(feitos) + colunas - 1) // colunas
        folha_img = Image.new("RGB", (w * colunas, (h + 28) * linhas), (8, 8, 8))
        d = ImageDraw.Draw(folha_img)
        from lampworks import fontes as _fontes

        fonte_rot = _fontes.pillow("Montserrat", 15)
        for i, q in enumerate(feitos):
            x, y = (i % colunas) * w, (i // colunas) * (h + 28)
            folha_img.paste(Image.open(q["arquivo"]), (x, y))
            d.text((x + 6, y + h + 5), f"cena {q['cena']} · plano {q['plano']} ({q['enquadramento']})", fill=(230, 230, 230),
                   font=fonte_rot)
        folha = pasta / "storyboard.jpg"
        folha_img.save(folha, quality=85)
    return {"quadros": quadros, "folha": str(folha) if folha else None}


def revisar_cena(pid: int, indice: int, decisao: str, nota: str = "") -> dict:
    """Aprovação da cena pela pessoa ou pelo diretor. Rejeitada com nota vira pedido de alteração."""
    if decisao not in ("aprovada", "rejeitada"):
        raise ValueError("Decisão precisa ser 'aprovada' ou 'rejeitada'.")
    p = obter(pid)
    if p is None:
        raise ValueError("Produção não encontrada.")
    relatorio.cena(Path(p.pasta), indice - 1, revisao={"decisao": decisao, "nota": nota[:500],
                                                       "quando": relatorio._agora()})
    return {"video_id": pid, "cena": indice, "decisao": decisao, "nota": nota}


def pedidos_de_alteracao() -> list[dict]:
    """Cenas rejeitadas (com a nota de quem rejeitou) em todas as produções: trabalho para o Hermes."""
    saida = []
    for p in listar(200):
        if not p.pasta or not (Path(p.pasta) / "relatorio.json").exists():
            continue
        for k, c in relatorio.ler(Path(p.pasta))["cenas"].items():
            r = c.get("revisao") or {}
            if r.get("decisao") == "rejeitada":
                saida.append({"video_id": p.id, "titulo": p.titulo, "cena": int(k) + 1, "nota": r.get("nota", ""),
                              "quando": r.get("quando")})
    return saida


def avaliar(pid: int, nota: int, aprovado: bool, problemas: list[str], evidencias: list[str]) -> dict:
    """Registra a avaliação do diretor (Claude) depois de olhar os quadros reais do vídeo."""
    p = obter(pid)
    if p is None:
        raise ValueError("Produção não encontrada.")
    if not 0 <= nota <= 10:
        raise ValueError("Nota de 0 a 10.")
    av = {"nota": nota, "aprovado": aprovado, "problemas": problemas[:30], "evidencias": evidencias[:30],
          "quando": relatorio._agora()}
    rel = relatorio.ler(Path(p.pasta))
    relatorio.geral(Path(p.pasta), avaliacoes=(rel.get("avaliacoes") or []) + [av])
    return av


def inspecionar(pid: int) -> dict:
    """Tudo o que o Production Inspector mostra: plano, relatório e checagem (só o que aconteceu de fato)."""
    p = obter(pid)
    if p is None:
        raise ValueError("Produção não encontrada.")
    pasta = Path(p.pasta)

    def ler(nome):
        a = pasta / nome
        return json.loads(a.read_text(encoding="utf-8")) if a.exists() else None

    rel = relatorio.ler(pasta)
    cenas = []
    rot = ler("roteiro.json")
    for k in range(len(rot["cenas"]) if rot else 0):
        c = rel["cenas"].get(str(k), {})
        cenas.append({"cena": k + 1, **c,
                      "arquivos": {"visual": (pasta / "visuais" / f"cena_{k:02d}.jpg").exists(),
                                   "clipe": (pasta / "cenas" / f"cena_{k:02d}.mp4").exists(),
                                   "voz": (pasta / "voz" / f"cena_{k:02d}.json").exists()}})
    estado = {"na_fila": "planejada", "produzindo": "em andamento", "pronto": "concluída",
              "erro": "com falhas", "cancelado": "cancelada"}.get(p.status, p.status)
    if p.status in ("na_fila", "erro") and any(c["arquivos"]["clipe"] for c in cenas):
        estado = "parcialmente concluída" if p.status == "na_fila" else "com falhas (parcial)"
    return {"video_id": p.id, "status": p.status, "estado": estado, "etapa": p.etapa, "erro": p.erro,
            "etapas": rel["etapas"], "erros": rel["erros"], "rodadas": rel.get("rodadas", 0),
            "correcoes": rel.get("correcoes", 0), "qualidade": rel.get("qualidade"),
            "resolucao": rel.get("resolucao"), "fps": rel.get("fps"), "plano": ler("plano.json"),
            "trilha": ler("trilha.json"), "checagem": ler("checagem.json"), "cenas": cenas,
            "perfil": rel.get("perfil"), "acabamento": rel.get("acabamento"), "codificador": rel.get("codificador"),
            "avaliacoes": rel.get("avaliacoes") or []}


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
