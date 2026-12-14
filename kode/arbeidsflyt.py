from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import matplotlib.pyplot as plt


def lag_metodeflyt():
    """Tegn fem hovedtrinn fra venstre mot høyre i et liggende oppsett."""
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
    })
    figur, akse = plt.subplots(figsize=(13.0, 2.8), facecolor="white")
    figur.subplots_adjust(left=0, right=1, bottom=0, top=1)
    akse.set(xlim=(0, 1), ylim=(0, 1))
    akse.axis("off")

    # Analysedelene samles i én boks. De er ikke påfølgende tidstrinn.
    trinn = [
        ("1. Datagrunnlag", "Sensormålinger\nog ruteplan"),
        ("2. Kontroll og\ndatavask", "Kontrollere og\nklargjøre målingene"),
        ("3. Bearbeiding", "Beregne volum og\ngjennomsnitt og\nkoble målingene\ntil ruten"),
        ("4. Analyse", "Undersøke mønstre\nog forskjeller"),
        ("5. Kontroll og\ntolkning", "Kontrollere\nberegningene og\nvurdere resultatene"),
    ]
    forste_boks_venstre = 0.022
    boks_bredde = 0.166
    boks_hoyde = 0.80
    boks_nederst = 0.10
    avstand_mellom_trinn = 0.197
    tekstfarge = "darkslategray"
    pilfarge = "slategray"

    for nummer, (tittel, beskrivelse) in enumerate(trinn):
        boks_venstre = forste_boks_venstre + nummer * avstand_mellom_trinn
        boks_midten = boks_venstre + boks_bredde / 2
        bakgrunn = "whitesmoke"
        if nummer == 3:
            bakgrunn = "aliceblue"
        akse.add_patch(FancyBboxPatch(
            (boks_venstre, boks_nederst), boks_bredde, boks_hoyde,
            boxstyle="round,pad=0.005,rounding_size=0.012",
            facecolor=bakgrunn, edgecolor="lightslategray", linewidth=1.2,
        ))
        akse.text(
            boks_midten, 0.80, tittel,
            fontsize=14, weight="bold", color=tekstfarge,
            ha="center", va="top", linespacing=1.2,
        )
        akse.text(
            boks_midten, 0.40, beskrivelse,
            fontsize=12, color=tekstfarge,
            ha="center", va="center", linespacing=1.3,
        )
        if nummer < len(trinn) - 1:
            neste_boks_venstre = boks_venstre + avstand_mellom_trinn
            akse.add_patch(FancyArrowPatch(
                (boks_venstre + boks_bredde + 0.006, 0.50),
                (neste_boks_venstre - 0.006, 0.50),
                arrowstyle="-|>", mutation_scale=14,
                linewidth=1.3, color=pilfarge,
            ))
    return figur
