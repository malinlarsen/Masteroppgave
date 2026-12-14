import numpy as np
import pandas as pd
from mellomtabeller import hent_tabell, husk_tabell
from regnemetoder import (
    hele_sekunder,
    hoy_nattverdi,
    nedre_kvartil,
    ovre_kvartil,
    summer_liter,
)
from valg import minst_dogndekning, minst_fasedager, minst_nattdekning, sensorer


def grupper_perioder(timegrunnlag, minutter):
    # Et klokkeskift kan endre lengden på et døgn eller en natt.
    tidsfelt = "forventet_dogn_minutt" if minutter == 1440 else "forventet_natt_minutt"
    periodeverdier = timegrunnlag.groupby(["sensor", "dato"]).agg(
        observert_liter=("observert_liter", summer_liter),
        dekket_minutt=("dekket_minutt", "sum"),
        forventet_minutt=(tidsfelt, "first"),
    ).reset_index()
    periodeverdier["dekning"] = periodeverdier.dekket_minutt / periodeverdier.forventet_minutt
    periodeverdier["middel_l_min"] = (
        periodeverdier.observert_liter / periodeverdier.dekket_minutt.replace(0, np.nan)
    )
    entydig_periode = periodeverdier.forventet_minutt.gt(0)
    entydig_periode &= np.isfinite(periodeverdier.forventet_minutt)
    periodeverdier.loc[~entydig_periode, 'middel_l_min'] = np.nan
    periodeverdier["observert_m3"] = periodeverdier.observert_liter / 1000
    return periodeverdier


def fase_for_timer(tider, havn):
    """Finn planlagt fase."""
    # Timer som inneholder både havn og seilas, får verdien «Overgang».
    timestart = hele_sekunder(tider).to_numpy()
    timeslutt = timestart + np.timedelta64(1, "h")
    havneankomster = hele_sekunder(havn.ankomst_utc).to_numpy()
    havneavganger = hele_sekunder(havn.avgang_utc).to_numpy()
    fase = np.full(len(timestart), "Ukjent", dtype=object)
    # Seilas krever kjente havneopphold på begge sider.
    fase[(timestart >= havneankomster.min()) & (timeslutt <= havneavganger.max())] = (
        "Seilas"
    )
    for ankomst, avgang in zip(havneankomster, havneavganger):
        overlapper = (timestart < avgang) & (timeslutt > ankomst)
        fase[overlapper] = "Overgang"
        fase[(timestart >= ankomst) & (timeslutt <= avgang)] = "Havn"
    return fase


