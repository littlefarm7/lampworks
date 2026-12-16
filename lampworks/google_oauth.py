"""Login do Google (OAuth) por canal, sem nunca pedir senha no chat.

O login acontece numa janela do navegador. Os tokens ficam na pasta de dados,
cifrados. A chave fica no chaveiro do sistema; sem chaveiro, num arquivo só seu.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlmodel import select

from lampworks import cota
from lampworks.config import ler_chave, pasta_dados, salvar_chave
from lampworks.db import Canal, Molde, agora, sessao

ESCOPOS = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",  # editar/reagendar vídeo já enviado
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
ESCOPO_RECEITA = "https://www.googleapis.com/auth/yt-analytics-monetary.readonly"


class ErroLogin(Exception):
    pass


# ---------- Cifra dos tokens ----------

def _chave() -> bytes:
    try:
        import keyring

        valor = keyring.get_password("lampworks", "tokens")
        if valor:
            return valor.encode()
        nova = Fernet.generate_key()
        keyring.set_password("lampworks", "tokens", nova.decode())
        if keyring.get_password("lampworks", "tokens"):
            return nova
    except Exception:  # sem chaveiro (servidor, alguns Linux): usa arquivo
        pass
    arq = pasta_dados() / "tokens" / ".chave"
    if not arq.exists():
        arq.write_bytes(Fernet.generate_key())
        if os.name == "posix":
            os.chmod(arq, 0o600)
    return arq.read_bytes().strip()


def _arquivo_token(youtube_id: str) -> Path:
    return pasta_dados() / "tokens" / f"{youtube_id}.bin"


def salvar_token(youtube_id: str, credenciais_json: str) -> None:
    arq = _arquivo_token(youtube_id)
    arq.write_bytes(Fernet(_chave()).encrypt(credenciais_json.encode()))
    if os.name == "posix":
        os.chmod(arq, 0o600)


def ler_token(youtube_id: str) -> dict | None:
    arq = _arquivo_token(youtube_id)
    if not arq.exists():
        return None
    try:
        return json.loads(Fernet(_chave()).decrypt(arq.read_bytes()))
    except InvalidToken:
        return None


def apagar_token(youtube_id: str) -> None:
    _arquivo_token(youtube_id).unlink(missing_ok=True)


def token_de_acesso(youtube_id: str) -> str:
    """Token válido para chamar a API (renova sozinho quando vence)."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    dados = ler_token(youtube_id)
    if dados is None:
        raise ErroLogin("Canal sem login. Conecte o canal de novo em Canais.")
    cred = Credentials.from_authorized_user_info(dados)
    if not cred.valid:
        try:
            cred.refresh(Request())
        except RefreshError as e:
            raise ErroLogin("O login do canal venceu. Conecte o canal de novo em Canais.") from e
        salvar_token(youtube_id, cred.to_json())
    return cred.token


# ---------- Login ----------

def arquivo_cliente() -> Path:
    caminho = ler_chave("GOOGLE_CLIENT_SECRET_FILE")
    if not caminho or not Path(caminho).expanduser().is_file():
        raise ErroLogin("Falta o arquivo do Google (client_secret.json). Envie no passo 4 do assistente em Canais.")
    return Path(caminho).expanduser()


