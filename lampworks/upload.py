"""Módulo 4 — Upload e agendamento no YouTube.

O vídeo sobe como PRIVADO com data de publicação (publishAt) no horário do Molde.
Atenção: projetos do Google Cloud sem a auditoria do YouTube só conseguem publicar
vídeos privados. O agendamento funciona, mas o vídeo só vira público depois da auditoria.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from sqlmodel import col, select

from lampworks import cota, google_oauth, moldes
from lampworks.db import Canal, Producao, Publicacao, agora, como_utc, sessao


class _Cliente:
    """Usa o cliente recebido (sem fechar) ou cria um e fecha no fim."""

    def __init__(self, cliente: httpx.Client | None):
        self.recebido, self.proprio = cliente, None

    def __enter__(self) -> httpx.Client:
        if self.recebido is not None:
            return self.recebido
        self.proprio = httpx.Client(timeout=30)
        return self.proprio

    def __exit__(self, *_):
        if self.proprio is not None:
            self.proprio.close()

API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
PEDACO = 8 * 1024 * 1024  # 8 MiB (múltiplo de 256 KiB, como o Google pede)
TENTATIVAS = 3
MARGEM = timedelta(minutes=20)  # publishAt precisa estar no futuro
AVISO_AUDITORIA = ("Continua privado depois do horário. Projetos do Google Cloud sem a auditoria do YouTube "
                   "só publicam vídeos privados: peça a auditoria ou publique pelo YouTube Studio.")
ATIVOS = ("na_fila", "enviando", "agendado", "publicado")


class ErroUpload(Exception):
    pass


# ---------- Agenda ----------

def _fuso(nome: str) -> ZoneInfo:
    try:
        return ZoneInfo(nome)
    except Exception:
        return ZoneInfo("America/Sao_Paulo")


def proximo_horario(dados: moldes.MoldeDados, canal_id: int, depois: datetime | None = None) -> datetime:
    """Próximo horário livre do Molde, respeitando o limite de vídeos por semana."""
    post = dados.postagem
    if post.por_semana <= 0 or not post.horarios:
        raise ErroUpload("O Molde está com 0 vídeos por semana. Ajuste a postagem no Molde.")
    fuso = _fuso(post.fuso)
    inicio = max(agora() + MARGEM, como_utc(depois) if depois else agora())
    with sessao() as s:
        ocupados = [como_utc(p.agendado_para) for p in s.exec(
            select(Publicacao).where(Publicacao.canal_id == canal_id, col(Publicacao.status).in_(ATIVOS)))
            if p.agendado_para]
    por_semana: dict = {}
    for o in ocupados:
        chave = o.astimezone(fuso).isocalendar()[:2]
        por_semana[chave] = por_semana.get(chave, 0) + 1
    dia = inicio.astimezone(fuso).date()
    for _ in range(400):
        for hora in post.horarios:
            h, m = map(int, hora.split(":"))
            local = datetime(dia.year, dia.month, dia.day, h, m, tzinfo=fuso)
            utc = local.astimezone(timezone.utc)
            if utc < inicio or any(abs((utc - o).total_seconds()) < 60 for o in ocupados):
                continue
            if por_semana.get(local.isocalendar()[:2], 0) >= post.por_semana:
                continue
            return utc
        dia += timedelta(days=1)
    raise ErroUpload("Não achei horário livre nos próximos meses.")


def canal_para(p: Producao) -> Canal | None:
    with sessao() as s:
        candidatos = list(s.exec(select(Canal).where(Canal.molde_id == p.molde_id, Canal.ativo == True)))  # noqa: E712
    return next((c for c in candidatos if c.idioma == p.idioma), None) or (candidatos[0] if candidatos else None)


def agendar(producao_id: int, canal_id: int | None = None, quando: datetime | None = None) -> Publicacao:
    """Coloca um vídeo pronto na fila de upload, já com a data de publicação."""
    with sessao() as s:
        p = s.get(Producao, producao_id)
    if p is None:
        raise ErroUpload("Vídeo não encontrado.")
    pasta = Path(p.pasta)
    checagem = pasta / "checagem.json"
    if p.status != "pronto" or not checagem.exists() or not json.loads(checagem.read_text(encoding="utf-8"))["ok"]:
        raise ErroUpload("Só dá para agendar vídeo pronto e aprovado na checagem final.")
    with sessao() as s:
        repetida = s.exec(select(Publicacao).where(Publicacao.producao_id == producao_id,
                                                   col(Publicacao.status).in_(ATIVOS))).first()
    if repetida:
        raise ErroUpload("Esse vídeo já está na fila de publicação.")
    canal = None
    if canal_id is not None:
        with sessao() as s:
            canal = s.get(Canal, canal_id)
    else:
        canal = canal_para(p)
    if canal is None or not canal.ativo:
        raise ErroUpload("Vincule o canal do YouTube deste Molde em Canais.")
    dados = moldes.dados_de(moldes.obter(p.molde_id))
    if quando is not None:
        quando = como_utc(quando)
        if quando < agora() + MARGEM:
            raise ErroUpload("Escolha um horário pelo menos 20 minutos no futuro.")
    else:
        quando = proximo_horario(dados, canal.id)
    meta = json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))
    thumb = pasta / f"thumb_{meta.get('thumb_escolhida', 1)}.jpg"
    pub = Publicacao(
        producao_id=p.id, canal_id=canal.id, titulo=meta["titulos"][meta.get("titulo_escolhido", 0)][:100],
        descricao=meta["descricao"][:5000], tags=json.dumps(meta.get("tags", [])[:15], ensure_ascii=False),
        categoria=dados.categoria_youtube, idioma=meta.get("idioma", p.idioma),
        para_criancas=bool(meta.get("feito_para_criancas")), sintetico=bool(meta.get("midia_sintetica")),
        thumb=str(thumb) if thumb.exists() else "", agendado_para=quando)
    with sessao() as s:
        s.add(pub)
        s.commit()
        s.refresh(pub)
        return pub


def listar(limite: int = 200) -> list[Publicacao]:
    with sessao() as s:
        return list(s.exec(select(Publicacao).order_by(col(Publicacao.agendado_para).desc()).limit(limite)))


def obter(pub_id: int) -> Publicacao | None:
    with sessao() as s:
        return s.get(Publicacao, pub_id)


def _atualizar(pub_id: int, **campos) -> Publicacao:
    with sessao() as s:
        pub = s.get(Publicacao, pub_id)
        for k, v in campos.items():
            setattr(pub, k, v)
        s.add(pub)
        s.commit()
        s.refresh(pub)
        return pub


def _canal(pub: Publicacao) -> Canal:
    with sessao() as s:
        return s.get(Canal, pub.canal_id)


# ---------- Envio ----------

def _corpo(pub: Publicacao, com_publicacao: bool = True) -> dict:
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": pub.para_criancas,
              "containsSyntheticMedia": pub.sintetico, "embeddable": True, "license": "youtube"}
    if com_publicacao and pub.agendado_para:
        status["publishAt"] = como_utc(pub.agendado_para).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {
        "snippet": {"title": pub.titulo, "description": pub.descricao, "tags": json.loads(pub.tags),
                    "categoryId": str(pub.categoria), "defaultLanguage": pub.idioma,
                    "defaultAudioLanguage": pub.idioma},
        "status": status,
    }


def _erro_google(resp: httpx.Response) -> Exception:
    texto = resp.text
    if resp.status_code == 401:
        return google_oauth.ErroLogin("O login do canal venceu. Conecte o canal de novo em Canais.")
    if resp.status_code in (403, 429) and any(x in texto for x in ("quotaExceeded", "uploadLimitExceeded", "rateLimitExceeded")):
        return cota.CotaEsgotada("O YouTube avisou que o limite de uploads de hoje acabou.")
    return ErroUpload(f"O YouTube respondeu com erro {resp.status_code}: {texto[:300]}")


def _com_tentativas(funcao, *args):
    """Repete até 3 vezes em falha de rede ou erro 5xx do Google."""
    for n in range(TENTATIVAS):
        try:
            return funcao(*args)
        except (httpx.TransportError, _Erro5xx) as e:
            if n == TENTATIVAS - 1:
                raise ErroUpload(f"Falha de rede depois de {TENTATIVAS} tentativas ({type(e).__name__}).") from e
            time.sleep(min(30, 2 ** n * ESPERA_BASE))


ESPERA_BASE = 2.0


class _Erro5xx(Exception):
    pass


def enviar_arquivo(video: Path, corpo: dict, token: str, cliente: httpx.Client) -> str:
    """Upload resumível: se cair, pergunta ao Google onde parou e continua dali."""
    tamanho = video.stat().st_size
    cab = {"Authorization": f"Bearer {token}"}

    def abrir():
        r = cliente.post(f"{UPLOAD}/videos", params={"uploadType": "resumable", "part": "snippet,status"},
                         headers={**cab, "X-Upload-Content-Type": "video/mp4",
                                  "X-Upload-Content-Length": str(tamanho)}, json=corpo)
        if r.status_code >= 500:
            raise _Erro5xx(r.status_code)
        if r.status_code != 200 or "location" not in r.headers:
            raise _erro_google(r)
        return r.headers["location"]

    sessao_url = _com_tentativas(abrir)

    def onde_parou() -> int | str:
        r = cliente.put(sessao_url, headers={**cab, "Content-Range": f"bytes */{tamanho}"})
        if r.status_code in (200, 201):
            return r.json()["id"]  # o Google já recebeu tudo
        if r.status_code == 308:
            faixa = r.headers.get("range")
            return int(faixa.split("-")[1]) + 1 if faixa else 0
        if r.status_code >= 500:
            raise _Erro5xx(r.status_code)
        raise _erro_google(r)

    def mandar(inicio: int):
        with video.open("rb") as f:
            f.seek(inicio)
            dados = f.read(PEDACO)
        fim = inicio + len(dados) - 1
        r = cliente.put(sessao_url, content=dados,
                        headers={**cab, "Content-Length": str(len(dados)),
                                 "Content-Range": f"bytes {inicio}-{fim}/{tamanho}"})
        if r.status_code in (200, 201):
            return r.json()["id"]
        if r.status_code == 308:
            faixa = r.headers.get("range")
            return int(faixa.split("-")[1]) + 1 if faixa else 0
        if r.status_code >= 500:
            raise _Erro5xx(r.status_code)
        raise _erro_google(r)

    posicao, falhas = 0, 0
    while True:
        try:
            resultado = mandar(posicao)
        except (httpx.TransportError, _Erro5xx) as e:
            falhas += 1
            if falhas >= TENTATIVAS:
                raise ErroUpload(f"Falha de rede no upload depois de {TENTATIVAS} tentativas.") from e
            time.sleep(min(30, 2 ** falhas * ESPERA_BASE))
            resultado = _com_tentativas(onde_parou)
        if isinstance(resultado, str):
            return resultado
        posicao = resultado


def enviar_thumb(video_id: str, thumb: Path, token: str, cliente: httpx.Client) -> str:
    """Devolve '' se deu certo ou um aviso (thumbnail exige canal verificado)."""
    cota.gastar("thumbnails.set")
    r = cliente.post(f"{UPLOAD}/thumbnails/set", params={"videoId": video_id, "uploadType": "media"},
                     headers={"Authorization": f"Bearer {token}", "Content-Type": "image/jpeg"},
                     content=thumb.read_bytes())
    if r.status_code == 200:
        return ""
    if r.status_code == 403:
        return "Thumbnail não enviada: o canal precisa ser verificado por telefone no YouTube."
    return f"Thumbnail não enviada (erro {r.status_code})."


def enviar(pub_id: int, cliente: httpx.Client | None = None) -> Publicacao:
    """Sobe um vídeo da fila como privado e agendado. Erros ficam gravados na publicação."""
    from sqlalchemy import update

    pub = obter(pub_id)
    if pub is None or pub.status not in ("na_fila", "erro"):
        raise ErroUpload("Essa publicação não está na fila.")
    with sessao() as s:  # reserva: outro processo não envia o mesmo vídeo
        r = s.execute(update(Publicacao).where(Publicacao.id == pub_id, Publicacao.status == pub.status)
                      .values(status="enviando"))
        s.commit()
    if r.rowcount != 1:
        raise ErroUpload("Outro processo já está enviando este vídeo.")
    with sessao() as s:
        prod = s.get(Producao, pub.producao_id)
    video = Path(prod.pasta) / "video.mp4"
    aviso = ""
    if como_utc(pub.agendado_para) < agora() + MARGEM:
        novo = proximo_horario(moldes.dados_de(moldes.obter(prod.molde_id)), pub.canal_id)
        aviso = f"O horário já tinha passado; foi para {novo.astimezone(timezone.utc):%d/%m %H:%M} UTC."
        pub = _atualizar(pub_id, agendado_para=novo)
    if cota.uploads_restantes() <= 0:
        return _atualizar(pub_id, status="na_fila", adiado_ate=cota.proxima_virada(),
                          aviso="Limite de uploads do dia: vai amanhã.")
    proprio = cliente is None
    cliente = cliente or httpx.Client(timeout=httpx.Timeout(60, write=300))
    _atualizar(pub_id, status="enviando", tentativas=pub.tentativas + 1, erro="")
    try:
        token = google_oauth.token_de_acesso(_canal(pub).youtube_id)
        cota.gastar_upload()
        youtube_id = enviar_arquivo(video, _corpo(pub), token, cliente)
        if pub.thumb and Path(pub.thumb).exists():
            aviso_thumb = enviar_thumb(youtube_id, Path(pub.thumb), token, cliente)
            aviso = " ".join(x for x in (aviso, aviso_thumb) if x)
        return _atualizar(pub_id, status="agendado", youtube_id=youtube_id, enviado_em=agora(),
                          aviso=aviso, adiado_ate=None)
    except cota.CotaEsgotada as e:
        return _atualizar(pub_id, status="na_fila", adiado_ate=cota.proxima_virada(), aviso=str(e))
    except (ErroUpload, google_oauth.ErroLogin, OSError) as e:
        return _atualizar(pub_id, status="erro", erro=str(e)[:1000])
    finally:
        if proprio:
            cliente.close()


# ---------- Depois do envio ----------

def _atualizar_video(pub: Publicacao, partes: str, corpo: dict, cliente: httpx.Client) -> None:
    cota.gastar("videos.update")
    token = google_oauth.token_de_acesso(_canal(pub).youtube_id)
    r = cliente.put(f"{API}/videos", params={"part": partes}, headers={"Authorization": f"Bearer {token}"},
                    json={"id": pub.youtube_id, **corpo})
    if r.status_code != 200:
        raise _erro_google(r)


def editar(pub_id: int, titulo: str | None = None, descricao: str | None = None,
           cliente: httpx.Client | None = None) -> Publicacao:
    pub = obter(pub_id)
    campos = {k: v for k, v in (("titulo", titulo), ("descricao", descricao)) if v is not None}
    if "titulo" in campos and not campos["titulo"].strip():
        raise ErroUpload("O título não pode ficar vazio.")
    pub = _atualizar(pub_id, **{k: v[:100] if k == "titulo" else v[:5000] for k, v in campos.items()})
    if pub.status == "agendado":
        with _Cliente(cliente) as c:
            _atualizar_video(pub, "snippet", {"snippet": _corpo(pub)["snippet"]}, c)
    return pub


def reagendar(pub_id: int, quando: datetime, cliente: httpx.Client | None = None) -> Publicacao:
    quando = como_utc(quando)
    if quando < agora() + MARGEM:
        raise ErroUpload("Escolha um horário pelo menos 20 minutos no futuro.")
    pub = obter(pub_id)
    if pub.status not in ("na_fila", "agendado", "erro"):
        raise ErroUpload("Esse vídeo não pode mais ser reagendado.")
    pub = _atualizar(pub_id, agendado_para=quando)
    if pub.status == "agendado":
        with _Cliente(cliente) as c:
            _atualizar_video(pub, "status", {"status": _corpo(pub)["status"]}, c)
    return pub


def cancelar(pub_id: int, cliente: httpx.Client | None = None) -> Publicacao:
    """Na fila: sai da fila. Já enviado: tira a data e o vídeo fica privado no YouTube."""
    pub = obter(pub_id)
    if pub.status == "agendado":
        with _Cliente(cliente) as c:
            _atualizar_video(pub, "status", {"status": _corpo(pub, com_publicacao=False)["status"]}, c)
        return _atualizar(pub_id, status="cancelado", aviso="O vídeo ficou privado no YouTube.")
    if pub.status in ("na_fila", "erro"):
        return _atualizar(pub_id, status="cancelado")
    raise ErroUpload("Esse vídeo não pode ser cancelado agora.")


def sincronizar(cliente: httpx.Client | None = None) -> int:
    """Marca como publicado o que já passou do horário (1 unidade a cada 50 vídeos)."""
    with sessao() as s:
        vencidos = list(s.exec(select(Publicacao).where(Publicacao.status == "agendado")))
    vencidos = [p for p in vencidos if p.agendado_para and como_utc(p.agendado_para) < agora()]
    por_canal: dict[int, list[Publicacao]] = {}
    for p in vencidos:
        por_canal.setdefault(p.canal_id, []).append(p)
    mudou = 0
    proprio = cliente is None
    cliente = cliente or httpx.Client(timeout=30)
    try:
        for canal_id, pubs in por_canal.items():
            try:
                token = google_oauth.token_de_acesso(_canal(pubs[0]).youtube_id)
            except google_oauth.ErroLogin:
                continue
            for i in range(0, len(pubs), 50):
                lote = pubs[i:i + 50]
                cota.gastar("videos")
                r = cliente.get(f"{API}/videos", params={"part": "status", "id": ",".join(p.youtube_id for p in lote)},
                                headers={"Authorization": f"Bearer {token}"})
                if r.status_code != 200:
                    continue
                estados = {v["id"]: v["status"].get("privacyStatus") for v in r.json().get("items", [])}
                for p in lote:
                    if estados.get(p.youtube_id) == "public":
                        _atualizar(p.id, status="publicado", aviso="")
                        mudou += 1
                    elif como_utc(p.agendado_para) < agora() - timedelta(minutes=30):
                        _atualizar(p.id, aviso=AVISO_AUDITORIA)
    finally:
        if proprio:
            cliente.close()
    return mudou


# ---------- Trabalhador em segundo plano ----------

def proxima_da_fila() -> int | None:
    with sessao() as s:
        candidatos = list(s.exec(select(Publicacao).where(Publicacao.status == "na_fila")
                                 .order_by(col(Publicacao.agendado_para))))
    for p in candidatos:
        if p.adiado_ate is None or como_utc(p.adiado_ate) <= agora():
            return p.id
    return None


def enviar_fila(cliente: httpx.Client | None = None) -> list[int]:
    feitos = []
    while (pid := proxima_da_fila()) is not None and pid not in feitos:
        enviar(pid, cliente)
        feitos.append(pid)
    return feitos


_trabalhador: list[threading.Thread] = []


def iniciar_trabalhador() -> bool:
    import os

    if os.environ.get("LAMPWORKS_SEM_FILA") or any(t.is_alive() for t in _trabalhador):
        return False
    with sessao() as s:  # quem estava "enviando" quando o app fechou volta para a fila
        for p in s.exec(select(Publicacao).where(Publicacao.status == "enviando")):
            p.status = "na_fila"
            s.add(p)
        s.commit()

    def laco():
        ultima_sinc = 0.0
        while True:
            try:
                enviar_fila()
                if time.time() - ultima_sinc > 600:
                    sincronizar()
                    ultima_sinc = time.time()
            except Exception:
                pass  # o erro fica gravado em cada publicação; o laço continua
            time.sleep(20)

    t = threading.Thread(target=laco, name="lampworks-upload", daemon=True)
    t.start()
    _trabalhador.append(t)
    return True


def resumo() -> dict:
    with sessao() as s:
        todos = list(s.exec(select(Publicacao.status)))
    return {k: todos.count(k) for k in ("na_fila", "enviando", "agendado", "publicado", "erro", "cancelado")}
