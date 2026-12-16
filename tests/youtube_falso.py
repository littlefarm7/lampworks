"""YouTube falso para testes: responde search, channels, playlistItems e videos."""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs

import httpx

AGORA = datetime.now(timezone.utc)


def _video(vid, canal, views, dias, duracao="PT8M"):
    return {"id": vid, "canal": canal, "views": views,
            "publicado": (AGORA - timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duracao": duracao}


def mundo_padrao():
    """Canal A: 30 vídeos com 1.000 views, um com 15.000 (15x) e um Short com 5.000 (5x).
    Canal B: só 3 vídeos (poucos para calcular mediana)."""
    videos = [_video(f"a{i}", "UCa", 1000, 10 + i) for i in range(28)]
    videos.append(_video("a_viral", "UCa", 15000, 2))
    videos.append(_video("a_short", "UCa", 5000, 1, "PT45S"))
    videos += [_video(f"b{i}", "UCb", 50000 if i == 0 else 100, 5) for i in range(3)]
    canais = {
        "UCa": {"titulo": "Fatos Incríveis", "inscritos": "942000"},
        "UCb": {"titulo": "Canal Pequeno", "inscritos": "1200"},
    }
    return canais, videos


class YouTubeFalso:
    def __init__(self, mundo=None, erro=None):
        self.canais, self.videos = mundo or mundo_padrao()
        self.pedidos: list[str] = []
        self.erro = erro  # (status, texto) para simular falha

    def __call__(self, req: httpx.Request) -> httpx.Response:
        recurso = req.url.path.rsplit("/", 1)[-1]
        self.pedidos.append(recurso)
        q = {k: v[0] for k, v in parse_qs(req.url.query.decode()).items()}
        assert q.get("key") or req.headers.get("authorization", "").startswith("Bearer "), \
            "toda chamada precisa da chave ou do login do canal"
        self.autenticacao = "chave" if q.get("key") else "login"
        if self.erro:
            return httpx.Response(self.erro[0], text=self.erro[1])
        if recurso == "search":
            itens = [{"snippet": {"channelId": c}} for c in self.canais] * 2
            return httpx.Response(200, json={"items": itens})
        if recurso == "channels":
            itens = [{"id": c, "snippet": {"title": d["titulo"], "thumbnails": {}},
                      "statistics": {"subscriberCount": d["inscritos"]},
                      "contentDetails": {"relatedPlaylists": {"uploads": "UU" + c[2:]}}}
                     for c, d in self.canais.items() if c in q["id"].split(",")]
            return httpx.Response(200, json={"items": itens})
        if recurso == "playlistItems":
            canal = "UC" + q["playlistId"][2:]
            ids = [v["id"] for v in self.videos if v["canal"] == canal][: int(q["maxResults"])]
            return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": i}} for i in ids]})
        if recurso == "videos":
            pedidos = q["id"].split(",")
            itens = [{"id": v["id"],
                      "snippet": {"title": f"Vídeo {v['id']}", "publishedAt": v["publicado"],
                                  "thumbnails": {"high": {"url": f"https://i.ytimg.com/{v['id']}.jpg"}}},
                      "statistics": {"viewCount": str(v["views"])},
                      "contentDetails": {"duration": v["duracao"]}}
                     for v in self.videos if v["id"] in pedidos]
            return httpx.Response(200, json={"items": itens})
        return httpx.Response(404)

    def instalar(self, monkeypatch):
        from lampworks import ideias
        monkeypatch.setattr(ideias, "novo_cliente",
                            lambda: httpx.AsyncClient(transport=httpx.MockTransport(self)))
        return self
