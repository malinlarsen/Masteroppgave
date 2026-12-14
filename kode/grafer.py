import matplotlib.pyplot as plt
import numpy as np
from grafstil import (
    bla,
    datoakse,
    gra,
    kalenderdogn,
    nye_grafer,
    oransje,
    rutenett,
    stil,
    vis_grafer,
)
from mellomtabeller import hent_tabell
from tidsgrafer import lag_to_tidsalternativer
from valg import minst_fasedager, sensorer


def lag_figurer():
    stil()
    lag_datadekning()
    lag_raverdier()
    lag_dognprofil()
    lag_dogn()
    lag_natt(['FM02', 'FM03'])
    lag_hovedforbruk()
    lag_natt(['FM05', 'FM06'])
    lag_hovedfase()
    lag_havn_seilas()
    lag_fm06_scenarier()
    lag_to_tidsalternativer()


def lag_datadekning():
    timeverdier = hent_tabell('B01_timeverdier_utc')
    # Figur 8. Datadekning per døgn.
    timeverdier["dato"] = timeverdier.tid_utc.dt.floor("D")
    datadekning = (
        timeverdier.groupby(["sensor", "dato"])
        .dekket_minutt.sum()
        .unstack("dato")
        / 1440
        * 100
    )
    fig, akse = plt.subplots(figsize=(12, 5))
    bilde = akse.imshow(
        datadekning.values,
        aspect="auto",
        vmin=0,
        vmax=100,
        cmap="Blues",
        interpolation="nearest",
    )
    akse.set_yticks(range(len(sensorer)), sensorer)
    siste_dato = len(datadekning.columns) - 1
    antall_mellomrom = min(5, siste_dato)
    ticks = [0]
    for nummer in range(1, antall_mellomrom + 1):
        ticks.append(round(nummer * siste_dato / antall_mellomrom))
    datoetiketter = []
    for plassering in ticks:
        datoetiketter.append(datadekning.columns[plassering].strftime("%d.%m."))
    akse.set_xticks(ticks, datoetiketter)
    akse.set_xlabel("Dato (2024)")
    fargeskala = fig.colorbar(bilde, ax=akse, pad=0.02)
    fargeskala.set_label("Datadekning (%)")
    vis_grafer(fig, 'Datadekning etter datavask')


def lag_raverdier():
    rakvantiler = hent_tabell('A06_raverdier_dognkvantiler')
    fig, akser = nye_grafer(2)
    for sensor, akse in zip(["FM07", "FM08"], akser):
        sensorverdier = kalenderdogn(rakvantiler[rakvantiler.sensor.eq(sensor)])
        akse.fill_between(
            sensorverdier.dato_utc,
            sensorverdier.p01,
            sensorverdier.p99,
            color="peru",
            alpha=0.32,
        )
        akse.plot(
            sensorverdier.dato_utc,
            sensorverdier["median"],
            color="saddlebrown",
            linewidth=1.7,
            marker=".",
            markersize=2.5,
        )
        akse.axhline(0, color=gra, lw=0.7)
        if sensor == "FM08":
            akse.set_yscale("linear")
            akse.set_ylim(-40000, 40000)
            akse.set_yticks([-35000, -20000, 0, 20000, 35000],
                           ["−35 000", "−20 000", "0", "20 000", "35 000"])
        else:
            akse.set_yscale("symlog", linthresh=50)
            akse.set_yticks([-10000, -100, 0, 100, 10000],
                           ["−10 000", "−100", "0", "100", "10 000"])
        akse.set_title(sensor, loc="left")
        akse.minorticks_off()
        akse.set_ylabel("Vannføring (l/min)")
        datoakse(akse, sensorverdier.dato_utc.min(), sensorverdier.dato_utc.max())
        akse.set_xlabel("Dato (UTC)")
        akse.grid(axis="y")
    vis_grafer(fig)


