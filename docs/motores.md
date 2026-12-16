# Motores de produção: auditoria (3.1)

Regra: **não instalar ferramentas sem necessidade**. Cada motor entra só se for livre, local, rodar sem
serviço pago e funcionar no hardware-alvo (ex.: Xeon E5-2680 v4, RX 5500 XT, 16 GB de RAM, Linux).
Os motores ficam atrás de adaptadores (`lampworks/producao/motor2d.py`, `motor3d.py`, `audio.py`,
`montagem.py`), então dá para trocar um sem mexer no resto.

## O que o LampWorks usa

| Área | Motor | Licença | Por que |
|---|---|---|---|
| 2D, personagens, motion graphics | Motor próprio: SVG → **resvg** → numpy → FFmpeg | MPL-2.0 / BSD / LGPL | Já vem no app, roda em qualquer sistema, rápido o bastante com recorte por região e processos em paralelo |
| 3D | **Blender** (Cycles, CPU) por script declarativo | GPL (só como programa externo) | Grátis, completo (ambientes, materiais, luz, névoa, partículas, câmera, foco). O agente manda JSON, nunca código |
| Edição e render | **FFmpeg** | LGPL/GPL | Padrão da indústria; usa NVENC, AMF, VAAPI, QSV ou VideoToolbox quando há placa, e volta para a CPU |
| Voz | **Edge TTS** (online, grátis) ou **Piper** (offline) | MIT / GPL | Sem custo e sem chave |
| Tempo de palavra | **faster-whisper** | MIT | Offline |
| Música, ambiência, efeitos | Síntese própria no FFmpeg (`aevalsrc`, `anoisesrc`) | — | Sem risco de direitos autorais |
| Análise de referências (4.0) | numpy + FFmpeg (cortes, câmera, áudio); OCR **rapidocr** opcional | MIT / Apache | Roda offline; OCR é extra (`lampworks[analise]`) |
| HTML animado (4.1) | **HyperFrames** local (Chrome sem tela + FFmpeg), GSAP local | Apache-2.0 / licença gratuita GSAP | Motion graphics em HTML; só o modo local, sem conta (docs/hyperframes-local.md) |
| Técnicas aprendidas (4.0) | Plugins de quadros (`capacidade.py`) em processo separado | — | O estúdio cresce sem mexer no código do app; só roda com aprovação |

## O que foi avaliado e não entrou (por enquanto)

| Ferramenta | Situação | Motivo |
|---|---|---|
| **Remotion** | Não integrado | Precisa de Node + Chromium no render; licença paga para empresas acima de certo tamanho. O motor 2D próprio já cobre texto cinético, gráficos, mapas e HUD |
| **Manim** | Opcional, não integrado | Ótimo para matemática, mas pesado (LaTeX, Cairo) e lento para vídeos longos. Pode virar adaptador para canais de ciência |
| **Synfig** | Não integrado | Bom para rigging 2D, mas o formato `.sif` é difícil de gerar com segurança e o CLI varia por sistema |
| **Krita** | Não integrado | Feito para desenho à mão; animação por script é limitada |
| **Blender Grease Pencil** | Possível no futuro | Já temos Blender; ficaria como opção de traço desenhado à mão. Hoje o 2D próprio é muito mais rápido |
| **Lottie** | Não integrado | Renderizar Lottie exige um player (rlottie/Skia) extra; as primitivas cobrem o mesmo uso |
| **OpenImageDenoise** | Usado se existir | O Blender do apt não traz; então o LampWorks limpa o ruído com filtros do FFmpeg |

## Limites conhecidos

- Personagens são bonecos vetoriais simples (estilo explicativo), não animação de estúdio quadro a quadro.
- 3D em CPU é lento: cerca de 1 a 5 s por quadro em 960x540 com 16 amostras. Ajuste `LAMPWORKS_3D_AMOSTRAS`,
  `LAMPWORKS_3D_ESCALA` e `LAMPWORKS_3D_FPS`.
- A placa AMD no Linux usa VAAPI (precisa do driver Mesa). Se o teste de codificação falhar, o render vai para a CPU.
