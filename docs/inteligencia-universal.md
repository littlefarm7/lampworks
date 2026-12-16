# LampWorks 4.0 — Inteligência audiovisual universal

O LampWorks 4.0 aprende a fazer vídeos que ainda não sabe fazer. O aprendizado não fica "na cabeça" do
modelo: fica materializado no app, em quatro lugares que valem para as próximas sessões do Claude e do Hermes:

| Onde fica | O que é |
|---|---|
| **Estudos** | Referências decompostas quadro a quadro e pelo áudio, com timeline e metodologia |
| **Capacidades** | Técnicas que o estúdio executa de verdade (nativas ou plugins aprendidos, testados e aprovados) |
| **Skills** | Procedimentos para o Hermes, gerados a partir do que foi aprendido e testados |
| **Conhecimento** | Técnicas, fatos, ferramentas, metodologias de nicho e tendências, com fontes e versões |

Tudo aparece na tela **Lab** (Viral Learning Lab) e nas ferramentas MCP.

## 1. Estudar uma referência (engenharia reversa)

`estudar_referencia(caminho)` ou o botão **Estudar** no Lab:

- **Imagem:** cortes e transições (corte seco, dissolve, fade, transição rápida, mudança no mesmo fundo), câmera por
  plano (parada, pan, tilt, zoom, tremida), movimento interno, cor, luz, densidade, composição e texto na tela
  (OCR local, opcional: `pip install lampworks[analise]`).
- **Áudio:** volume, pausas, ataques, BPM com confiança, batidas, mudanças musicais, efeitos prováveis, tensão e se
  os cortes seguem a batida, as pausas da fala ou a história. Espectrograma com os cortes marcados.
- **Fala:** transcrição com tempos (Whisper local) e estrutura narrativa sugerida.
- **Quadros escolhidos:** amostragem adaptativa (cobre o vídeo todo e dá mais quadros onde há movimento e transição).

O que é medido fica separado do que é hipótese. O agente confirma olhando os quadros (`registrar_timeline`) e escreve
a metodologia (`registrar_metodologia`). O app nunca afirma qual programa o criador usou.

## 2. Aprender uma técnica nova (aquisição de capacidade)

1. `listar_capacidades` mostra o que já é validado. Faltou? O agente diz que falta (não troca por um template).
2. Pesquisa (web, documentação, `pesquisar_pacote`) e registro com fonte (`registrar_conhecimento`).
3. Recursos: `adquirir_recurso` (assets com licença verificada; NC/ND/editorial e licença desconhecida são recusados)
   e `instalar_ferramenta` (pacote Python numa pasta isolada; pede confirmação).
4. `propor_capacidade`: um arquivo `capacidade.py` com `quadro(t, duracao, largura, altura, params)` que desenha o
   quadro. Proibido rede, subprocessos, apagar arquivos.
5. **Você aprova o código** (Lab → Capacidades → Aprovar, ou `lampworks capacidade aprovar <slug>`). Sem isso ele
   não roda. Se o código mudar, precisa aprovar de novo.
6. `testar_capacidade` renderiza uma demo real e mede se anima e se aparece. O diretor olha e chama
   `validar_capacidade`. Só capacidade validada entra em produção (camada `{"tipo": "capacidade"}`).
7. `criar_skill` + `testar_skill` geram a Skill do Hermes (só vira "testada" com teste real).

**Segurança:** o plugin roda num processo separado, sem as chaves do app no ambiente, com limite de memória e de
tempo por quadro. Não é uma sandbox completa; por isso a aprovação humana é obrigatória.

## 3. Produzir no estilo da referência (reference-lock)

Molde com `producao.referencia_estudo_id` e `referencia_lock: true`: `instrucoes_roteiro` passa o perfil medido, a
timeline e a metodologia da referência. Conteúdo, roteiro, personagens, música e assets continuam originais.
Depois, `comparar_com_referencia(video_id, estudo_id)` decompõe o resultado do mesmo jeito e dá uma nota por
dimensão (ritmo, transições, câmera, movimento, paleta, luz, texto, áudio), as maiores diferenças e uma imagem
lado a lado. A nota é medida; nunca "100%" por declaração.

## 4. Qualidade por dimensão

`qa_tecnico` (notas tiradas da checagem real) + `avaliar_por_dimensao` (direção de arte, animação, composição,
iluminação, edição, sincronia musical, sound design, narrativa, acabamento...). Cada problema tem cena, causa,
agente responsável e tipo: limitação técnica, limitação do modelo ou direção criativa.

## 5. Tendências e nichos

- `registrar_tendencia`: uma observação datada com evidências (URLs). Força = observações em dias diferentes e
  fontes. Validar exige uma demonstração produzida. Moldes aprovados só mudam por `propor_mudanca_molde` + sua aprovação.
- `metodologia_do_nicho`: base geral (terror, história, engenharia, curiosidades, entretenimento) + o que foi aprendido.
- Rotina: agende no Hermes a skill `inteligencia-de-tendencias` (ex.: toda segunda).

## 6. Downloads de acervos

Alguns acervos exigem um contato no pedido (ex.: Wikimedia Commons). Coloque seu e-mail ou site em
`LAMPWORKS_CONTATO` (arquivo `.env` ou Ajustes). Sem isso, o LampWorks avisa em vez de tentar.

## Limites honestos

- O estúdio aprende técnicas que dá para executar com os motores locais (2D por código, 3D no Blender, FFmpeg,
  plugins de quadros). Personagens 3D rigados com atuação de cinema e render no nível de um filme de estúdio
  ainda não são viáveis em CPU.
- "Qualquer estilo" depende do que um plugin de quadros consegue desenhar e do hardware.
- Busca por conhecimento é por texto (sem acento, com ranking), não por significado.
