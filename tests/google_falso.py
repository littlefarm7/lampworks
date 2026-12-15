"""Google/YouTube falso para testar login, upload resumível e agendamento."""

import json
from urllib.parse import parse_qs

import httpx


class GoogleFalso:
    def __init__(self, cair_no_pedaco: int | None = None, thumb_status: int = 200, privacidade="public"):
        self.recebido = bytearray()
        self.total = 0
        self.corpo_video = None
        self.cair_no_pedaco = cair_no_pedaco
        self.pedacos = 0
        self.thumb_status = thumb_status
        self.atualizacoes: list[dict] = []
        self.privacidade = privacidade
        self.pedidos: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        q = {k: v[0] for k, v in parse_qs(req.url.query.decode()).items()}
        caminho = req.url.path
        self.pedidos.append(f"{req.method} {caminho}")
        assert req.headers.get("authorization") == "Bearer tok", "precisa do token"
        if req.method == "POST" and caminho.endswith("/upload/youtube/v3/videos"):
            assert q["uploadType"] == "resumable"
            self.corpo_video = json.loads(req.content)
            self.recebido, self.pedacos = bytearray(), 0  # nova sessão de upload
            self.total = int(req.headers["x-upload-content-length"])
            return httpx.Response(200, headers={"location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=abc"})
        if req.method == "PUT" and q.get("upload_id") == "abc":
            faixa = req.headers["content-range"]
            if faixa.startswith("bytes */"):
                if len(self.recebido) >= self.total:
                    return httpx.Response(200, json={"id": "VID123"})
                return httpx.Response(308, headers={"range": f"bytes=0-{len(self.recebido) - 1}"} if self.recebido else {})
            self.pedacos += 1
            if self.cair_no_pedaco == self.pedacos:
                self.cair_no_pedaco = None
                raise httpx.ConnectError("a internet caiu")
            inicio = int(faixa.split()[1].split("-")[0])
            assert inicio == len(self.recebido), "o pedaço precisa continuar de onde parou"
            self.recebido += req.content
            if len(self.recebido) >= self.total:
                return httpx.Response(200, json={"id": "VID123"})
            return httpx.Response(308, headers={"range": f"bytes=0-{len(self.recebido) - 1}"})
        if caminho.endswith("/thumbnails/set"):
            assert q["videoId"] == "VID123" and req.headers["content-type"] == "image/jpeg"
            return httpx.Response(self.thumb_status, json={})
        if req.method == "PUT" and caminho.endswith("/youtube/v3/videos"):
            self.atualizacoes.append({"part": q["part"], **json.loads(req.content)})
            return httpx.Response(200, json={})
        if req.method == "GET" and caminho.endswith("/youtube/v3/videos"):
            return httpx.Response(200, json={"items": [{"id": i, "status": {"privacyStatus": self.privacidade}}
                                                       for i in q["id"].split(",")]})
        if caminho.endswith("/youtube/v3/channels"):
            return httpx.Response(200, json={"items": [{"id": "UCmeu", "snippet": {
                "title": "Fatos Incríveis", "thumbnails": {"default": {"url": "https://x/y.jpg"}}},
                "statistics": {"subscriberCount": "1200"}}]})
        return httpx.Response(404)

    def cliente(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self))