def faseoppsummering(timegrunnlag, sensorliste=None):
    """Sammenlign havn og seilas med lik vekt på hver felles klokktime."""
    gyldig = timegrunnlag[
        timegrunnlag.fase.isin(["Havn", "Seilas"]) & timegrunnlag.middel_l_min.notna()
    ]
    if {'observert_liter', 'dekket_minutt'}.issubset(gyldig.columns):
        gyldig = gyldig.groupby(['sensor', 'dato', 'klokkeslett', 'fase']).agg(
            observert_liter=('observert_liter', 'sum'),
            dekket_minutt=('dekket_minutt', 'sum')).reset_index()
        gyldig['middel_l_min'] = gyldig.observert_liter / gyldig.dekket_minutt
    profil = (
        gyldig.groupby(["sensor", "klokkeslett", "fase"])
        .agg(
            middel_l_min=("middel_l_min", "mean"),
            median_l_min=("middel_l_min", "median"),
            p25_l_min=("middel_l_min", nedre_kvartil),
            p75_l_min=("middel_l_min", ovre_kvartil),
            antall_dager=("dato", "nunique"),
        )
        .reset_index()
    )
    resultater = []
    if sensorliste is None:
        sensorliste = sensorer
    for sensor in sensorliste:
        sensorprofil = profil[profil.sensor.eq(sensor)]
        gjennomsnitt_per_fase = sensorprofil.pivot(
            index="klokkeslett", columns="fase", values="middel_l_min"
        )
        dager_per_fase = sensorprofil.pivot(
            index="klokkeslett", columns="fase", values="antall_dager"
        )
        if not {"Havn", "Seilas"}.issubset(gjennomsnitt_per_fase.columns):
            continue
        # Bruk bare klokketimer med nok datoer både i havn og på seilas.
        nok_havnedager = dager_per_fase["Havn"] >= minst_fasedager
        nok_seilasdager = dager_per_fase["Seilas"] >= minst_fasedager
        valgt = gjennomsnitt_per_fase[nok_havnedager & nok_seilasdager]
        if valgt.empty:
            continue
        felles_klokketimer = valgt.index.tolist()
        ukorrigert_per_fase = (
            gyldig[gyldig.sensor.eq(sensor)].groupby("fase").middel_l_min.mean()
        )
        havn_gjennomsnitt = valgt["Havn"].mean()
        seilas_gjennomsnitt = valgt["Seilas"].mean()
        forskjell = havn_gjennomsnitt - seilas_gjennomsnitt
        prosentforskjell = np.nan
        if seilas_gjennomsnitt != 0:
            prosentforskjell = 100 * forskjell / seilas_gjennomsnitt
        resultater.append(
            {
                "sensor": sensor,
                "felles_klokketimer": ",".join(map(str, felles_klokketimer)),
                "antall_felles_klokketimer": len(felles_klokketimer),
                "havn_standardisert_l_min": havn_gjennomsnitt,
                "seilas_standardisert_l_min": seilas_gjennomsnitt,
                "forskjell_havn_minus_seilas_l_min": forskjell,
                "forskjell_prosent_av_seilas": prosentforskjell,
                "havn_ukorrigert_l_min": ukorrigert_per_fase.get("Havn", np.nan),
                "seilas_ukorrigert_l_min": ukorrigert_per_fase.get("Seilas", np.nan),
            }
        )
    return profil, pd.DataFrame(resultater)


def bygg_analysetabeller(timeverdier, havn):
    timegrunnlag = timeverdier.copy()
    # 1. Beregn gjennomsnitt for døgn med nok måletid.
    dognverdier = grupper_perioder(timegrunnlag, 1440)
    dognverdier.loc[dognverdier.dekning < minst_dogndekning, "middel_l_min"] = np.nan
    husk_tabell(dognverdier, "B02_dognverdier_referansetid")
    # 2. Sammenlign samme klokktime på ulike datoer.
    # En gjentatt klokktime teller bare én gang per dato.
    per_klokketime = timegrunnlag.groupby(['sensor', 'dato', 'klokkeslett'])
    dato_timer = per_klokketime.agg(
        liter=('observert_liter', summer_liter),
        minutter=('dekket_minutt', 'sum')).reset_index()
    dato_timer['middel_l_min'] = dato_timer.liter / dato_timer.minutter.replace(0, np.nan)
    antall_gyldige = per_klokketime.middel_l_min.count()
    dato_timer.loc[antall_gyldige.to_numpy() == 0, 'middel_l_min'] = np.nan
    dognprofil = (
        dato_timer.groupby(["sensor", "klokkeslett"])
        .middel_l_min.agg(
            median="median",
            p25=nedre_kvartil,
            p75=ovre_kvartil,
            antall="count",
        )
        .reset_index()
    )
    husk_tabell(dognprofil, "B03_dognprofil")
    # 3. Natten varer fra kl. 01 til kl. 05.
    nattverdier = grupper_perioder(
        timegrunnlag[timegrunnlag.klokkeslett.between(1, 4)], 240
    )
    nattverdier.loc[nattverdier.dekning < minst_nattdekning, "middel_l_min"] = np.nan
    # Marker netter over 95. persentil for hver sensor.
    netter_per_sensor = nattverdier.groupby("sensor").middel_l_min
    nattverdier["typisk_natt_l_min"] = netter_per_sensor.transform("median")
    nattverdier["p95_natt_l_min"] = netter_per_sensor.transform(hoy_nattverdi)
    nattverdier["over_p95"] = nattverdier.middel_l_min > nattverdier.p95_natt_l_min
    husk_tabell(nattverdier, "B04_natt_01_05_referansetid")
    # 4. Koble hver time til planlagt havn, seilas, overgang eller ukjent.
    timegrunnlag["fase"] = fase_for_timer(timegrunnlag.tid_utc, havn)
    husk_tabell(timegrunnlag, "C01_timer_med_planlagt_driftsfase")
    faseprofil, fasesammenligning = faseoppsummering(timegrunnlag)
    husk_tabell(faseprofil, "C02_faseprofil_etter_klokkeslett")
    husk_tabell(fasesammenligning, "C03_fasesammenligning_standardisert")
    vurderbare = timegrunnlag[timegrunnlag.dato.notna()]
    assert np.isclose(dognverdier.observert_liter.sum(), vurderbare.observert_liter.sum())
    assert np.isclose(dognverdier.dekket_minutt.sum(), vurderbare.dekket_minutt.sum())
    assert dognverdier.dekning.dropna().le(1 + 1e-8).all()
    assert nattverdier.dekning.dropna().le(1 + 1e-8).all()
    assert not timegrunnlag.duplicated(["sensor", "tid_utc"]).any()
    lag_fm06_scenarietabeller(timeverdier)