def salvar_arquivo_cliente(conteudo: bytes) -> str:
    """Recebe o client_secret.json enviado pela tela, confere e guarda na pasta de dados."""
    try:
        dados = json.loads(conteudo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ErroLogin("Esse arquivo não é um JSON. Baixe de novo o arquivo do cliente OAuth no Google Cloud.")
    if not isinstance(dados, dict) or not (dados.get("installed") or dados.get("web")):
        raise ErroLogin("Esse JSON não é o arquivo do cliente OAuth do Google (client_secret).")
    if "installed" not in dados:
        raise ErroLogin("O cliente foi criado como 'Aplicativo da Web'. Crie outro do tipo "
                        "'App para computador' (Desktop) e envie esse.")
    if not dados["installed"].get("client_id") or not dados["installed"].get("client_secret"):
        raise ErroLogin("O arquivo está incompleto (sem client_id ou client_secret). Baixe de novo.")
    pasta = pasta_dados() / "tokens"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / "client_secret.json"
    destino.write_text(json.dumps(dados), encoding="utf-8")
    try:
        destino.chmod(0o600)
    except OSError:
        pass
    salvar_chave("GOOGLE_CLIENT_SECRET_FILE", str(destino))
    return str(destino)


def tem_arquivo_cliente() -> bool:
    try:
        arquivo_cliente()
    except ErroLogin:
        return False
    return True


def novas_credenciais(escopos: list[str]):
    """Abre o navegador para o login e espera a resposta (até 5 minutos)."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    fluxo = InstalledAppFlow.from_client_secrets_file(str(arquivo_cliente()), scopes=escopos)
    return fluxo.run_local_server(
        port=0, open_browser=True, timeout_seconds=300, prompt="consent", access_type="offline",
        authorization_prompt_message="Abra este endereço para entrar no Google: {url}",
        success_message="Pronto! O canal foi conectado ao LampWorks. Pode fechar esta janela.")


def _meu_canal(token: str, cliente: httpx.Client) -> dict:
    cota.gastar("channels")
    resp = cliente.get("https://www.googleapis.com/youtube/v3/channels",
                       params={"part": "snippet,statistics", "mine": "true"},
                       headers={"Authorization": f"Bearer {token}"})
    if resp.status_code != 200:
        raise ErroLogin(f"O YouTube respondeu com erro {resp.status_code} ao ler o canal.")
    itens = resp.json().get("items", [])
    if not itens:
        raise ErroLogin("Essa conta Google não tem canal no YouTube. Crie o canal e tente de novo.")
    return itens[0]


def conectar(monetizado: bool = False, cliente: httpx.Client | None = None) -> Canal:
    """Faz o login e registra (ou atualiza) o canal."""
    escopos = ESCOPOS + ([ESCOPO_RECEITA] if monetizado else [])
    cred = novas_credenciais(escopos)
    proprio = cliente is None
    cliente = cliente or httpx.Client(timeout=30)
    try:
        info = _meu_canal(cred.token, cliente)
    finally:
        if proprio:
            cliente.close()
    yid = info["id"]
    salvar_token(yid, cred.to_json())
    sn, st = info.get("snippet", {}), info.get("statistics", {})
    with sessao() as s:
        canal = s.exec(select(Canal).where(Canal.youtube_id == yid)).first() or Canal(nome="", youtube_id=yid)
        canal.nome = sn.get("title", "Canal")
        canal.thumbnail = sn.get("thumbnails", {}).get("default", {}).get("url", "")
        canal.inscritos = 0 if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0))
        canal.idioma = (sn.get("defaultLanguage") or canal.idioma or "pt")[:2]
        canal.ativo, canal.monetizado, canal.conectado_em = True, monetizado, agora()
        if canal.molde_id is None:  # liga sozinho ao Molde de mesmo nome
            moldes = s.exec(select(Molde).where(Molde.nome == canal.nome)).all()
            if len(moldes) == 1:
                canal.molde_id = moldes[0].id
        s.add(canal)
        s.commit()
        s.refresh(canal)
        return canal


_estado = {"status": "parado", "mensagem": "", "canal": None}
_trava = threading.Lock()


def estado_login() -> dict:
    return dict(_estado)


def iniciar_login(monetizado: bool = False) -> dict:
    """Roda o login numa thread (a tela acompanha). Só um por vez."""
    with _trava:
        if _estado["status"] == "aguardando":
            return dict(_estado)
        arquivo_cliente()  # erro já aqui, se faltar o arquivo
        _estado.update(status="aguardando", mensagem="Termine o login na janela do navegador.", canal=None)

    def rodar():
        try:
            canal = conectar(monetizado)
            _estado.update(status="ok", mensagem=f"Canal conectado: {canal.nome}", canal=canal.id)
        except Exception as e:
            msg = str(e) if isinstance(e, (ErroLogin, cota.CotaEsgotada)) else f"O login não terminou ({type(e).__name__})."
            _estado.update(status="erro", mensagem=msg)

    threading.Thread(target=rodar, daemon=True).start()
    return dict(_estado)


# ---------- Canais ----------

def canais() -> list[Canal]:
    with sessao() as s:
        return list(s.exec(select(Canal).where(Canal.youtube_id != None).order_by(Canal.nome)))  # noqa: E711


def ligar_molde(canal_id: int, molde_id: int | None, idioma: str | None = None) -> Canal:
    with sessao() as s:
        c = s.get(Canal, canal_id)
        if c is None:
            raise ValueError("Canal não encontrado.")
        if molde_id is not None and s.get(Molde, molde_id) is None:
            raise ValueError("Molde não encontrado.")
        c.molde_id = molde_id
        if idioma:
            c.idioma = idioma
        s.add(c)
        s.commit()
        s.refresh(c)
        return c


def desconectar(canal_id: int) -> None:
    with sessao() as s:
        c = s.get(Canal, canal_id)
        if c is None:
            return
        if c.youtube_id:
            apagar_token(c.youtube_id)
        c.ativo = False
        s.add(c)
        s.commit()
