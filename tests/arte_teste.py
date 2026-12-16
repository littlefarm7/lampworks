"""Arte mínima (SVG) para cenas de teste: cada cena com um desenho diferente."""


def svg(k: int, w: int = 1920, h: int = 1080) -> str:
    cores = ["#c0392b", "#2980b9", "#27ae60", "#8e44ad", "#d35400", "#16a085"]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" '
            f'fill="#f2efe8"/><circle cx="{w * (0.3 + 0.08 * k):.0f}" cy="{h / 2:.0f}" r="{min(w, h) * 0.25:.0f}" '
            f'fill="{cores[k % 6]}"/><rect x="{w * 0.6:.0f}" y="{h * (0.2 + 0.05 * k):.0f}" width="{w * 0.2:.0f}" '
            f'height="{h * 0.3:.0f}" fill="#222"/></svg>')


def arte(k: int, w: int = 1920, h: int = 1080) -> dict:
    return {"tecnica": "animacao_2d", "camera": "zoom_in",
            "camadas": [{"svg": svg(k, w, h), "nome": f"desenho {k}", "entrada": "surgir", "som": "whoosh"}]}
