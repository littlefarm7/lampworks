"""Director Engine: transforma roteiro + Molde num plano audiovisual executável e o valida.

O plano (plano.json) diz, para cada cena: técnica, origem do visual, câmera, transição,
efeitos sonoros e camadas. Ele é validado ANTES de renderizar: SVG quebrado, 3D sem Blender
ou cena sem visual contextual aparecem aqui, com a correção sugerida.
"""

from __future__ import annotations

from lampworks import estilos, moldes
from lampworks.producao import audio, motor3d, roteiro

FONTES_CONTEXTUAIS = ("arte_2d", "arte_3d", "agente", "pexels", "pixabay")


def tecnica_da_cena(c: roteiro.CenaRoteiro) -> tuple[str, str]:
    """(técnica, origem do visual) que o pipeline vai usar."""
    if c.arte is not None:
        if c.arte.tecnica in ("3d", "hibrida"):
            return c.arte.tecnica, "blender"
        return c.arte.tecnica, "svg"
    if c.imagem:
        return "foto", "imagem do agente"
    return "foto", "banco de imagens (Pexels/Pixabay)"


def planejar(m: moldes.MoldeDados, rot: roteiro.Roteiro, tem_banco: bool) -> dict:
    estilo = estilos.obter(m.estilo_edicao) or estilos.obter("dinamico")
    blender = motor3d.disponivel()
    cenas, problemas, avisos = [], [], []
    for k, c in enumerate(rot.cenas):
        tecnica, origem = tecnica_da_cena(c)
        sons = []
        if c.arte:
            sons += [{"efeito": cam.som, "em_s": cam.atraso_s} for cam in c.arte.camadas if cam.som]
            sons += [s.model_dump() for s in c.arte.sons]
        item = {"cena": k + 1, "narracao": c.narracao, "visual_pedido": c.visual, "tecnica": tecnica,
                "origem": origem, "camera": c.arte.camera if c.arte else "do estilo",
                "transicao_saida": estilos.transicao(estilo, k) if k < len(rot.cenas) - 1 else None,
                "camadas": [{"nome": cam.nome, "tipo": cam.tipo, "entrada": cam.entrada, "movimento": cam.movimento,
                             "profundidade": cam.profundidade, "atraso_s": cam.atraso_s}
                            for cam in (c.arte.camadas if c.arte else [])],
                "objetos_3d": [o.tipo for o in c.arte.cena_3d.objetos] if c.arte and c.arte.cena_3d else [],
                "sons": sons}
        if c.arte is None and not c.imagem and not tem_banco:
            problemas.append(f"Cena {k + 1}: sem arte, sem imagem e sem banco de imagens. Ela ficaria um fundo "
                             "genérico. Envie arte.camadas (SVG) ou arte.cena_3d para esta cena.")
        if c.arte and c.arte.cena_3d and not blender["disponivel"]:
            if c.arte.camadas:
                avisos.append(f"Cena {k + 1}: Blender não encontrado; a parte 3D sai, ficam só as camadas 2D.")
            else:
                problemas.append(f"Cena {k + 1}: é 3D, mas o Blender não está instalado. Instale o Blender ou "
                                 "mande camadas SVG para esta cena.")
        if c.arte:
            for j, cam in enumerate(c.arte.camadas):
                if cam.tipo == "capacidade":
                    from lampworks import capacidades

                    motivo = capacidades.disponivel_para_producao(cam.dados.get("capacidade", ""))
                    if motivo:
                        problemas.append(f"Cena {k + 1}, camada {j + 1}: {motivo}.")
                    continue
                if cam.tipo != "svg":
                    continue  # primitivas já foram validadas pelo formato
                try:
                    from lampworks.producao import motor2d

                    motor2d.rasterizar(cam.svg, 64, 36)
                except Exception as e:  # SVG quebrado: falha cedo, antes de gastar tempo
                    problemas.append(f"Cena {k + 1}, camada {j + 1}: {e}")
        cenas.append(item)
    return {"estilo_edicao": estilo.slug, "transicao_duracao_s": min(estilo.duracao_transicao, 0.6),
            "clima_musical": audio.clima_de(m.clima_musica or m.nicho), "blender": blender,
            "cenas": cenas, "problemas": problemas, "avisos": avisos, "valido": not problemas}
