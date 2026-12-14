import matplotlib.pyplot as plt
from grafstil import bla, nye_grafer, oransje, vis_grafer
from mellomtabeller import hent_tabell
from valg import tidsnavn_i_resultater


def lag_to_tidsalternativer():
    """Figur 23–26 sammenligner de to tidsantakelsene."""
    profil = hent_tabell('B12_to_tidsalternativer_dognprofil')
    faseprofil = hent_tabell('C08_to_tidsalternativer_faseprofil')
    sammen = hent_tabell('C09_to_tidsalternativer_fasesammenligning')
    sensorer = ['Hoved', 'FM05']
    fig, akser = nye_grafer(2)
    for sensor, akse in zip(sensorer, akser):
        for modell, farge in [('T2', bla), ('T4', oransje)]:
            data = profil[profil.sensor.eq(sensor) & profil.tidsmodell.eq(modell)].sort_values('klokkeslett')
            akse.plot(data.klokkeslett, data['median'], color=farge,
                      label=tidsnavn_i_resultater[modell])
            akse.fill_between(data.klokkeslett, data.p25, data.p75, color=farge, alpha=.14)
        akse.set_title(sensor, loc='left')
        akse.set_xlabel('Klokkeslett')
        akse.set_ylabel('Vannføring (l/min)')
        akse.set_xticks([0, 4, 8, 12, 16, 20, 23])
        akse.set_xlim(0, 23)
        akse.grid(axis='y')
        akse.legend()
    vis_grafer(fig, 'Døgnprofiler ved to tolkninger av sensortid')
    for sensor in ['FM05', 'Hoved']:
        lag_fasepaneler(faseprofil, sammen, sensor)


def tegn_fase_med_spredning(akse, faseprofil, sammen, sensor, modell):
    """Vis gjennomsnitt og kvartiler for timer med nok dager i både havn og seilas."""
    riktig_rad = (sammen.sensor == sensor) & (sammen.tidsmodell == modell)
    felles_timer = sammen.loc[riktig_rad, 'felles_klokketimer'].iloc[0]
    timer = []
    for time in felles_timer.split(','):
        timer.append(int(time))
    utvalg = faseprofil[
        (faseprofil.sensor == sensor)
        & (faseprofil.tidsmodell == modell)
        & faseprofil.klokkeslett.isin(timer)
    ]
    for fase, farge in [('Havn', bla), ('Seilas', oransje)]:
        data = utvalg[utvalg.fase.eq(fase)].sort_values('klokkeslett')
        akse.plot(data.klokkeslett, data.middel_l_min, color=farge, label=fase)
        akse.fill_between(data.klokkeslett, data.p25_l_min, data.p75_l_min, color=farge, alpha=.18)


def lag_fasepaneler(profil, sammen, sensor):
    """Figur 25 og 26 har samme skala for de to tidsantakelsene i hver figur."""
    omraade = 'Hovedområdet' if sensor == 'Hoved' else 'FM05'
    tittel = f'{omraade} i planlagt havn og seilas'
    fig, akser = plt.subplots(1, 2, figsize=(9, 4.5), sharey=True)
    for modell, akse in zip(('T2', 'T4'), akser):
        tegn_fase_med_spredning(akse, profil, sammen, sensor, modell)
        akse.set_title(tidsnavn_i_resultater[modell])
        akse.set_xticks(range(7, 20, 2))
        akse.grid(axis='y')
    akser[0].set_ylabel('Vannføring (l/min)')
    fig.suptitle(tittel, fontsize=16, y=.96)
    fig.supxlabel('Klokkeslett (antatt lokal skipstid)', y=.125)
    fig.legend(*akser[0].get_legend_handles_labels(), loc='lower center', ncol=2)
    fig.subplots_adjust(left=.11, right=.98, top=.80, bottom=.23, wspace=.12)
    return fig