def lag_dognprofil():
    valgte_sensorer = ['FM02', 'FM03', 'FM05']
    dognprofil = hent_tabell("B03_dognprofil")
    # Figur 11–13. Kvartilene viser variasjonen mellom datoer.
    fig, akser = rutenett(valgte_sensorer)
    for sensor, akse in zip(valgte_sensorer, akser):
        sensorverdier = (
            dognprofil[dognprofil.sensor.eq(sensor)]
            .set_index("klokkeslett")
            .reindex(range(24))
        )
        akse.axvspan(1, 5, color="wheat", alpha=0.7)
        akse.fill_between(
            range(24), sensorverdier.p25, sensorverdier.p75, color=bla, alpha=0.18
        )
        akse.plot(range(24), sensorverdier["median"], color=bla, lw=1.8)
        akse.set_xticks([0, 4, 8, 12, 16, 20, 23])
        akse.set_xlim(0, 23)
        akse.set_xlabel("Klokkeslett")
        akse.set_ylabel("Vannføring (l/min)")
        akse.set_ylim(bottom=0)
    vis_grafer(fig, 'Vannføring gjennom døgnet')


def lag_dogn():
    valgte_sensorer = ['FM05']
    dognverdier = hent_tabell('B02_dognverdier_referansetid')
    # Figur 14. Gjennomsnittlig vannføring per døgn.
    fig, akser = rutenett(valgte_sensorer)
    for sensor, akse in zip(valgte_sensorer, akser):
        sensorverdier = dognverdier[dognverdier.sensor.eq(sensor)]
        akse.plot(
            sensorverdier.dato,
            sensorverdier.middel_l_min,
            color=bla,
            lw=1.3,
            marker=".",
            ms=2,
        )
        akse.set_ylabel("Vannføring (l/min)")
        akse.set_ylim(bottom=0)
        datoakse(akse, sensorverdier.dato.min(), sensorverdier.dato.max())
    vis_grafer(fig, 'Vannføring per døgn')


def lag_natt(valgte_sensorer):
    nattverdier = hent_tabell('B04_natt_01_05_referansetid')
    # Figur 15–16 og 18–19. Ringene markerer netter over 95. persentil.
    fig, akser = rutenett(valgte_sensorer)
    for sensor, akse in zip(valgte_sensorer, akser):
        sensorverdier = nattverdier[nattverdier.sensor.eq(sensor)]
        akse.plot(
            sensorverdier.dato,
            sensorverdier.middel_l_min,
            color=bla,
            lw=1.1,
            marker=".",
            ms=3,
        )
        if sensorverdier.middel_l_min.notna().any():
            akse.axhline(sensorverdier.middel_l_min.median(), color=gra, ls="--", lw=1)
        merket = sensorverdier[sensorverdier.over_p95]
        akse.scatter(
            merket.dato,
            merket.middel_l_min,
            facecolors="none",
            edgecolors=oransje,
            s=30,
            zorder=3,
        )
        akse.set_ylabel("Vannføring (l/min)")
        akse.set_ylim(bottom=0)
        datoakse(akse, sensorverdier.dato.min(), sensorverdier.dato.max())
    vis_grafer(fig, 'Vannføring om natten')


def lag_havn_seilas():
    valgte_sensorer = ['FM05']
    faseprofil = hent_tabell("C02_faseprofil_etter_klokkeslett")
    # Figur 21. Havn og seilas ved samme klokkeslett.
    fig, akser = rutenett(valgte_sensorer)
    for sensor, akse in zip(valgte_sensorer, akser):
        for fase, farge, linje in [("Havn", bla, "-"), ("Seilas", oransje, "--")]:
            sensorverdier = (
                faseprofil[(faseprofil.sensor.eq(sensor)) & faseprofil.fase.eq(fase)]
                .set_index("klokkeslett")
                .reindex(range(24))
            )
            sensorverdier.loc[sensorverdier.antall_dager < minst_fasedager, "middel_l_min"] = np.nan
            akse.plot(
                range(24),
                sensorverdier.middel_l_min,
                color=farge,
                ls=linje,
                lw=1.6,
                label=fase,
            )
        akse.set_xticks([0, 4, 8, 12, 16, 20, 23])
        akse.set_xlim(0, 23)
        akse.set_xlabel("Klokkeslett")
        akse.set_ylabel("Vannføring (l/min)")
        akse.set_ylim(bottom=0)
    akser[0].legend(ncol=2)
    vis_grafer(fig, 'Vannføring i havn og seilas')


