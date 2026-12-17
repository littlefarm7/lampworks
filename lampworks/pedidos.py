"""Pedidos prontos para copiar e colar no Hermes (o agente que pensa e escreve)."""

from __future__ import annotations


def gerais(canal: str = "", nicho: str = "") -> list[dict]:
    """Os pedidos mais usados, já com o nome do canal e o nicho quando existem."""
    canal = canal or "meu canal"
    nicho = nicho or "curiosidades"
    return [
        {"titulo": "Achar ideias",
         "texto": f"Use o LampWorks para caçar vídeos virais do nicho \"{nicho}\" e me mostre as 5 melhores "
                  "ideias novas (sem copiar nenhum vídeo)."},
        {"titulo": "Fazer um vídeo",
         "texto": f"Produza um vídeo para o canal \"{canal}\" no LampWorks com a melhor ideia guardada. "
                  "Escreva o roteiro, revise e me mostre quando ficar pronto."},
        {"titulo": "Agendar",
         "texto": f"Agende no YouTube os vídeos prontos do canal \"{canal}\" nos horários do Molde. "
                  "Antes de agendar, me mostre o título e o horário de cada um."},
        {"titulo": "Rotina diária",
         "texto": f"Todo dia às 7h: cace ideias do nicho \"{nicho}\", produza 1 vídeo para o canal \"{canal}\" "
                  "e me mande o resultado para eu aprovar o agendamento."},
        {"titulo": "Relatório",
         "texto": "Use o LampWorks e me mande o relatório dos canais: views, inscritos, receita e lucro do mês."},
    ]


def criar_molde() -> str:
    return ("Crie um Molde no LampWorks para um canal novo. Me faça poucas perguntas (nicho, idioma, "
            "formato e público) e escolha você o estilo de edição, a voz e as legendas.")


def molde_de_video() -> str:
    return ("Analise o vídeo de referência que eu enviei no LampWorks, olhe os quadros e complete o Molde "
            "com nicho, público, tom de voz e estilo.")


def angulos(titulo: str) -> str:
    return (f"Crie 5 ideias a partir do vídeo viral \"{titulo}\" (use instrucoes_angulos e salvar_angulos do "
            "LampWorks): mesmo tema, mesmo estilo e mesma estrutura de edição; roteiro, fatos e título sempre novos.")
