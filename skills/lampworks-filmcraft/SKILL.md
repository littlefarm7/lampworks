---
name: lampworks-filmcraft
description: Editor-chefe do LampWorks 6.0. Monta o vídeo final no FilmCraft (editor não linear em Rust, alpha, versão fixa 0.21.1): importa os renders das cenas, posiciona na timeline, exporta em H.264. Sem FilmCraft instalado, a reserva em FFmpeg monta sozinha.
version: 6.0.0
metadata:
  hermes:
    tags: [lampworks, filmcraft, montagem, motores]
    category: lampworks
---

# FilmCraft (montagem e export final)

O FilmCraft é um editor não linear alfa (MIT OU Apache-2.0). O MCP cru dele **não é confinado a pastas**; o
LampWorks nunca o entrega ao agente. A montagem passa pelo adaptador (`montar_no_filmcraft`), que valida caminhos.

## Procedimento
1. Tenha as cenas produzidas e (idealmente) aprovadas no QA visual (`avaliar_cena`).
2. `motores_disponiveis()` → veja `filmcraft.instalado`.
3. Se faltar: `instalar_motor("filmcraft")` (pedido de confirmação: ~121 MB, versão fixa + SHA-256) → mostre à
   pessoa → `instalar_motor("filmcraft", confirmado=True)` só com o "sim".
4. `montar_no_filmcraft(projeto_id, perfil="padrao")` → importa os `render.mp4` de cada cena, posiciona em
   sequência na trilha V1 (`timeline.place`) e exporta `final.mp4` dentro do projeto.
5. Leia a resposta: `motor` diz quem montou (`filmcraft` ou `ffmpeg`), `erro_filmcraft` diz por que a reserva entrou.
6. Abra o `final.mp4`/folha e avalie o vídeo inteiro (skill `lampworks-qa-visual`).

## Operações do adaptador (para usos avançados)
- `importar`: `arquivos` (lista relativa à pasta do projeto).
- `executar`: `comandos` (lista `{"id": "timeline.place", "params": {...}}`), rodados por `run -` em JSON lines.
  Comandos `file.*` são bloqueados; caminhos em parâmetros passam pela caixa de areia.
- `exportar`: `saida` (relativa) e `preset` opcional.

## Regras
- Nunca rode `filmcraft-cli mcp --headless` direto: use as ferramentas do LampWorks.
- O FilmCraft é alfa: se falhar, a reserva em FFmpeg entra sozinha e o motivo fica em `erro_filmcraft`. Não
  esconda isso da pessoa.
- Export H.264 por software; H.265 só por hardware (pode não haver).