def fm06_scenarioperioder(timeverdier, alternativetimer):
    """Figur 22 viser døgnene, tabell 6 oppsummerer nettene."""
    scenarier = [
        ("standard", "Negative utelates"),
        ("signert", "Negative beholdes"),
        ("hypotetisk_absolutt", "Absoluttverdi"),
    ]
    standard = timeverdier[timeverdier.sensor == "FM06"].copy()
    standard["behandling"] = "standard"
    alle_timer = pd.concat([standard, alternativetimer], ignore_index=True)
    assert not alle_timer.duplicated(["behandling", "tid_utc"]).any()

    perioder = []
    for behandling, beskrivelse in scenarier:
        timer = alle_timer[alle_timer.behandling == behandling]
        assert len(timer) > 0, f"Mangler FM06-behandling: {behandling}"
        for periode, minutter, min_dekning in [
            ("Døgn", 1440, minst_dogndekning),
            ("Natt", 240, minst_nattdekning),
        ]:
            valgt = timer
            if periode == "Natt":
                valgt = timer[timer.klokkeslett.between(1, 4)]
            tabell = grupper_perioder(valgt, minutter)
            tabell.loc[tabell.dekning < min_dekning, "middel_l_min"] = np.nan
            tabell["behandling"] = behandling
            tabell["beskrivelse"] = beskrivelse
            tabell["periode"] = periode
            perioder.append(tabell)
    perioder = pd.concat(perioder, ignore_index=True)

    # Tabell 6 bruker alle godkjente netter for hver behandling.
    oppsummering = []
    for behandling, beskrivelse in scenarier:
        natt = perioder[(perioder.behandling == behandling) & (perioder.periode == "Natt")]
        oppsummering.append({
            "behandling": behandling,
            "beskrivelse": beskrivelse,
            "godkjente_netter": int(natt.middel_l_min.count()),
            "median_natt_alle_l_min": natt.middel_l_min.median(),
        })
    return perioder, pd.DataFrame(oppsummering)


def lag_fm06_scenarietabeller(timeverdier):
    """Beregn døgn- og nattverdier for figur 22."""

    alternativetimer = hent_tabell('B06_timeverdier_scenarier')
    perioder, oppsummering = fm06_scenarioperioder(timeverdier, alternativetimer)
    husk_tabell(perioder, "E10_fm06_scenarier_periodeverdier")
    husk_tabell(oppsummering, "E11_fm06_scenarier_oppsummering")
