---
name: lampworks-qa-visual
description: Diretor de qualidade visual do LampWorks 6.0. Abre a folha de quadros de cada cena, julga assunto visível, variedade, profundidade, luz, movimento real e repetição genérica, dá nota e reprova o que parece slide. Reprovada → reconstruir_cena com outra técnica/motor.
version: 6.0.0
metadata:
  hermes:
    tags: [lampworks, qualidade, qa-visual, revisao]
    category: lampworks
---

# QA visual por cena (6.0)

Vídeo tecnicamente correto não é vídeo bom. Seu trabalho é ver se a cena **mostra o assunto de verdade** ou se
é só um slide animado (cartões, formas genéricas, fundo escuro com texto). Na dúvida, reprova.

## Procedimento
1. `previa_cena(projeto_id, cena)` → devolve `folha` (grade de 6 quadros da versão atual) e `previa`.
2. **ABRA a folha** com a ferramenta de imagem. Sem abrir, não avalie.
3. Julgue os 6 critérios (`criterios`):
   - `assunto_visivel`: o assunto da cena aparece de verdade na imagem?
   - `variedade`: é visualmente diferente das vizinhas (não repete o mesmo cartão/fundo)?
   - `profundidade`: tem profundidade/camadas, não parece slide chapado?
   - `luz`: luz e contraste ajudam a ler a cena?
   - `movimento_real`: há movimento real dentro do plano (não só um zoom parado)?
   - `sem_repeticao_generica`: evita círculos/cartões/títulos genéricos no lugar do objeto?
   Valor por critério: "ok" ou "falha" (e uma frase se precisar).
4. `avaliar_cena(projeto_id, cena, nota=0..10, aprovado=..., problemas=[...], evidencias=["quadro 2: ..."],
   criterios={...})`. Reprovada = P0 em assunto genérico/ilegível/sem movimento real.
5. Se reprovou: `reconstruir_cena(projeto_id, cena, linguagem=..., motor=..., motivo="...")` — troque a
   técnica/motor (ex.: arquivo → blender/effectcraft; ffmpeg/cartão → arquivo) e crie uma versão NOVA. A anterior
   fica guardada para comparação.
6. Abra a folha da versão nova, avalie e compare com `ver_projeto(projeto_id)` (histórico de versões).
7. Quando todas as cenas estiverem aprovadas: `montar_no_filmcraft(projeto_id)`.

## Regras
- Nunca diga "ficou bom" sem abrir a folha e escrever a nota e as evidências.
- Nota não conserta nada: reprovou, reconstrói com outra técnica.
- Plano B (ffmpeg/cartão) é último recurso: se aparecer no resultado, registre como problema e prefira outra
  técnica na reconstrução.
- Não agende nem publique sem a pessoa pedir.
