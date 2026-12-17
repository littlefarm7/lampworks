"""Roteiro de edição: a linha do tempo do editor, separada da fala e marcada por tempo.

Cada Momento diz o que o espectador vê a partir de uma palavra da narração: o plano (enquadramento), a câmera e
a curva dela, a transição de entrada, o texto animado, o som e a cor. O agente (Hermes) pode mandar o roteiro de
edição pronto; o que faltar, o Editor do LampWorks completa com regras de editor profissional (medidas em filmes
de motion design e nas referências estudadas). Toda produção tem um: sem ele o vídeo não é montado.

Regras de ofício usadas aqui (adaptadas das referências públicas do HyperFrames, Apache-2.0, e do
reverse-engineer-video, MIT; ver skills/hyperframes-pro e skills/reverse-engineer-video):
- o corte acompanha a fala: o quadro muda NA palavra (1 quadro antes), não no meio dela;
- planos curtos no Short (1–2,5 s) e médios no longo (2–5 s), com movimento dentro do plano;
- 3 a 5 tipos de transição por filme, cada uma com motivo; no máximo 1/3 das emendas entre cenas é corte seco;
- nunca o mesmo movimento de câmera duas vezes seguidas; chegada com expo.out, câmera com power2.inOut,
  saída acelerando (power3.in);
- texto que precisa ser lido fica 0,5 s + 0,3 s por palavra e depois sai; o último fica pelo menos 2 s;
- efeitos sonoros poucos e exatos: cada um tem causa na tela; o mesmo whoosh não se repete igual.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

VISUAIS = ("cena", "texto", "numero")
ENQUADRAMENTOS = ("geral", "medio", "close", "detalhe")
CAMERAS = ("parada", "push_in", "pull_out", "pan_esquerda", "pan_direita", "subir", "descer", "tremor", "deriva")
CURVAS = {  # nome -> ease do GSAP
    "chegada": "expo.out", "suave": "power2.inOut", "acelera": "power3.in", "freia": "power4.out",
    "linear": "none", "mola": "back.out(1.4)", "elastica": "elastic.out(1, 0.6)",
}
TRANSICOES = ("corte", "punch_in", "dip", "whip", "zoom_through", "blur_swap", "iris", "flash", "glitch", "push",
              "wipe", "luz")
ESTILOS_TEXTO = ("impacto", "palavra_a_palavra", "desfoque", "maquina", "destaque", "slot", "revelar")
POSICOES = ("centro", "topo", "base", "esquerda")
SONS = ("whoosh", "impacto", "clique", "mecanico", "sino", "vapor", "subida", "brilho", "pop", "swoosh", "riser")
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class TextoMomento(BaseModel):
    conteudo: str = Field(min_length=1, max_length=90, description="texto na tela (curto; a legenda é separada)")
    estilo: Literal[ESTILOS_TEXTO] = "impacto"  # type: ignore[valid-type]
    posicao: Literal[POSICOES] = "centro"  # type: ignore[valid-type]
    destaque: str = Field("", max_length=40, description="palavra que ganha a cor de acento")
    rotulo: str = Field("", max_length=40, description="etiqueta pequena acima do texto, ex.: '01 / 03 · BUSCAR'")


class NumeroMomento(BaseModel):
    valor: float
    casas: int = Field(0, ge=0, le=3)
    prefixo: str = Field("", max_length=8)
    sufixo: str = Field("", max_length=12)
    rotulo: str = Field("", max_length=50)


class Momento(BaseModel):
    """Um momento da edição, ancorado numa palavra da narração da cena (o tempo vem depois da voz)."""
    cena: int = Field(ge=0, description="índice da cena (0 = primeira)")
    na_palavra: int = Field(0, ge=0, description="índice da palavra da narração da cena onde o momento começa")
    visual: Literal[VISUAIS] = "cena"  # type: ignore[valid-type]
    enquadramento: Literal[ENQUADRAMENTOS] = "geral"  # type: ignore[valid-type]
    foco: list[float] = Field(default_factory=lambda: [0.5, 0.5], min_length=2, max_length=2)
    camera: Literal[CAMERAS] = "deriva"  # type: ignore[valid-type]
    curva: Literal[tuple(CURVAS)] = "suave"  # type: ignore[valid-type]
    transicao: Literal[TRANSICOES] = "corte"  # type: ignore[valid-type]
    texto: TextoMomento | None = None
    numero: NumeroMomento | None = None
    som: list[Literal[SONS]] = Field(default_factory=list, max_length=3)  # type: ignore[valid-type]
    cor: str = Field("", description="cor de acento deste momento (#RRGGBB); vazio = a do Molde")
    porque: str = Field("", max_length=240, description="intenção do editor (por que esse plano, essa transição)")

    @field_validator("foco")
    @classmethod
    def _foco(cls, v):
        if not all(0 <= x <= 1 for x in v):
            raise ValueError("foco: [x, y] entre 0 e 1")
        return v

    @field_validator("cor")
    @classmethod
    def _cor(cls, v):
        if v and not HEX.match(v):
            raise ValueError("cor: #RRGGBB")
        return v


class Alvo(BaseModel):
    """Metas medidas (da referência, via reverse-engineer-video) ou padrões de ofício do formato."""
    plano_s: float = 1.7
    plano_min_s: float = 0.9
    plano_max_s: float = 2.8
    transicoes: dict[str, float] = Field(default_factory=lambda: {
        "whip": 3, "blur_swap": 3, "zoom_through": 2, "push": 2, "dip": 2, "iris": 1, "luz": 1, "flash": 1})
    cameras: dict[str, float] = Field(default_factory=lambda: {
        "push_in": 4, "pan_direita": 2, "pan_esquerda": 2, "pull_out": 2, "subir": 1, "descer": 1, "deriva": 1})
    texto_freq: float = 0.45
    cortes_secos_max: float = 0.33
    origem: str = "padrão de ofício"


def alvo_padrao(formato: str) -> Alvo:
    if formato == "short":
        return Alvo()
    return Alvo(plano_s=3.0, plano_min_s=1.6, plano_max_s=5.0, texto_freq=0.3)


# ---------- palavras ----------

_NUM = re.compile(r"\d")
_PONTO = re.compile(r"[.!?…]$")
_VIRGULA = re.compile(r"[,;:—–]$")


def _limpa(p: str) -> str:
    return re.sub(r"[^\w%$€£]+", "", p.lower())


def numero_em(texto: str) -> NumeroMomento | None:
    """Acha o primeiro número da frase (3,8 cm; 1.000; 70%; US$ 5 mil)."""
    m = re.search(r"(?P<pre>US\$|R\$|\$|€)?\s?(?P<n>\d{1,3}(?:\.\d{3})+|\d+(?:,\d+)?)\s?(?P<suf>%|mil\b|milhões|milhão|"
                  r"bilhões|bilhão|quilômetros|km\b|centímetros|cm\b|metros|m\b|quilos|kg\b|anos|horas|minutos|"
                  r"segundos|dias|graus|°C|vezes|pessoas)?", texto)
    if not m:
        return None
    bruto = m.group("n")
    casas = len(bruto.split(",")[1]) if "," in bruto else 0
    valor = float(bruto.replace(".", "").replace(",", "."))
    suf = m.group("suf") or ""
    return NumeroMomento(valor=valor, casas=min(casas, 3), prefixo=(m.group("pre") or "").strip(),
                         sufixo=(" " + suf) if suf and suf != "%" else suf)


# ---------- editor automático ----------

def _pontos_de_corte(palavras: list, min_s: float, max_s: float, alvo_s: float, inicio: float,
                     fim: float) -> list[int]:
    """Índices de palavra onde o plano muda: perto da duração-alvo, preferindo fim de frase, pausa e ênfase."""
    if len(palavras) < 2:
        return []
    cortes, atual = [], inicio
    i = 1
    while True:
        melhor, nota_melhor = None, -1e9
        for j in range(i, len(palavras)):
            t = palavras[j].ini
            dt = t - atual
            if dt < min_s:
                continue
            if dt > max_s * 1.35:
                break
            ant = palavras[j - 1].texto
            nota = 0.0
            if _PONTO.search(ant):
                nota += 3
            elif _VIRGULA.search(ant):
                nota += 1.5
            if palavras[j].ini - palavras[j - 1].fim >= 0.15:
                nota += 1.5
            w = palavras[j].texto
            if _NUM.search(w) or (w[:1].isupper() and not _PONTO.search(ant)) or len(_limpa(w)) >= 9:
                nota += 1.0
            nota -= abs(dt - alvo_s) * 2.2
            if nota > nota_melhor:
                melhor, nota_melhor = j, nota
        if melhor is None or fim - palavras[melhor].ini < min_s * 0.8:
            break
        cortes.append(melhor)
        atual = palavras[melhor].ini
        i = melhor + 1
        if i >= len(palavras):
            break
    return cortes


def _escolher(pesos: dict[str, float], proibidos: set[str], semente: int) -> str:
    opcoes = [(k, v) for k, v in pesos.items() if k not in proibidos and v > 0] or list(pesos.items())
    total = sum(v for _, v in opcoes)
    x = ((semente * 2654435761) % 10_000) / 10_000 * total
    for k, v in opcoes:
        x -= v
        if x <= 0:
            return k
    return opcoes[-1][0]


def _frase_chave(texto: str, max_palavras: int = 5) -> str:
    frase = re.split(r"(?<=[.!?])\s+", texto.strip())[0]
    ws = frase.split()
    return " ".join(ws[:max_palavras]).rstrip(",;:")


def _palavra_forte(texto: str) -> str:
    ws = [_limpa(w) for w in texto.split()]
    vazias = {"que", "para", "com", "uma", "como", "isso", "esse", "essa", "mais", "muito", "porque", "quando", "the",
              "and", "with", "this", "that", "from"}
    candidatas = [w for w in ws if len(w) >= 4 and w not in vazias]
    return max(candidatas, key=len) if candidatas else (ws[-1] if ws else "")


def editar(cenas: list, tempos: list[list], formato: str, alvo: Alvo | None = None,
           ja_feitos: list[Momento] | None = None) -> list[Momento]:
    """Editor do LampWorks: cria (ou completa) o roteiro de edição de todas as cenas.

    cenas: CenaRoteiro; tempos: palavras de cada cena (tempo relativo ao início da fala da cena).
    ja_feitos: momentos do agente; cenas que já têm momentos são respeitadas como vieram.
    """
    alvo = alvo or alvo_padrao(formato)
    feitos = list(ja_feitos or [])
    cenas_do_agente = {m.cena for m in feitos}
    saida: list[Momento] = []
    ult_cam, ult_trans, ult_enq = "", "", ""
    cortes_secos, emendas = 0, 0
    estilos_texto = ["palavra_a_palavra", "revelar", "desfoque", "destaque", "impacto", "slot"]
    n_cenas = len(cenas)
    for k, cena in enumerate(cenas):
        if k in cenas_do_agente:
            proprios = sorted((m for m in feitos if m.cena == k), key=lambda m: m.na_palavra)
            saida += proprios
            ult_cam, ult_trans = proprios[-1].camera, proprios[0].transicao
            continue
        palavras = tempos[k] if k < len(tempos) else []
        fim_fala = palavras[-1].fim if palavras else max(0.5, float(cena.duracao_s or 2))
        cortes = _pontos_de_corte(palavras, alvo.plano_min_s, alvo.plano_max_s, alvo.plano_s, 0.0, fim_fala + 0.4)
        inicios = [0] + cortes
        # número precisa de tempo para contar e ser lido: junta com o plano seguinte se ficar curto
        j = 0
        while j < len(inicios) - 1 and palavras:
            fim_idx = inicios[j + 1]
            trecho_j = " ".join(p.texto for p in palavras[inicios[j]:fim_idx])
            span = palavras[fim_idx].ini - palavras[inicios[j]].ini
            if numero_em(trecho_j) is not None and span < 2.4:
                del inicios[j + 1]
                continue
            j += 1
        for j, idx in enumerate(inicios):
            semente = k * 31 + j * 7 + len(cena.narracao)
            primeiro_da_cena = j == 0
            fim_idx = inicios[j + 1] if j + 1 < len(inicios) else len(palavras)
            trecho = " ".join(p.texto for p in palavras[idx:fim_idx]) if palavras else cena.narracao
            m = Momento(cena=k, na_palavra=idx)
            # enquadramento: abre a cena no geral, depois alterna sem repetir
            if primeiro_da_cena:
                m.enquadramento = "geral" if k else "medio"
            else:
                m.enquadramento = _escolher({"close": 3, "medio": 2, "detalhe": 1, "geral": 1}, {ult_enq}, semente)
            # câmera: nunca a mesma duas vezes seguidas
            m.camera = _escolher(alvo.cameras, {ult_cam}, semente + 3)
            m.curva = "suave"
            # transição: emenda entre cenas com motivo; dentro da cena, corte ou punch-in
            if k == 0 and j == 0:
                m.transicao = "corte"
            elif primeiro_da_cena:
                emendas += 1
                sorteio = ((semente * 7919) % 100) / 100
                if sorteio < alvo.cortes_secos_max and cortes_secos + 1 <= alvo.cortes_secos_max * emendas + 0.5:
                    m.transicao = "corte" if alvo.cortes_secos_max >= 0.5 else "dip"  # corte seco com motivo
                else:
                    m.transicao = _escolher(alvo.transicoes, {ult_trans, "corte"}, semente + 5)
                if m.transicao in ("corte", "dip"):
                    cortes_secos += 1
                m.porque = "emenda entre ideias: transição com motivo"
            else:
                mais_perto = ENQUADRAMENTOS.index(m.enquadramento) > ENQUADRAMENTOS.index(ult_enq or "geral")
                m.transicao = "punch_in" if mais_perto else "corte"
                m.porque = "corte na palavra" + (" com punch-in na ênfase" if mais_perto else "")
            # texto: gancho, número, texto pedido na cena ou palavra forte
            num = numero_em(trecho)
            if k == 0 and j == 0:
                frase = (cena.texto_tela or _frase_chave(cena.narracao)).strip()
                m.texto = TextoMomento(conteudo=frase[:90], estilo="impacto", posicao="centro",
                                       destaque=_palavra_forte(frase))
                m.camera, m.curva = "push_in", "suave"
                m.som = ["impacto"]
                m.porque = "gancho: frase forte no quadro 0, que já é a thumbnail"
            elif num is not None and num.valor > 0:
                m.visual = "numero"
                frase = next((f for f in re.split(r"(?<=[.!?])\s+", cena.narracao) if _NUM.search(f)), trecho)
                sem_numero = re.sub(r"(US\$|R\$|\$|€)?\s?\d[\d.,]*\s?" + re.escape(num.sufixo.strip()) if num.sufixo.strip()
                                    else r"(US\$|R\$|\$|€)?\s?\d[\d.,]*%?", " § ", frase, count=1)
                antes, _, depois = sem_numero.partition("§")
                pedaco = antes.split()[-4:] if antes.split() else depois.split()[:4]
                num.rotulo = " ".join(pedaco).strip(" ,;:.!?")[:40]
                m.numero = num
                m.som = ["pop"]
                m.porque = "número na fala vira número grande que conta até o valor"
            elif primeiro_da_cena and cena.texto_tela.strip():
                m.texto = TextoMomento(conteudo=cena.texto_tela.strip()[:90],
                                       estilo=estilos_texto[k % len(estilos_texto)],
                                       posicao="topo" if formato == "short" else "esquerda",
                                       destaque=_palavra_forte(cena.texto_tela))
            elif (semente % 100) / 100 < alvo.texto_freq * 0.5 and len(trecho.split()) >= 3:
                forte = _palavra_forte(trecho)
                if forte:
                    m.texto = TextoMomento(conteudo=forte.upper()[:40], estilo="desfoque", posicao="centro",
                                           destaque=forte)
            # som: só com causa na tela
            if m.transicao in ("whip", "push", "zoom_through") and "whoosh" not in m.som:
                m.som.append("whoosh" if semente % 2 else "swoosh")
            if m.texto and m.texto.estilo == "maquina":
                m.som.append("clique")
            if k == n_cenas - 2 and primeiro_da_cena and n_cenas >= 4:
                m.som.append("riser")  # sobe para o fecho, uma vez no filme
            m.som = list(dict.fromkeys(m.som))[:3]
            ult_cam, ult_trans, ult_enq = m.camera, m.transicao if primeiro_da_cena else ult_trans, m.enquadramento
            saida.append(m)
        # fecho: o último plano assenta (sem câmera nervosa) e o texto final fica
        if k == n_cenas - 1 and saida:
            anterior = saida[-2].camera if len(saida) > 1 else ""
            saida[-1].camera = "pull_out" if anterior != "pull_out" else "deriva"  # assenta sem repetir o movimento
            saida[-1].curva = "freia"
            da_cena = [m for m in saida if m.cena == k]
            for m in da_cena:  # o fecho só vale se der tempo de ler: tira textos que ficariam pouco
                ini_m = palavras[m.na_palavra].ini if palavras and m.na_palavra < len(palavras) else 0.0
                if m.texto and m is not da_cena[0] and fim_fala + 0.5 - ini_m < 2.3:
                    m.texto = None
            if cena.texto_tela.strip() and not any(m.texto for m in da_cena):
                cand = [m for m in da_cena if (palavras[m.na_palavra].ini if palavras else 0) <= fim_fala - 1.8]
                alvo_m = cand[-1] if cand else da_cena[0]
                alvo_m.texto = TextoMomento(conteudo=cena.texto_tela.strip()[:90], estilo="palavra_a_palavra",
                                            posicao="centro", destaque=_palavra_forte(cena.texto_tela))
    return saida


# ---------- copiar o roteiro de edição de uma referência (1 para 1) ----------

def seguir_estrutura(slots: list[dict], cenas: list, tempos: list[list], inicios: list[float], total: float,
                     entrada: float = 0.1) -> list[Momento]:
    """Cada plano da referência vira um momento do vídeo novo, na mesma posição proporcional, com a mesma
    transição, câmera e curva. O corte cai na palavra mais perto do tempo do plano original."""
    palavras = [(k, i, inicios[k] + entrada + p.ini) for k, ws in enumerate(tempos) for i, p in enumerate(ws)]
    saida: list[Momento] = []
    usados = set()
    ult_enq = ""
    proximo_texto_livre = -1.0
    titulos_usados: set[int] = set()
    for n, sl in enumerate(slots):
        t = sl["inicio_s"]
        if n == 0 or not palavras:
            k, i = 0, 0
        else:
            k, i, _ = min(palavras, key=lambda w: abs(w[2] - t))
            if i and abs(inicios[k] - t) < 0.35:  # perto do começo da cena: corta junto com a cena
                i = 0
        if (k, i) in usados:
            continue
        usados.add((k, i))
        trans = sl.get("transicao", "corte")
        trans = trans if trans in TRANSICOES else "corte"
        cam = sl.get("camera", "deriva")
        cam = cam if cam in CAMERAS else "deriva"
        if cam == "parada":
            cam = "deriva"  # parada da referência vira deriva leve: o quadro nunca morre
        curva = sl.get("curva", "suave")
        curva = curva if curva in CURVAS else "suave"
        enq = "medio" if n == 0 else _escolher({"geral": 2, "medio": 2, "close": 2, "detalhe": 1}, {ult_enq}, n * 13)
        ult_enq = enq
        m = Momento(cena=k, na_palavra=i, enquadramento=enq, camera=cam, curva=curva,
                    transicao="corte" if n == 0 else (trans if i == 0 else ("punch_in" if trans == "corte" else trans)),
                    porque=f"copiado do plano {n + 1} da referência ({sl.get('papel', '')})")
        if trans in ("whip", "push", "zoom_through"):
            m.som = ["whoosh" if n % 2 else "swoosh"]
        elif sl.get("som") and n:  # a referência tem som batendo neste corte: copia (variando o tipo)
            m.som = [("pop", "clique", "swoosh")[n % 3]]
        t_aqui = inicios[k] + (tempos[k][i].ini if i and tempos[k] else 0.0)
        if sl.get("texto_na_tela") and t_aqui >= proximo_texto_livre:
            cena = cenas[k]
            frase = ""
            if cena.texto_tela.strip() and k not in titulos_usados:  # o título que o roteiro pediu para a cena
                frase = cena.texto_tela.strip()
                titulos_usados.add(k)
            if not frase and tempos[k]:
                # a frase em que a palavra está, do começo (nunca um rabo de frase solto)
                ini_frase = i
                while ini_frase > 0 and not _PONTO.search(tempos[k][ini_frase - 1].texto):
                    ini_frase -= 1
                trecho = " ".join(p.texto for p in tempos[k][ini_frase:ini_frase + 8])
                frase = _frase_chave(trecho, 5).upper()
            if frase:
                m.texto = TextoMomento(conteudo=frase[:90], estilo="impacto" if n == 0 else "revelar",
                                       posicao="topo", destaque=_palavra_forte(frase))
                proximo_texto_livre = t_aqui + 0.5 + 0.3 * len(frase.split()) + 0.6  # o anterior precisa ser lido
        if n == 0:
            m.som = list(dict.fromkeys(m.som + ["impacto"]))
        saida.append(m)
    # imagem e fala andam juntas: toda cena nova tem um corte no começo dela (com a transição do plano mais perto)
    for k in range(len(cenas)):
        if not any(x.cena == k and x.na_palavra == 0 for x in saida):
            perto = min(slots, key=lambda sl: abs(sl["inicio_s"] - inicios[k])) if slots else {}
            trans = perto.get("transicao", "corte")
            saida.append(Momento(cena=k, na_palavra=0, transicao=trans if trans in TRANSICOES else "corte",
                                 camera="push_in" if k % 2 else "pull_out", curva="suave",
                                 som=["swoosh" if k % 2 else "whoosh"] if trans in ("whip", "push") else [],
                                 porque="cena nova: a imagem troca junto com a fala"))
    saida.sort(key=lambda x: (x.cena, x.na_palavra))
    # o título que o roteiro deu à cena entra com a cena (no primeiro corte dela), não no meio
    for k, cena in enumerate(cenas):
        titulo = cena.texto_tela.strip()
        if not titulo:
            continue
        da_cena = [x for x in saida if x.cena == k]
        for x in da_cena:
            if x.texto and x.texto.conteudo == titulo[:90]:
                x.texto = None
        primeiro = da_cena[0]
        primeiro.texto = TextoMomento(conteudo=titulo[:90], estilo="impacto" if k == 0 else "revelar",
                                      posicao="topo", destaque=_palavra_forte(titulo))
        fim_leitura = (tempos[k][0].ini if tempos[k] else 0) + 0.5 + 0.3 * len(titulo.split()) + 0.6
        for x in da_cena[1:]:  # outro texto logo depois atropelaria a leitura do título
            if x.texto and tempos[k] and tempos[k][min(x.na_palavra, len(tempos[k]) - 1)].ini < fim_leitura:
                x.texto = None
    return saida


# ---------- tempo de verdade ----------

def resolver(momentos: list[Momento], tempos: list[list], inicios: list[float], total: float,
             entrada: float = 0.1) -> list[dict]:
    """Ancoras (cena + palavra) -> segundos no vídeo. O plano muda 1 quadro antes da palavra."""
    itens = []
    for m in momentos:
        palavras = tempos[m.cena] if m.cena < len(tempos) else []
        if m.na_palavra == 0 or not palavras:
            t = inicios[m.cena]
        else:
            idx = min(m.na_palavra, len(palavras) - 1)
            t = inicios[m.cena] + entrada + palavras[idx].ini - 1 / 30
        itens.append((max(0.0, t), m))
    itens.sort(key=lambda x: x[0])
    saida = []
    for i, (t, m) in enumerate(itens):
        fim = itens[i + 1][0] if i + 1 < len(itens) else total
        if fim - t < 0.25 and i + 1 < len(itens):  # plano curto demais: funde com o próximo
            continue
        d = m.model_dump()
        d.update(inicio_s=round(t, 3), fim_s=round(fim, 3))
        saida.append(d)
    for i in range(len(saida) - 1):  # costura depois de fundir
        saida[i]["fim_s"] = saida[i + 1]["inicio_s"]
    if saida:
        saida[0]["inicio_s"] = 0.0
        saida[-1]["fim_s"] = round(total, 3)
    return saida


def cauda_necessaria(edl: list[dict], total: float) -> float:
    """Quanto segurar no fim para a última frase na tela ficar 2 s ou mais (e o tempo de leitura dela)."""
    from lampworks.producao.hf_compositor import SOBREPOSICAO

    for m in reversed(edl):
        tx = m.get("texto")
        if tx or m.get("numero"):
            entra = m["inicio_s"] + SOBREPOSICAO.get(m["transicao"], 0) / 2 + 0.05
            palavras = len(tx["conteudo"].split()) if tx else 3
            precisa = max(2.2, 0.5 + 0.3 * palavras + 0.4) + 0.1 * palavras  # + a entrada palavra a palavra
            return round(max(0.0, entra + precisa - total), 3)
    return 0.0


def validar(edl: list[dict], total: float, formato: str) -> dict:
    """Conferência de editor: cobre o vídeo todo, varia, respeita tempo de leitura, não exagera nos efeitos."""
    graves, avisos = [], []
    if not edl:
        return {"ok": False, "graves": ["roteiro de edição vazio"], "avisos": []}
    if abs(edl[0]["inicio_s"]) > 0.01 or abs(edl[-1]["fim_s"] - total) > 0.05:
        graves.append("o roteiro de edição não cobre o vídeo inteiro")
    limite = 6.0 if formato == "short" else 9.0
    for m in edl:
        dur = m["fim_s"] - m["inicio_s"]
        if dur > limite and m["camera"] == "parada" and not m.get("texto"):
            graves.append(f"{m['inicio_s']:.1f}s: {dur:.1f} s parado, sem texto (trecho morto)")
        elif dur > limite:
            avisos.append(f"{m['inicio_s']:.1f}s: plano longo ({dur:.1f} s)")
        tx = m.get("texto")
        if tx:
            # o texto atravessa cortes: o tempo dele vai até o próximo texto (ou o fim), não só até o fim do plano
            depois = [x["inicio_s"] for x in edl if x["inicio_s"] > m["inicio_s"] and (x.get("texto") or x.get("numero"))]
            janela = (depois[0] if depois else total) - m["inicio_s"]
            precisa = 0.5 + 0.3 * len(tx["conteudo"].split())
            if janela < precisa * 0.7:
                graves.append(f"{m['inicio_s']:.1f}s: texto '{tx['conteudo'][:30]}' fica {janela:.1f} s e precisa de "
                              f"{precisa:.1f} s para ser lido")
    emendas = [m["transicao"] for m in edl[1:] if m["transicao"] not in ("corte", "punch_in")]
    tipos = set(emendas)
    if len(emendas) >= 4 and len(tipos) < 3:
        avisos.append(f"pouca variedade de transição: {', '.join(sorted(tipos))}")
    for a, b in zip(edl, edl[1:]):
        if a["camera"] == b["camera"] and a["camera"] not in ("parada",):
            avisos.append(f"{b['inicio_s']:.1f}s: mesma câmera ({b['camera']}) duas vezes seguidas")
    sons = sum(len(m["som"]) for m in edl)
    if total > 0 and sons / total * 60 > 30:
        avisos.append(f"efeitos demais: {sons} em {total:.0f} s")
    planos = [m["fim_s"] - m["inicio_s"] for m in edl]
    return {"ok": not graves, "graves": graves, "avisos": avisos, "momentos": len(edl),
            "plano_medio_s": round(sum(planos) / len(planos), 2), "tipos_de_transicao": sorted(tipos),
            "efeitos": sons}


def tabela_md(edl: list[dict], titulo: str = "") -> str:
    """O roteiro de edição para a pessoa ler: tempo, plano, câmera, transição, texto, som, cor e intenção."""
    linhas = [f"# Roteiro de edição{': ' + titulo if titulo else ''}", "",
              "| Tempo | Cena | Visual / plano | Câmera (curva) | Transição | Texto na tela | Som | Cor | Por quê |",
              "|---|---|---|---|---|---|---|---|---|"]
    for m in edl:
        tx = m.get("texto")
        num = m.get("numero")
        texto = (f"{tx['conteudo']} ({tx['estilo']}, {tx['posicao']})" if tx else
                 f"{num['prefixo']}{num['valor']:g}{num['sufixo']} {num['rotulo']}".strip() if num else "-")
        linhas.append(f"| {m['inicio_s']:.2f}–{m['fim_s']:.2f} s | {m['cena'] + 1} | {m['visual']} / "
                      f"{m['enquadramento']} | {m['camera']} ({CURVAS[m['curva']]}) | {m['transicao']} | "
                      f"{texto.replace('|', '/')} | {', '.join(m['som']) or '-'} | {m['cor'] or 'Molde'} | "
                      f"{(m.get('porque') or '').replace('|', '/')} |")
    return "\n".join(linhas) + "\n"
