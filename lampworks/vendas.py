"""5.2 — Vendas do produto de cada canal (Kiwify pela API oficial, ou CSV exportado de qualquer plataforma).

Chaves só no .env: KIWIFY_CLIENT_ID, KIWIFY_CLIENT_SECRET e KIWIFY_ACCOUNT_ID (Kiwify > Apps > API).
Cada venda é ligada ao canal cujo Molde vende aquele produto (nome do produto no Molde).
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, datetime, timedelta

import httpx
from sqlmodel import col, select

from lampworks import moldes
from lampworks.config import ler_chave
from lampworks.db import Canal, Venda, sessao

API = "https://public-api.kiwify.com"
PAGAS = {"paid", "approved", "paga", "aprovada", "aprovado", "completed", "complete"}


class ErroVendas(Exception):
    pass


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()


def configurado() -> bool:
    return all(ler_chave(k) for k in ("KIWIFY_CLIENT_ID", "KIWIFY_CLIENT_SECRET", "KIWIFY_ACCOUNT_ID"))


def canal_do_produto(nome: str) -> int | None:
    """O canal cujo Molde vende este produto (comparação sem acento, por trecho)."""
    alvo = _sem_acento(nome).strip()
    if not alvo:
        return None
    with sessao() as s:
        canais = list(s.exec(select(Canal).where(Canal.molde_id != None)))  # noqa: E711
    for c in canais:
        m = moldes.obter(c.molde_id)
        if m is None:
            continue
        prod = _sem_acento(moldes.dados_de(m).produto).strip()
        if prod and (prod in alvo or alvo in prod):
            return c.id
    return None


def _valor(x) -> float:
    """Centavos (int) ou reais ('R$ 1.234,56' / '27.90')."""
    if x is None or x == "":
        return 0.0
    if isinstance(x, int):
        return x / 100
    if isinstance(x, float):
        return x
    t = re.sub(r"[^\d,.\-]", "", str(x))
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return 0.0


def _dia(x) -> date | None:
    if not x:
        return None
    t = str(x).strip()
    try:
        return datetime.fromisoformat(t.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    for fmt, n in (("%d/%m/%Y %H:%M:%S", 19), ("%d/%m/%Y %H:%M", 16), ("%d/%m/%Y", 10), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(t[:n], fmt).date()
        except ValueError:
            continue
    return None


def _gravar(linhas: list[dict], fonte: str) -> dict:
    novas = repetidas = ignoradas = 0
    with sessao() as s:
        for l in linhas:
            if not l.get("dia") or _sem_acento(l.get("status", "paid")) not in PAGAS:
                ignoradas += 1
                continue
            if l.get("externo_id") and s.exec(select(Venda).where(Venda.externo_id == l["externo_id"],
                                                                  Venda.fonte == fonte)).first():
                repetidas += 1
                continue
            s.add(Venda(externo_id=l.get("externo_id", ""), fonte=fonte, produto=l.get("produto", "")[:200],
                        valor_brl=round(l.get("valor", 0.0), 2), status="paga", dia=l["dia"],
                        canal_id=canal_do_produto(l.get("produto", ""))))
            novas += 1
        s.commit()
    return {"novas": novas, "repetidas": repetidas, "ignoradas": ignoradas}


# ---------- Kiwify (API) ----------

def _token(cliente: httpx.Client) -> str:
    r = cliente.post(f"{API}/v1/oauth/token", data={
        "client_id": ler_chave("KIWIFY_CLIENT_ID"), "client_secret": ler_chave("KIWIFY_CLIENT_SECRET")})
    if r.status_code >= 400:
        raise ErroVendas("A Kiwify recusou as chaves. Confira KIWIFY_CLIENT_ID e KIWIFY_CLIENT_SECRET em Ajustes.")
    tok = r.json().get("access_token")
    if not tok:
        raise ErroVendas("A Kiwify não devolveu o acesso.")
    return tok


def _linha_kiwify(v: dict) -> dict:
    prod = v.get("product") or {}
    pag = v.get("payment") or {}
    valor = (v.get("net_amount") if v.get("net_amount") is not None else pag.get("net_amount")
             if pag.get("net_amount") is not None else v.get("amount", pag.get("charge_amount")))
    return {"externo_id": str(v.get("id") or v.get("order_id") or ""), "status": v.get("status", ""),
            "produto": prod.get("name") if isinstance(prod, dict) else str(prod),
            "valor": _valor(valor), "dia": _dia(v.get("approved_date") or v.get("created_at"))}


def importar_kiwify(dias: int = 90, cliente: httpx.Client | None = None) -> dict:
    if not configurado():
        raise ErroVendas("Coloque KIWIFY_CLIENT_ID, KIWIFY_CLIENT_SECRET e KIWIFY_ACCOUNT_ID em Ajustes (ficam só no .env).")
    proprio = cliente is None
    cliente = cliente or httpx.Client(timeout=30)
    try:
        cab = {"Authorization": f"Bearer {_token(cliente)}", "x-kiwify-account-id": ler_chave("KIWIFY_ACCOUNT_ID")}
        fim = date.today()
        linhas: list[dict] = []
        ini = fim - timedelta(days=dias)
        while ini <= fim:  # a API aceita janelas curtas: 30 dias por vez
            ate = min(fim, ini + timedelta(days=29))
            pagina = 1
            while True:
                r = cliente.get(f"{API}/v1/sales", headers=cab, params={
                    "start_date": ini.isoformat(), "end_date": ate.isoformat(), "page_size": 100, "page_number": pagina})
                if r.status_code >= 400:
                    raise ErroVendas(f"A Kiwify respondeu {r.status_code} ao listar vendas.")
                corpo = r.json()
                dados = corpo.get("data") or []
                linhas += [_linha_kiwify(v) for v in dados]
                total = (corpo.get("pagination") or {}).get("count") or 0
                if not dados or pagina * 100 >= total:
                    break
                pagina += 1
            ini = ate + timedelta(days=1)
    finally:
        if proprio:
            cliente.close()
    return _gravar(linhas, "kiwify")


# ---------- CSV (Kiwify, Hotmart, Eduzz…: exporte as vendas e envie o arquivo) ----------

COLUNAS = {
    "externo_id": ("id da venda", "id do pedido", "transacao", "codigo da transacao", "order id", "id"),
    "produto": ("produto", "nome do produto", "product", "product name"),
    "status": ("status", "status da venda", "situacao"),
    "valor": ("valor liquido", "comissao liquida", "valor recebido", "net amount", "comissao", "valor", "preco"),
    "dia": ("data de aprovacao", "data da aprovacao", "data de criacao", "data da venda", "data", "created at", "date"),
}


def importar_csv(conteudo: bytes) -> dict:
    texto = conteudo.decode("utf-8-sig", errors="replace")
    sep = ";" if texto.count(";") > texto.count(",") else ","
    leitor = csv.DictReader(io.StringIO(texto), delimiter=sep)
    if not leitor.fieldnames:
        raise ErroVendas("O arquivo está vazio.")
    cab = {_sem_acento(c).strip(): c for c in leitor.fieldnames}
    mapa = {}
    for campo, nomes in COLUNAS.items():
        mapa[campo] = next((cab[n] for n in nomes if n in cab), None)
    if not mapa["produto"] or not mapa["valor"] or not mapa["dia"]:
        raise ErroVendas("Não achei as colunas de produto, valor e data no CSV.")
    linhas = []
    for row in leitor:
        linhas.append({"externo_id": (row.get(mapa["externo_id"]) or "") if mapa["externo_id"] else "",
                       "produto": row.get(mapa["produto"]) or "",
                       "status": (row.get(mapa["status"]) or "paid") if mapa["status"] else "paid",
                       "valor": _valor(row.get(mapa["valor"])), "dia": _dia(row.get(mapa["dia"]))})
    return _gravar(linhas, "csv")


def lancar(canal_id: int | None, produto: str, valor: float, dia: date) -> Venda:
    with sessao() as s:
        v = Venda(fonte="manual", produto=produto[:200], valor_brl=round(valor, 2), dia=dia, canal_id=canal_id)
        s.add(v)
        s.commit()
        s.refresh(v)
        return v


def religar() -> int:
    """Depois de mudar o produto de um Molde: liga de novo as vendas sem canal."""
    n = 0
    with sessao() as s:
        for v in s.exec(select(Venda).where(Venda.canal_id == None)):  # noqa: E711
            cid = canal_do_produto(v.produto)
            if cid:
                v.canal_id, n = cid, n + 1
                s.add(v)
        s.commit()
    return n


def no_periodo(inicio: date, fim: date) -> list[Venda]:
    with sessao() as s:
        return list(s.exec(select(Venda).where(Venda.dia >= inicio, Venda.dia <= fim).order_by(col(Venda.dia))))
