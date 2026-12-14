from matplotlib.ticker import MaxNLocator, FuncFormatter
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from regnemetoder import tall_med_komma
from valg import beskrivelser, sensorer


bla = "steelblue"
oransje = "darkorange"
gra = "gray"


def stil():
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "axes.titlepad": 8,
            "axes.labelpad": 5,
            "xtick.major.pad": 4,
            "ytick.major.pad": 4,
            "legend.fontsize": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.labelcolor": "darkslategray",
            "text.color": "darkslategray",
            "axes.edgecolor": "gray",
            "grid.color": "gainsboro",
            "grid.linewidth": 0.6,
            "axes.axisbelow": True,

            "figure.dpi": 120,
            "figure.max_open_warning": 0,
        }
    )


def vis_grafer(figurer, tittel=None):
    if not isinstance(figurer, list):
        figurer = [figurer]
    for figur in figurer:
        if tittel:
            figur.suptitle(tittel, fontsize=14)
            figur.tight_layout(rect=(0, 0, 1, 0.90))
        else:
            figur.tight_layout()


def nye_grafer(antall):
    figurer = []
    akser = []
    for _ in range(antall):
        figur, akse = plt.subplots(figsize=(7.2, 4.3))
        figurer.append(figur)
        akser.append(akse)
    return figurer, akser


def rutenett(valgte_sensorer):
    figurer, akser = nye_grafer(len(valgte_sensorer))
    for sensor, akse in zip(valgte_sensorer, akser):
        plassering = sensorer.index(sensor)
        beskrivelse = beskrivelser[plassering].split(' (', 1)[0]
        akse.set_title(sensor + ' · ' + beskrivelse, loc='left')
        akse.grid(axis='y')
        akse.yaxis.set_major_locator(MaxNLocator(4))
        akse.yaxis.set_major_formatter(FuncFormatter(tall_med_komma))
    return figurer, akser


def datoakse(akse, start, slutt):
    akse.set_xlabel("Dato")
    minste_avstand = max(pd.Timedelta(days=1), (slutt - start) / 14)
    faste = [start]
    for dato in pd.date_range(start.normalize(), slutt.normalize(), freq="MS"):
        if dato - faste[-1] >= minste_avstand and slutt - dato >= minste_avstand:
            faste.append(dato)
    if slutt - faste[-1] >= minste_avstand:
        faste.append(slutt)
    akse.set_xticks(faste)
    akse.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m."))
    akse.set_xlim(start, slutt)


def kalenderdogn(sensorverdier):
    """La kurven ha hull på datoer uten målinger."""
    indeks = pd.date_range(
        sensorverdier.dato_utc.min(), sensorverdier.dato_utc.max(), freq="D"
    )
    return (
        sensorverdier.set_index("dato_utc")
        .reindex(indeks)
        .rename_axis("dato_utc")
        .reset_index()
    )