def lag_hovedforbruk():
    """Figur 17 viser nattverdier for hovedområdet."""
    natt = hent_tabell('E23_hovedforbruk_natt')
    fig, akse = plt.subplots(figsize=(7.2, 4.3))
    akse.set_title('Hovedområdet · FM02 + FM03 − FM01 − FM04', loc='left')
    akse.plot(natt.dato, natt.middel_l_min, color=bla, marker='.', ms=4, lw=1.1,
              label='Gjennomsnitt per natt')
    akse.axhline(natt.nattmedian_l_min.iloc[0], color=gra, ls='--', label='Median')
    merket = natt[natt.over_p95]
    akse.scatter(merket.dato, merket.middel_l_min, facecolors='none', edgecolors=oransje,
                 s=45, zorder=3, label='Høye nattverdier')
    akse.set_ylabel('Vannføring (l/min)')
    akse.grid(axis='y')
    datoakse(akse, natt.dato.min(), natt.dato.max())
    akse.legend(loc='best')
    vis_grafer(fig, 'Vannføring i hovedområdet om natten')


def lag_hovedfase():
    profil = hent_tabell('E24_hovedforbruk_faseprofil')
    fig, akse = plt.subplots(figsize=(7.2, 4.3))
    for fase, farge, linje in [('Havn', bla, '-'), ('Seilas', oransje, '--')]:
        valgt = profil[profil.fase.eq(fase)].set_index('klokkeslett').reindex(range(24))
        verdier = valgt.middel_l_min.where(valgt.nok_datoer.eq(True))
        akse.plot(range(24), verdier, color=farge, ls=linje, lw=1.8, label=fase)
    akse.set_title('Gjennom døgnet', loc='left')
    akse.set_xlabel('Klokkeslett')
    akse.set_ylabel('Vannføring (l/min)')
    akse.set_xticks([0, 4, 8, 12, 16, 20, 23])
    akse.set_xlim(0, 23)
    akse.legend(loc='best')
    akse.grid(axis='y')
    vis_grafer(fig, 'Hovedområdet i havn og seilas')


def lag_fm06_scenarier():
    """Figur 22 viser tre behandlinger av FM06."""
    perioder = hent_tabell('E10_fm06_scenarier_periodeverdier')
    oppsummering = hent_tabell("E11_fm06_scenarier_oppsummering")
    farger = [bla, gra, oransje]
    linjer = ["-", "--", ":"]

    fig, dognakse = plt.subplots(figsize=(7.2, 4.3))

    for plassering, rad in enumerate(oppsummering.itertuples()):
        dogn = perioder[
            (perioder.behandling == rad.behandling) & (perioder.periode == "Døgn")
        ].sort_values("dato")
        dognakse.plot(
            dogn.dato,
            dogn.middel_l_min,
            color=farger[plassering],
            linestyle=linjer[plassering],
            linewidth=1.5,
            label=rad.beskrivelse,
        )
    dognakse.set_title("Gjennomsnitt per døgn", loc="left")
    dognakse.set_ylabel("Vannføring (l/min)")
    dognakse.set_ylim(bottom=min(0, perioder.middel_l_min.min()))
    dognakse.grid(axis="y")
    dognakse.legend(loc="lower left", ncol=3, fontsize=10, frameon=False)
    datoakse(dognakse, perioder.dato.min(), perioder.dato.max())

    vis_grafer(fig, 'FM06 med ulike behandlinger av negative verdier')
