#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beregninger og resultatgrafer i Spyder.

Kjør hele filen med F5. Den leser originaldata fra datagrunnlag/
og viser 19 grafer (figur 8–26) og ti tabeller i Spyder.

T4 antar lokal sensortid og bruker foregående havns klokke til neste
ankomst. T2 antar UTC i sensorfilen. Begge tidsantakelsene er ubekreftede.
Hovedberegningen er betinget: FM02 + FM03 − FM01 − FM04.
"""

# %% Mappen med originaldataene
from pathlib import Path

prosjektmappe = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
if prosjektmappe.name == "kode":
    prosjektmappe = prosjektmappe.parent
if prosjektmappe == Path.home() and not (prosjektmappe / "datagrunnlag").is_dir():
    prosjektmappe = Path.home() / "Documents" / "Masteoppgave" / "data"

tabeller = {}


# %% Valg for analysen


hoved_tidsmodell = "T4"  # Foregående havns tid frem til neste ankomst.
tidsnavn_i_resultater = {
    "T2": "Antatt UTC i sensorfilen",
    "T4": "Antatt lokal sensortid",
}
lengste_gap_sekunder = 120  # Ingen fylling over lengre hull i standardanalysen.
minst_timedekning = 0.80
minst_dogndekning = 0.90
minst_nattdekning = 0.90
# PT900-manualen, vedlegg A.1, s. 125. Diameterne er fra Ship Planner
# 24.11.2026, punkt 8. Grensen gjelder måleområdet, ikke normal drift.
pt900_ovre_hastighet_m_s = 12.19
indre_rordiameter_mm = {
    "FM01": 50, "FM02": 127, "FM03": 127, "FM04": 50,
    "FM05": 83, "FM06": 72, "FM07": 19, "FM08": 19,
}

minst_fasedager = 5

# Eksterne regneforutsetninger fra Ship Planners rapport om et annet skip.
# Byssen følger rapportens avsnitt 9.2.2. For hovedområdet er 15 %
# et eget sammenligningseksempel i tillegg til rapportens 20 % (kap. 10).
sparing_prosent = [15, 20]
sparing_vannkostnad_usd_m3 = 1.87  # Historisk rapportfaktor, avsnitt 7.3.1.
sparing_co2_kg_m3 = 3.6  # Rapportfaktor, avsnitt 7.3.1.
sparing_ro_kwh_m3 = 4.42  # Rapportens RO-eksempel, avsnitt 7.1.8.
sparing_evap_kwh_m3 = 6.0  # Separat EVAP-eksempel, avsnitt 7.1.8.


# %% Små regnefunksjoner


import numpy as np


def ovre_maalomraade_l_min(sensor):
    """Regn om øvre målehastighet til vannføring ved oppgitt indre diameter."""
    radius_meter = indre_rordiameter_mm[sensor] / 2000
    areal_m2 = np.pi * radius_meter ** 2
    vannforing_m3_s = pt900_ovre_hastighet_m_s * areal_m2
    return vannforing_m3_s * 60_000


def summer_liter(verdier):
    # min_count=1 skiller manglende målinger fra målt nullforbruk.
    return verdier.sum(min_count=1)


def nedre_kvartil(verdier):
    return verdier.quantile(0.25)


def ovre_kvartil(verdier):
    return verdier.quantile(0.75)


def hoy_nattverdi(verdier):
    return verdier.quantile(0.95)


def tall_med_komma(verdi, plassering):
    tekst = f"{verdi:g}"
    return tekst.replace(".", ",")


# %% Les målinger og beregn liter


from zoneinfo import ZoneInfo
import pandas as pd

mappe = prosjektmappe
datamappe = mappe / "datagrunnlag"
sensorer = ["FM01", "FM02", "FM03", "FM04", "FM05", "FM06", "FM07", "FM08"]
beskrivelser = [
    "Retur kaldt vann",
    "Tilført kaldt vann (Ship Planner 24.11.2026)",
    "Tilført varmt vann",
    "Retur kaldt vann",
    "Bysse: tilført kaldt vann",
    "Bysse: tilført varmt vann",
    "Bysse: retur kaldt vann",
    "Bysse: retur varmt vann",
]

SONER = {
    "Mexico": "America/Cancun",
    "Belize": "America/Belize",
    "Honduras": "America/Tegucigalpa",
    "United States of America": "America/New_York",
    "Bahamas": "America/Nassau",
    "Aruba": "America/Aruba",
    "Curacao": "America/Curacao",
    "Grenada": "America/Grenada",
    "Antigua and Barbuda": "America/Antigua",
    "United States Virgin Islands": "America/St_Thomas",
    "Dominican Republic": "America/Santo_Domingo",
    "Jamaica": "America/Jamaica",
    "Cayman Islands": "America/Cayman",
    "St. Maarten": "America/Lower_Princes",
    "Sint Maarten": "America/Lower_Princes",
    "Puerto Rico": "America/Puerto_Rico",
}


def husk_tabell(tabell, navn):
    tabeller[navn] = tabell.copy()


def les_metadata():
    """Les bare de fire sikre feltene før feilformatert connectioninfo."""
    linjer = (datamappe / "sensors-metadata.csv").read_text().splitlines()
    assert linjer[0].split(",")[:4] == ["subtag", "datatag", "tagname", "unit"]
    metadatarader = []
    for linje in linjer[1:]:
        if linje:
            metadatarader.append(linje.split(",", 4)[:4])
    metadata = pd.DataFrame(
        metadatarader,
        columns=["subtag", "datatag", "tagname", "unit"],
    )
    assert len(metadata) == 24 and metadata.subtag.is_unique
    vannforingsmetadata = metadata[metadata.tagname.eq("flow")]
    assert (
        set(vannforingsmetadata.datatag) == set(sensorer)
        and vannforingsmetadata.unit.eq("l/min").all()
    )
    malepunkter = pd.read_csv(datamappe / "sensors-water.csv")
    assert malepunkter.datatag.is_unique and set(malepunkter.datatag) == set(sensorer)


def les_rute():
    """Bevar kildefelter og konverter havnetider med IANA-tidssoner."""
    rute = pd.read_excel(datamappe / "Norwegian_Jade_Itinerary_2024.xls", engine="xlrd")
    rute = rute.fillna("").astype(str).map(str.strip)
    rute["dato"] = pd.to_datetime(rute.Date, format="%d-%b-%Y")
    assert (
        rute.dato.is_unique and rute.dato.diff().dropna().eq(pd.Timedelta(days=1)).all()
    )
    rute["tidssone"] = ""
    rute["ankomst_utc"] = pd.NaT
    rute["avgang_utc"] = pd.NaT
    for radnummer, rad in rute.iterrows():
        if rad.Location == "At Sea":
            assert rad["Arrival Time"] == "" and rad["Departure Time"] == ""
            continue
        if not pd.Timestamp("2024-03-14") <= rad.dato <= pd.Timestamp("2024-06-27"):
            continue
        tidssone = SONER.get(rad.Country)
        if rad.Location == "Philipsburg":
            tidssone = "America/Lower_Princes"
        if tidssone is None:
            raise ValueError(f"Mangler tidssone for {rad.Location}, {rad.Country}")
        rute.loc[radnummer, "tidssone"] = tidssone
        for kildefelt, tidskolonne in [
            ("Arrival Time", "ankomst_utc"),
            ("Departure Time", "avgang_utc"),
        ]:
            lokalt_tidspunkt = pd.Timestamp(f"{rad.dato.date()} {rad[kildefelt]}")
            rute.loc[radnummer, tidskolonne] = (
                lokalt_tidspunkt.tz_localize(ZoneInfo(tidssone))
                .tz_convert("UTC")
                .tz_localize(None)
            )
        if rute.loc[radnummer, "avgang_utc"] <= rute.loc[radnummer, "ankomst_utc"]:
            raise ValueError("Havneopphold krysser midnatt; må kontrolleres manuelt.")
    husk_tabell(rute, "A03_ruteplan_kontrollert")
    havn = rute.dropna(subset=["ankomst_utc", "avgang_utc"]).copy()
    assert (
        havn.ankomst_utc.iloc[1:].to_numpy() >= havn.avgang_utc.iloc[:-1].to_numpy()
    ).all()
    return havn


def integrer(tid, verdi, gyldig, start, slutt, intervall_tillatt):
    """Beregn liter og målt tid for hver time med trapesmetoden.

    Et målepar brukes bare når begge punkter er godkjent og avstanden
    mellom dem er høyst 120 sekunder. Lange hull fylles ikke.
    """
    # 1. Sett hver måling på samme rad som den neste målingen.
    sekunder = tid.to_numpy(dtype="datetime64[s]").astype("int64")
    punkter = pd.DataFrame({
        "sekund": sekunder,
        "vannforing": np.asarray(verdi, dtype=float),
        "gyldig": np.asarray(gyldig, dtype=bool),
    })
    par = pd.DataFrame({
        "fra": punkter.sekund,
        "til": punkter.sekund.shift(-1),
        "vann_fra": punkter.vannforing,
        "vann_til": punkter.vannforing.shift(-1),
        "gyldig_fra": punkter.gyldig,
        "gyldig_til": punkter.gyldig.shift(-1),
    }).iloc[:-1].copy()
    par["varighet"] = par.til - par.fra

    # 2. Begge punkter må kunne brukes. Ikke bind over klokkeskift.
    godkjent = par.gyldig_fra & par.gyldig_til
    godkjent = godkjent & (par.varighet > 0)
    godkjent = godkjent & (par.varighet <= lengste_gap_sekunder)
    godkjent = godkjent & np.asarray(intervall_tillatt, dtype=bool)
    brukbare = par[godkjent].copy()
    hele_minutter = (brukbare.til - brukbare.fra) / 60
    gjennomsnitt = (brukbare.vann_fra + brukbare.vann_til) / 2
    liter_for_deling = np.sum(gjennomsnitt.to_numpy() * hele_minutter.to_numpy())

    # 3. Et målepar kan krysse en timegrense. Fordel det på de to timene.
    neste_time = (brukbare.fra // 3600 + 1) * 3600
    krysser_grensen = brukbare.til > neste_time
    kryssende = brukbare[krysser_grensen].copy()
    grense = neste_time[krysser_grensen]
    andel = (grense - kryssende.fra) / (kryssende.til - kryssende.fra)
    endring = kryssende.vann_til - kryssende.vann_fra
    vann_ved_grense = kryssende.vann_fra + andel * endring

    forste_del = brukbare.copy()
    forste_del.loc[krysser_grensen, "til"] = grense
    forste_del.loc[krysser_grensen, "vann_til"] = vann_ved_grense
    andre_del = kryssende.copy()
    andre_del["fra"] = grense
    andre_del["vann_fra"] = vann_ved_grense
    deler = pd.concat([forste_del, andre_del], ignore_index=True)

    # 4. Liter = gjennomsnittlig vannføring × antall minutter.
    minutter = (deler.til - deler.fra).to_numpy() / 60
    vann_fra = deler.vann_fra.to_numpy()
    vann_til = deler.vann_til.to_numpy()
    liter = (vann_fra + vann_til) / 2 * minutter

    # 5. Summer liter og minutter per time.
    start_sekund = start.value // 10**9
    timenummer = ((deler.fra.to_numpy() - start_sekund) // 3600).astype(int)
    antall_timer = int((slutt - start).total_seconds() // 3600)
    volum = np.bincount(timenummer, weights=liter, minlength=antall_timer).astype(float)
    dekning = np.bincount(timenummer, weights=minutter, minlength=antall_timer).astype(float)
    assert np.all(dekning <= 60 + 1e-8)
    assert np.isclose(volum.sum(), liter_for_deling, rtol=1e-10)
    volum[dekning == 0] = np.nan

    return volum, dekning


def lag_alternativ(sensor, timer, navn, alternative_liter, alternative_minutter, perioder):
    scenariegrunnlag = pd.DataFrame(
        {
            "sensor": sensor,
            "tid_utc": timer,
            "behandling": navn,
            "observert_liter": alternative_liter,
            "dekket_minutt": alternative_minutter,
        }
    )
    scenariegrunnlag["dekning"] = alternative_minutter / 60
    minutter_med_data = scenariegrunnlag.dekket_minutt.replace(0, np.nan)
    scenariegrunnlag["middel_l_min"] = scenariegrunnlag.observert_liter / minutter_med_data
    scenariegrunnlag.loc[
        scenariegrunnlag.dekning < minst_timedekning, "middel_l_min"
    ] = np.nan
    scenariegrunnlag = lokale_timer(scenariegrunnlag, perioder)
    return scenariegrunnlag


def bygg_grunnlag():
    les_metadata()
    havn = les_rute()
    alle_malinger = pd.read_csv(datamappe / "sensor_data_validated_2.csv")
    assert set(alle_malinger.columns) == {
        "created_time",
        "subtag",
        "value",
        "checkpoint_id",
        "raw_sensor_data_id",
        "processing_type",
        "id",
    }
    forventede_navn = []
    for sensor in sensorer:
        forventede_navn.append(sensor + "_flow")
    assert set(alle_malinger.subtag) == set(forventede_navn)
    ramalinger = alle_malinger[alle_malinger.processing_type.eq("raw")].copy()
    outlier_malinger = alle_malinger[alle_malinger.processing_type.ne("raw")]
    # Sjekk at raw og outlier har samme måleverdier før vi velger raw.
    assert set(outlier_malinger.processing_type) == {"outlier"}
    koblingsnokkel = ["created_time", "subtag", "raw_sensor_data_id"]
    sammenkoblede_malinger = ramalinger.merge(
        outlier_malinger,
        on=koblingsnokkel,
        suffixes=("_raw", "_outlier"),
        validate="one_to_one",
    )
    assert len(sammenkoblede_malinger) == len(ramalinger) == len(outlier_malinger)
    assert sammenkoblede_malinger.value_raw.eq(
        sammenkoblede_malinger.value_outlier
    ).all()
    del alle_malinger, outlier_malinger, sammenkoblede_malinger
    # Begge tidsantakelsene bruker de samme råmålingene.
    ramalinger['tid_utc'] = pd.to_datetime(ramalinger.created_time, errors='raise')
    assert ramalinger.tid_utc.notna().all() and ramalinger.id.is_unique
    kildegrunnlag = {}
    hovedgrunnlag = {}
    perioder = klokkeperioder(havn)
    for sensor in sensorer:
        kilde = ramalinger[ramalinger.subtag.eq(sensor + '_flow')].copy()
        kildegrunnlag[sensor] = kilde
        hovedgrunnlag[sensor] = sensor_omregning(kilde, hoved_tidsmodell, perioder)
    starttider = []
    sluttider = []
    for data in hovedgrunnlag.values():
        starttider.append(data.tid_utc.min())
        sluttider.append(data.tid_utc.max())
    start = min(starttider).floor('D')
    slutt = max(sluttider).ceil('D')
    timer = pd.date_range(start, slutt, freq="h", inclusive="left")
    timeblokker = []
    kvalitet = []
    diagnostikk = []
    scenarieblokker = []
    balansegrunnlag = {}
    for sensor in sensorer:
        sensordata = (
            hovedgrunnlag[sensor]
            .sort_values("tid_utc")
            .copy()
        )
        duplikater = sensordata.duplicated("tid_utc", keep=False)
        konflikt = (
            sensordata.loc[duplikater].groupby("tid_utc").value.nunique().gt(1).sum()
        )
        if konflikt:
            raise ValueError(f"Motstridende verdier på samme tidspunkt: {sensor}")
        sensordata = sensordata.drop_duplicates("tid_utc").reset_index(drop=True)
        # Bevar måletidspunktene. Samme time med lik dekningsprosent
        # betyr ikke nødvendigvis at sensorene målte samtidig.
        balansegrunnlag[sensor] = sensordata[['tid_utc', 'value', 'klokkeperiode']].copy()
        vannforing = pd.to_numeric(sensordata.value, errors="coerce").to_numpy()
        endelig_tallverdi = np.isfinite(vannforing)
        ovre_grense = ovre_maalomraade_l_min(sensor)
        innenfor_ovre_grense = endelig_tallverdi & (np.abs(vannforing) <= ovre_grense)
        gyldig = innenfor_ovre_grense & (vannforing >= 0)
        klokkeperioder_per_punkt = sensordata.klokkeperiode.to_numpy()
        samme_klokkeperiode = klokkeperioder_per_punkt[:-1] == klokkeperioder_per_punkt[1:]
        volum, minutt = integrer(
            sensordata.tid_utc, vannforing, gyldig, start, slutt,
            intervall_tillatt=samme_klokkeperiode,
        )
        timegrunnlag = pd.DataFrame(
            {
                "sensor": sensor,
                "tid_utc": timer,
                "observert_liter": volum,
                "dekket_minutt": minutt,
            }
        )
        timegrunnlag["dekning"] = minutt / 60
        minutter_med_data = timegrunnlag.dekket_minutt.replace(0, np.nan)
        timegrunnlag["middel_l_min"] = timegrunnlag.observert_liter / minutter_med_data
        timegrunnlag.loc[timegrunnlag.dekning < minst_timedekning, "middel_l_min"] = (
            np.nan
        )
        timegrunnlag = lokale_timer(timegrunnlag, perioder)
        minutt = timegrunnlag.dekket_minutt.to_numpy()
        timeblokker.append(timegrunnlag)
        kildeverdier = pd.to_numeric(kildegrunnlag[sensor].value, errors='coerce').to_numpy()
        kvalitet.append(
            {
                'sensor': sensor,
                'antall_raw': len(kildeverdier),
                'uavklarte_tidspunkter': len(kildeverdier) - len(sensordata),
                'negative': int((kildeverdier < 0).sum()),
                'tidsdekning_helt_kalendervindu': minutt.sum() / (len(timer) * 60),
            }
        )
        if sensor in ["FM07", "FM08"]:
            sensordata["dato_utc"] = sensordata.tid_utc.dt.floor("D")
            dognkvantiler = (
                sensordata.groupby("dato_utc").value.quantile([0.01, 0.5, 0.99]).unstack()
            )
            dognkvantiler.columns = ["p01", "median", "p99"]
            dognkvantiler["sensor"] = sensor
            diagnostikk.append(dognkvantiler.reset_index())

        # Alternative behandlinger av negative verdier med samme øvre målegrense.
        if sensor == "FM06":
            for behandling, tillatt, alternativ_vannforing in [
                (
                    "signert",
                    innenfor_ovre_grense,
                    vannforing,
                ),
                (
                    "hypotetisk_absolutt",
                    innenfor_ovre_grense,
                    np.abs(vannforing),
                ),
            ]:
                alternative_liter, alternative_minutter = integrer(
                    sensordata.tid_utc, alternativ_vannforing, tillatt, start, slutt,
                    intervall_tillatt=samme_klokkeperiode,
                )
                alternativ = lag_alternativ(sensor, timer, behandling, alternative_liter, alternative_minutter, perioder)
                scenarieblokker.append(alternativ)
    timegrunnlag = pd.concat(timeblokker, ignore_index=True)
    husk_tabell(pd.DataFrame(kvalitet), "A05_datakvalitet")
    husk_tabell(pd.concat(diagnostikk), "A06_raverdier_dognkvantiler")
    husk_tabell(timegrunnlag, "B01_timeverdier_utc")
    husk_tabell(pd.concat(scenarieblokker, ignore_index=True), "B06_timeverdier_scenarier")

    bygg_vannbalanse_scenario(
        balansegrunnlag, start, slutt
    )

    bygg_tidsammenligning(kildegrunnlag, havn)
    return timegrunnlag, havn


# %% Lokal tid og lengden på døgn og natt


def les_hovedperioder():
    """Les den kontrollerte ruteplanen, og lag perioder med samme klokke."""

    rute = hent_tabell('A03_ruteplan_kontrollert')
    havn = rute.dropna(subset=['ankomst_utc', 'avgang_utc'])
    return klokkeperioder(havn)


def lokale_timer(timeverdier, perioder):
    """Koble hele UTC-timer til antatt lokal tid og beregn periodenes lengde.

    En time som krysser et klokkeskift utelates. Vi gjetter ikke hvor mye av
    den som hører til hver lokal time. Manglende tid gir manglende volum.
    """

    resultat = timeverdier.copy()
    tider = pd.DatetimeIndex(resultat.tid_utc)
    tidsavvik = np.full(len(resultat), np.nan)
    for periode in perioder.itertuples(index=False):
        hel_time = tider >= periode.fra_utc
        hel_time &= tider + pd.Timedelta(hours=1) <= periode.til_utc
        tidsavvik[hel_time] = periode.offset

    resultat['offset_timer'] = tidsavvik
    resultat['referansetid'] = resultat.tid_utc + pd.to_timedelta(tidsavvik, unit='h')
    resultat['dato'] = resultat.referansetid.dt.floor('D')
    resultat['klokkeslett'] = resultat.referansetid.dt.hour
    resultat['klokketime_vurderbar'] = np.isfinite(tidsavvik)

    ugyldig_time = ~resultat.klokketime_vurderbar
    for kolonne in resultat.columns:
        er_volum = kolonne.endswith('_liter') or kolonne == 'observert_liter'
        er_minutter = kolonne.endswith('dekket_minutt')
        if er_volum or kolonne == 'middel_l_min':
            resultat.loc[ugyldig_time, kolonne] = np.nan
        elif er_minutter or kolonne == 'dekning':
            resultat.loc[ugyldig_time, kolonne] = 0.

    # En normal natt har 240 minutter, men et klokkeskift kan endre dette.
    datoer = resultat.dato.dropna().unique()
    for navn, kolonne in [('Døgn', 'forventet_dogn_minutt'),
                          ('Natt', 'forventet_natt_minutt')]:
        lengder = {}
        for dato in datoer:
            dato = pd.Timestamp(dato)
            lengder[dato] = forventet_minutter(dato, navn, perioder)
        resultat[kolonne] = resultat.dato.map(lengder)
    return resultat


# %% Målinger på samme tidspunkt


SENSORER_BALANSE = ["FM01", "FM02", "FM03", "FM04", "FM05", "FM06", "FM07"]


def beregn_delvolum(punktverdier, venstre, hoyre, andel_fra, andel_til, minutter):
    """Beregn liter mellom to tidspunkter inne i et målepar.

    andel_fra og andel_til angir hvor langt inn i måleparet vi er.
    En andel på 0,5 betyr midt mellom målingene. Vi bruker rett linje.
    """
    # Ubrukbare målepar er markert utenfor funksjonen og summeres aldri.
    # En intern plassholder hindrer regning med uendelige verdier.
    verdier = punktverdier.copy()
    verdier[~np.isfinite(verdier)] = 0
    vann_ved_forste_punkt = verdier[venstre]
    vann_ved_neste_punkt = verdier[hoyre]
    endring = vann_ved_neste_punkt - vann_ved_forste_punkt
    vann_fra = vann_ved_forste_punkt + andel_fra * endring
    vann_til = vann_ved_forste_punkt + andel_til * endring
    gjennomsnitt = (vann_fra + vann_til) / 2
    return gjennomsnitt * minutter


def felles_timegrunnlag(sensordata, start, slutt):
    """Integrer alle syv strømmer bare der alle har gyldige nabopunkter.

    Samle måletidspunkter og timegrenser til små delintervaller. Hver sensors
    rette linje evalueres ved begge endene av hvert delintervall. Dermed blir
    asynkrone avlesninger sammenlignet på samme faktiske tid, uten avrunding
    av tidsstempler eller fylling over hull. Intervallene er halvåpne [fra,til).
    """
    sensorliste = SENSORER_BALANSE
    timer = pd.date_range(start, slutt, freq="h", inclusive="left")
    # asi8 gir tidspunkt som heltall i nanosekunder.
    timegrenser = pd.date_range(start, slutt, freq="h").asi8
    tidsserier = {}
    alle_grenser = [timegrenser]
    for sensor in sensorliste:
        data = sensordata[sensor]
        tidspunkt = pd.DatetimeIndex(data.tid_utc).asi8
        verdi = np.asarray(data.value, dtype=float)
        if len(tidspunkt) > 1:
            assert np.all(np.diff(tidspunkt) > 0), sensor
        tidsserier[sensor] = (tidspunkt, verdi)
        alle_grenser.append(tidspunkt[(tidspunkt >= start.value) & (tidspunkt <= slutt.value)])

    grenser_tid = np.unique(np.concatenate(alle_grenser))
    fra_tid = grenser_tid[:-1]
    til_tid = grenser_tid[1:]
    felles_gyldig = np.ones(len(fra_tid), dtype=bool)
    liter_per_sensor = {}
    minutter = (til_tid - fra_tid) / (60 * 10**9)

    for sensor in sensorliste:
        tidspunkt, verdi = tidsserier[sensor]
        if len(tidspunkt) < 2:
            felles_gyldig[:] = False
            liter_per_sensor[sensor] = np.zeros(len(fra_tid))
            continue
        # Finn måleparet rundt delintervallet. Gyldighetskravene hindrer ekstrapolasjon.
        venstre = np.searchsorted(tidspunkt, fra_tid, side="right") - 1
        venstre = np.clip(venstre, 0, len(tidspunkt) - 2)
        hoyre = venstre + 1
        gap = tidspunkt[hoyre] - tidspunkt[venstre]
        ovre_grense = ovre_maalomraade_l_min(sensor)
        gyldig_punkt = np.isfinite(verdi) & (np.abs(verdi) <= ovre_grense)
        if sensor != "FM06":
            gyldig_punkt &= verdi >= 0
        gyldig_intervall = (
            (fra_tid >= tidspunkt[venstre])
            & (til_tid <= tidspunkt[hoyre])
            & (gap <= lengste_gap_sekunder * 10**9)
            & gyldig_punkt[venstre]
            & gyldig_punkt[hoyre]
        )
        periode = sensordata[sensor].klokkeperiode.to_numpy()
        gyldig_intervall &= periode[venstre] == periode[hoyre]
        felles_gyldig &= gyldig_intervall
        andel_fra = (fra_tid - tidspunkt[venstre]) / gap
        andel_til = (til_tid - tidspunkt[venstre]) / gap

        if sensor == "FM06":
            # Absoluttverdi er bare et hypotetisk alternativ for FM06.
            verdi = np.abs(verdi)
        liter_per_sensor[sensor] = beregn_delvolum(
            verdi, venstre, hoyre, andel_fra, andel_til, minutter)

    timeindeks = ((fra_tid[felles_gyldig] - start.value) // (3600 * 10**9)).astype(int)
    dekket_minutt = np.bincount(timeindeks, weights=minutter[felles_gyldig], minlength=len(timer))
    assert np.all(dekket_minutt <= 60 + 1e-8)
    resultat = pd.DataFrame({"tid_utc": timer, "felles_dekket_minutt": dekket_minutt})
    for sensor, liter in liter_per_sensor.items():
        volum = np.bincount(timeindeks, weights=liter[felles_gyldig], minlength=len(timer)).astype(float)
        volum[dekket_minutt == 0] = np.nan
        resultat[f"{sensor.lower()}_liter"] = volum
    # Separate tilførsler ifølge Ship Planner 24.11.2026. Returgrensen er uavklart.
    tilfort_liter = resultat.fm02_liter + resultat.fm03_liter
    etter_fm01_liter = tilfort_liter - resultat.fm01_liter
    resultat["hoved_liter"] = etter_fm01_liter - resultat.fm04_liter
    return resultat


def bygg_vannbalanse_scenario(sensordata, start, slutt):
    timer = felles_timegrunnlag(sensordata, start, slutt)
    timer = klokkegrunnlag(timer)
    husk_tabell(timer, 'B07_vannbalanse_felles_timer')
    grunnlag = timer.copy()
    grunnlag['sensor'] = 'Hoved'
    grunnlag['observert_liter'] = grunnlag.hoved_liter
    grunnlag['dekket_minutt'] = grunnlag.felles_dekket_minutt
    dogn = grupper_perioder(grunnlag, 1440)
    dogn['godkjent_dogn'] = dogn.dekning.ge(minst_dogndekning - 1e-12)
    husk_tabell(dogn, 'E12_vannbalanse_dogn')


# %% Omregning av sensortid


def klokkeperioder(havn):
    """Perioder med konstant offset; hele seilasen gis en ytterantakelse.

    Lokal havnetid hentes fra kildefeltene, ikke fra sensorens døgnmønster.
    Periodene avgrenser bare rutegrunnlaget; ingen ekstrapolering utenfor.
    """
    havn = havn.sort_values('ankomst_utc').reset_index(drop=True)
    lokal_ankomst = pd.to_datetime(havn.dato.dt.strftime('%Y-%m-%d') + ' ' + havn['Arrival Time'])
    offset = (lokal_ankomst - havn.ankomst_utc).dt.total_seconds().to_numpy() / 3600
    if not np.equal(offset, np.round(offset)).all():
        raise ValueError('Scenariokoden krever hele offsettimer i denne ruten.')
    fra = [havn.ankomst_utc.iloc[0]]
    avvik = [int(offset[0])]
    for havnenummer in range(1, len(havn)):
        if offset[havnenummer] == avvik[-1]:
            continue
        grense = havn.ankomst_utc.iloc[havnenummer]
        fra.append(grense)
        avvik.append(int(offset[havnenummer]))
    return pd.DataFrame({'fra_utc': fra,
        'til_utc': fra[1:] + [havn.avgang_utc.iloc[-1]], 'offset': avvik})


def finn_utc(lokale_tider, perioder):
    """Returner UTC bare når nøyaktig én klokkeperiode passer.

    Fremoverstilt klokke kan gi null kandidater, bakoverstilt flere.
    Kilde-ID eller eksportrekkefølge brukes ikke til å gjette en kandidat.
    """
    lokal = pd.DatetimeIndex(lokale_tider)
    antall = np.zeros(len(lokal), dtype=int)
    utc = np.full(len(lokal), np.datetime64('NaT'), dtype='datetime64[ns]')
    periodeindeks = np.full(len(lokal), -1, dtype=int)
    for periodenummer, periode in enumerate(perioder.itertuples(index=False)):
        kandidat = lokal - pd.Timedelta(hours=periode.offset)
        passer = (kandidat >= periode.fra_utc) & (kandidat < periode.til_utc)
        antall[passer] += 1
        utc[passer] = kandidat.to_numpy()[passer]
        periodeindeks[passer] = periodenummer
    utc[antall != 1] = np.datetime64('NaT')
    periodeindeks[antall != 1] = -1
    return pd.DatetimeIndex(utc), antall, periodeindeks


def forventet_minutter(dato, periode, perioder):
    """Faktisk lengde mellom lokale grenser, også gjennom klokkeskift."""
    if periode == 'Døgn':
        fra, til = dato, dato + pd.Timedelta(days=1)
    else:
        fra, til = dato + pd.Timedelta(hours=1), dato + pd.Timedelta(hours=5)
    utc, antall, _ = finn_utc(pd.DatetimeIndex([fra, til]), perioder)
    if not np.equal(antall, 1).all() or utc[1] <= utc[0]:
        return np.nan
    return (utc[1] - utc[0]).total_seconds() / 60


def sensor_omregning(data, modell, perioder):
    """Bevar kilde-ID; utelat uavklart tid og alle kolliderende tidspunkter."""
    resultat = data.copy()
    lokal = pd.DatetimeIndex(pd.to_datetime(resultat.created_time))
    if modell == 'T4':
        tidspunkt, antall, periodenum = finn_utc(lokal, perioder)
    else:
        tidspunkt = lokal
        antall = np.ones(len(lokal), dtype=int)
        periodenum = np.full(len(lokal), -1, dtype=int)
        for i, rad in enumerate(perioder.itertuples(index=False)):
            passer = (tidspunkt >= rad.fra_utc) & (tidspunkt < rad.til_utc)
            periodenum[passer] = i
        antall[periodenum < 0] = 0
    resultat['tid_utc'] = tidspunkt
    resultat['klokkeperiode'] = periodenum
    kollisjon = resultat.tid_utc.notna() & resultat.duplicated('tid_utc', keep=False)
    vurderbar_tid = (antall == 1) & ~kollisjon
    uavklarte_tider = resultat.loc[~vurderbar_tid, 'created_time']
    resultat = resultat[vurderbar_tid].sort_values('tid_utc').reset_index(drop=True)
    # Bryt målepar som omslutter et uavklart tidspunkt i kildens klokke.
    resultat['lokal_kildetid'] = pd.to_datetime(resultat.created_time)
    if len(uavklarte_tider) and len(resultat):
        uklare = np.sort(pd.to_datetime(uavklarte_tider).to_numpy())
        lokal_ns = resultat.lokal_kildetid.to_numpy()
        venstre = np.searchsorted(uklare, lokal_ns[:-1], side='right')
        hoyre = np.searchsorted(uklare, lokal_ns[1:], side='left')
        bryt = np.zeros(len(resultat), dtype=bool)
        bryt[1:] = hoyre > venstre
        resultat['klokkeperiode'] = resultat.klokkeperiode.astype(str) + ':' + np.cumsum(bryt).astype(str)
    return resultat


def merk_timer(timer, perioder, havn):
    """Tildel lokal time og planlagt fase; klokkeskifttimer utelates."""
    timer = timer.copy()
    tid = pd.DatetimeIndex(timer.tid_utc)
    avvik = np.full(len(timer), np.nan)
    for rad in perioder.itertuples(index=False):
        # Kun hele timer innenfor én klokkeperiode kan brukes.
        passer = (tid >= rad.fra_utc) & (tid + pd.Timedelta(hours=1) <= rad.til_utc)
        avvik[passer] = rad.offset
    timer['offset_timer'] = avvik
    timer['klokketid'] = timer.tid_utc + pd.to_timedelta(np.nan_to_num(avvik), unit='h')
    timer.loc[~np.isfinite(avvik), 'klokketid'] = pd.NaT
    timer['dato'] = timer.klokketid.dt.floor('D')
    timer['klokkeslett'] = timer.klokketid.dt.hour
    timer['fase'] = fase_for_timer(timer.tid_utc, havn)
    timer['klokketime_vurderbar'] = np.isfinite(avvik)
    timer.loc[~timer.klokketime_vurderbar, 'dekket_minutt'] = 0.
    timer.loc[~timer.klokketime_vurderbar, ['observert_liter', 'middel_l_min']] = np.nan
    return timer


def summer_netter(timer, perioder):
    utvalg = timer[timer.klokkeslett.between(1, 4)]
    # Summer de målte literne og minuttene hver for seg for hver dato.
    datogrupper = utvalg.groupby('dato')
    oppsummering = datogrupper[['observert_liter']].agg(summer_liter)
    oppsummering['dekket_minutt'] = datogrupper['dekket_minutt'].sum()
    oppsummering = oppsummering.reset_index()
    lengder = []
    for dato in oppsummering.dato:
        lengder.append(forventet_minutter(dato, 'Natt', perioder))
    oppsummering['forventet_minutt'] = lengder
    oppsummering['dekning'] = oppsummering.dekket_minutt / oppsummering.forventet_minutt
    oppsummering['godkjent'] = oppsummering.forventet_minutt.gt(0) & oppsummering.dekning.ge(minst_nattdekning - 1e-12)
    middel = oppsummering.observert_liter / oppsummering.dekket_minutt.replace(0, np.nan)
    oppsummering['middel_l_min'] = middel.where(oppsummering.godkjent)
    return oppsummering


def sensor_timer(data, sensor, start, slutt):
    vann = data.value.to_numpy(float)
    ovre_grense = ovre_maalomraade_l_min(sensor)
    gyldig = np.isfinite(vann) & (np.abs(vann) <= ovre_grense)
    gyldig &= vann >= 0
    samme_periode = data.klokkeperiode.to_numpy()[:-1] == data.klokkeperiode.to_numpy()[1:]
    volum, minutter = integrer(data.tid_utc, vann, gyldig, start, slutt,
        intervall_tillatt=samme_periode)
    minuttverdier = pd.Series(minutter).replace(0, np.nan)
    middel = (pd.Series(volum) / minuttverdier).to_numpy()
    middel[minutter / 60 < minst_timedekning] = np.nan
    return pd.DataFrame({'tid_utc': pd.date_range(start, slutt, freq='h', inclusive='left'),
        'observert_liter': volum, 'dekket_minutt': minutter, 'middel_l_min': middel})


# %% Sammenlign UTC og lokal sensortid


def beregn_tidsammenligning(sensordata, havn):
    alle_netter = []
    alle_profiler = []
    alle_faser = []
    alle_sammen = []
    perioder = klokkeperioder(havn)
    for modell in ['T2', 'T4']:
        omregnet = {}
        for nummer in range(1, 8):
            sensor = f'FM{nummer:02d}'
            omregnet[sensor] = sensor_omregning(sensordata[sensor], modell, perioder)
        starttider = []
        sluttider = []
        for data in omregnet.values():
            starttider.append(data.tid_utc.min())
            sluttider.append(data.tid_utc.max())
        start = min(starttider).floor('D')
        slutt = max(sluttider).ceil('D')
        modell_timer = []
        for sensor in ['FM05', 'FM06']:
            timer = sensor_timer(omregnet[sensor], sensor, start, slutt)
            timer = merk_timer(timer, perioder, havn)
            timer['sensor'] = sensor
            modell_timer.append(timer)
        # Samme felles FM01–FM07-tid som hovedberegningen i B07.
        felles = felles_timegrunnlag(omregnet, start, slutt)
        hoved = pd.DataFrame({'tid_utc': felles.tid_utc,
                              'observert_liter': felles.hoved_liter,
                              'dekket_minutt': felles.felles_dekket_minutt})
        hoved['middel_l_min'] = hoved.observert_liter / hoved.dekket_minutt.replace(0, np.nan)
        hoved.loc[hoved.dekket_minutt.lt(60 * minst_timedekning - 1e-12), 'middel_l_min'] = np.nan
        hoved = merk_timer(hoved, perioder, havn)
        hoved['sensor'] = 'Hoved'
        modell_timer.append(hoved)
        timer = pd.concat(modell_timer, ignore_index=True)
        timer['tidsmodell'] = modell
        for sensor, data in timer.groupby('sensor'):
            natt = summer_netter(data, perioder)
            natt['sensor'] = sensor
            natt['tidsmodell'] = modell
            alle_netter.append(natt)
        # Ett gjennomsnitt per dato/klokketime. Kvartiler gjelder datoene.
        timer = timer[timer.sensor.isin(['Hoved', 'FM05'])]
        gyldig = timer[timer.middel_l_min.notna()]
        dato = gyldig.groupby(['sensor', 'dato', 'klokkeslett']).agg(
            liter=('observert_liter', 'sum'), minutter=('dekket_minutt', 'sum')).reset_index()
        dato['middel_l_min'] = dato.liter / dato.minutter
        profil = dato.groupby(['sensor', 'klokkeslett']).middel_l_min.agg(
            median='median', p25=nedre_kvartil, p75=ovre_kvartil, antall='count').reset_index()
        alle_profiler.append(profil.assign(tidsmodell=modell))
        faseprofil, sammen = faseoppsummering(timer, sensorliste=['Hoved', 'FM05'])
        alle_faser.append(faseprofil.assign(tidsmodell=modell))
        alle_sammen.append(sammen.assign(tidsmodell=modell))
    netter = pd.concat(alle_netter, ignore_index=True)
    oppsummering = []
    for sensor, data in netter.groupby('sensor'):
        godkjente = data[data.godkjent]
        for modell in ['T2', 'T4']:
            egne = godkjente[godkjente.tidsmodell.eq(modell)]
            oppsummering.append({'sensor': sensor, 'tidsmodell': modell,
                'godkjente_netter': len(egne), 'nattmedian_l_min': egne.middel_l_min.median()})
    return (pd.concat(alle_profiler, ignore_index=True),
            pd.concat(alle_faser, ignore_index=True),
            pd.concat(alle_sammen, ignore_index=True), pd.DataFrame(oppsummering))


def bygg_tidsammenligning(sensordata, havn):
    tabeller = beregn_tidsammenligning(sensordata, havn)
    navn = ['B12_to_tidsalternativer_dognprofil', 'C08_to_tidsalternativer_faseprofil',
            'C09_to_tidsalternativer_fasesammenligning', 'E27_to_tidsalternativer_oppsummering']
    for tabell, tabellnavn in zip(tabeller, navn):
        husk_tabell(tabell, tabellnavn)


# %% Døgn, natt og driftsfase


def klokkegrunnlag(timeverdier):
    perioder = les_hovedperioder()
    return lokale_timer(timeverdier, perioder)


def grupper_perioder(timegrunnlag, minutter):
    grupper = timegrunnlag.groupby(["sensor", "dato"])
    periodeverdier = grupper.agg(
        observert_liter=("observert_liter", summer_liter),
        dekket_minutt=("dekket_minutt", "sum"),
    ).reset_index()
    nevnerfelt = 'forventet_natt_minutt'
    if minutter == 1440:
        nevnerfelt = 'forventet_dogn_minutt'
    forventet = grupper[nevnerfelt].first().reset_index(name='forventet_minutt')
    periodeverdier = periodeverdier.merge(forventet, on=['sensor', 'dato'], validate='one_to_one')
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
    """Klassifiser bare hele timer.

    [ankomst,avgang) er havn. Hele timer mellom kjente havneopphold er
    planlagt seilas. En time som krysser grensen blir 'Overgang'.
    Utenfor ruteplanens sammenhengende datoperiode blir tiden 'Ukjent'.
    """
    timestart = tider.to_numpy(dtype="datetime64[ns]")
    timeslutt = timestart + np.timedelta64(1, "h")
    havneankomster = havn.ankomst_utc.to_numpy(dtype="datetime64[ns]")
    havneavganger = havn.avgang_utc.to_numpy(dtype="datetime64[ns]")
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
    """Lik vekt til felles klokketimer; ingen årsakstolkning eller p-verdier.

    Minst fem ulike dager i begge faser for hver inkluderte klokktime.
    Ett gyldig timegjennomsnitt per dato og sensor har samme vekt.
    """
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
        felles = (
            dager_per_fase.reindex(columns=["Havn", "Seilas"])
            .ge(minst_fasedager)
            .all(axis=1)
        )
        felles_klokketimer = gjennomsnitt_per_fase.index[felles].tolist()
        valgt = gjennomsnitt_per_fase.loc[felles_klokketimer]
        ukorrigert_per_fase = (
            gyldig[gyldig.sensor.eq(sensor)].groupby("fase").middel_l_min.mean()
        )
        if len(valgt):
            havn_gjennomsnitt = valgt["Havn"].mean()
            seilas_gjennomsnitt = valgt["Seilas"].mean()
            prosentforskjell = np.nan
            if seilas_gjennomsnitt != 0:
                forskjell = havn_gjennomsnitt - seilas_gjennomsnitt
                prosentforskjell = 100 * forskjell / seilas_gjennomsnitt
            resultater.append(
                {
                    "sensor": sensor,
                    "felles_klokketimer": ",".join(map(str, felles_klokketimer)),
                    "antall_felles_klokketimer": len(felles_klokketimer),
                    "havn_standardisert_l_min": havn_gjennomsnitt,
                    "seilas_standardisert_l_min": seilas_gjennomsnitt,
                    "forskjell_havn_minus_seilas_l_min": havn_gjennomsnitt
                    - seilas_gjennomsnitt,
                    "forskjell_prosent_av_seilas": prosentforskjell,
                    "havn_ukorrigert_l_min": ukorrigert_per_fase.get("Havn", np.nan),
                    "seilas_ukorrigert_l_min": ukorrigert_per_fase.get(
                        "Seilas", np.nan
                    ),
                }
            )
    return profil, pd.DataFrame(resultater)


def bygg_analysetabeller(timeverdier, havn):
    timegrunnlag = klokkegrunnlag(timeverdier)
    # 1. Døgn: 24 × 60 = 1440 minutter.
    dognverdier = grupper_perioder(timegrunnlag, 1440)
    dognverdier.loc[dognverdier.dekning < minst_dogndekning, "middel_l_min"] = np.nan
    husk_tabell(dognverdier, "B02_dognverdier_referansetid")
    # 2. Døgnprofil: sammenlign samme klokktime på tvers av datoer.
    # En gjentatt lokal klokktime skal ha én verdi per dato, ikke to stemmer.
    dato_timer = timegrunnlag.groupby(['sensor', 'dato', 'klokkeslett']).agg(
        liter=('observert_liter', summer_liter),
        minutter=('dekket_minutt', 'sum')).reset_index()
    dato_timer['middel_l_min'] = dato_timer.liter / dato_timer.minutter.replace(0, np.nan)
    nok_timer = timegrunnlag.groupby(['sensor', 'dato', 'klokkeslett']).middel_l_min.count()
    dato_timer.loc[nok_timer.to_numpy() == 0, 'middel_l_min'] = np.nan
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
    # 3. Natt: timer som starter kl. 01, 02, 03 og 04, i alt 240 minutter.
    nattverdier = grupper_perioder(
        timegrunnlag[timegrunnlag.klokkeslett.between(1, 4)], 240
    )
    nattverdier.loc[nattverdier.dekning < minst_nattdekning, "middel_l_min"] = np.nan
    # P95 markerer netter for videre undersøkelse.
    nattverdier["typisk_natt_l_min"] = nattverdier.groupby(
        "sensor"
    ).middel_l_min.transform("median")
    nattverdier["p95_natt_l_min"] = nattverdier.groupby(
        "sensor"
    ).middel_l_min.transform(hoy_nattverdi)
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
    alternativer = alternativetimer[
        (alternativetimer.sensor == "FM06")
        & alternativetimer.behandling.isin(
            ["signert", "hypotetisk_absolutt"]
        )
    ].copy()
    alle_timer = pd.concat([standard, alternativer], ignore_index=True)
    assert not alle_timer.duplicated(["behandling", "tid_utc"]).any()
    alle_timer = klokkegrunnlag(alle_timer)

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
    """Les eksisterende scenarietimer; lag én felles kilde til figur 22."""

    alternativetimer = hent_tabell('B06_timeverdier_scenarier')
    perioder, oppsummering = fm06_scenarioperioder(timeverdier, alternativetimer)
    husk_tabell(perioder, "E10_fm06_scenarier_periodeverdier")
    husk_tabell(oppsummering, "E11_fm06_scenarier_oppsummering")


# %% Eksempler på vannsparing


def lag_grunnlag(timer, dogn):
    """Summer eksisterende delvolum på de samme godkjente datoene."""
    godkjente = dogn.loc[dogn.godkjent_dogn, 'dato']
    utvalg = timer[timer.dato.isin(godkjente)].copy()
    utvalg = utvalg[utvalg.felles_dekket_minutt.gt(0)]
    if utvalg.empty:
        raise ValueError('Ingen godkjent måletid til spareberegningen.')
    felt = ['fm05_liter', 'fm06_liter', 'hoved_liter']
    if utvalg[felt].isna().any().any():
        raise ValueError('Mangler komponentvolum på felles måletid.')
    kaldt = utvalg.fm05_liter.sum() / 1000
    varmt_absolutt = utvalg.fm06_liter.sum() / 1000
    hoved = utvalg.hoved_liter.sum() / 1000
    dekket_timer = utvalg.felles_dekket_minutt.sum() / 60
    rader = []
    for navn, beskrivelse, volum in [
        ('hoved', 'Betinget hovedvolum FM02 + FM03 - FM01 - FM04', hoved),
        ('bysse_absolutt', 'Tilført byssevann FM05 + hypotetisk abs(FM06)',
         kaldt + varmt_absolutt),
    ]:
        rader.append({
            'grunnlag': navn, 'beskrivelse': beskrivelse,
            'referanse_m3': volum, 'fm05_m3': kaldt,
            'hypotetisk_fm06_abs_m3': varmt_absolutt,
            'godkjente_dogn': len(godkjente), 'dekket_timer': dekket_timer,
            'fra_dato': godkjente.min(), 'til_dato': godkjente.max(),
            'tidsmodell': hoved_tidsmodell,
            'kilde': 'B07_vannbalanse_felles_timer;E12_vannbalanse_dogn',
            'nettoforbruk_bekreftet': False,
        })
    return pd.DataFrame(rader)


def lag_sparetabell(grunnlag):
    """Vis konsekvensen dersom antatt reduksjon faktisk lar seg gjennomføre.

    Hele reduksjonen antas her å redusere vannproduksjon én til én.
    RO og EVAP er separate produksjonsalternativer og skal aldri summeres.
    Kostnad og CO2 bruker rapportens egne faktorer, ikke RO/EVAP-regnestykket.
    Ingen ekstra varmtvannsenergi eller avløpsbesparelse legges til.
    """
    rader = []
    for rad in grunnlag.itertuples(index=False):
        for prosent in sparing_prosent:
            spart_m3 = rad.referanse_m3 * prosent / 100
            rader.append({
                'grunnlag': rad.grunnlag, 'beskrivelse': rad.beskrivelse,
                'reduksjon_prosent': prosent, 'referanse_m3': rad.referanse_m3,
                'beregnet_reduksjon_m3': spart_m3,
                'ro_alternativ_kwh': spart_m3 * sparing_ro_kwh_m3,
                'evap_alternativ_kwh': spart_m3 * sparing_evap_kwh_m3,
                'rapportkostnad_usd': spart_m3 * sparing_vannkostnad_usd_m3,
                'rapport_co2_kg': spart_m3 * sparing_co2_kg_m3,
            })
    return pd.DataFrame(rader)


def bygg_vannsparing():
    timer = hent_tabell('B07_vannbalanse_felles_timer')
    dogn = hent_tabell('E12_vannbalanse_dogn')
    grunnlag = lag_grunnlag(timer, dogn)
    sparing = lag_sparetabell(grunnlag)
    husk_tabell(grunnlag, 'E21_vannsparing_grunnlag')
    husk_tabell(sparing, 'E22_vannsparing_scenarier')


# %% Hovedforbruk om natten og i havn og seilas


def beregn_hovedforbruk(timer, faser):
    """Bruk eksisterende volum og tid, ikke forskjellen mellom sensormiddel."""
    grunnlag = timer.copy()
    grunnlag['sensor'] = 'Hoved'
    grunnlag['observert_liter'] = grunnlag.hoved_liter
    grunnlag['dekket_minutt'] = grunnlag.felles_dekket_minutt
    grunnlag['middel_l_min'] = grunnlag.observert_liter / grunnlag.dekket_minutt.replace(0, np.nan)
    nok_tid = grunnlag.dekket_minutt.ge(60 * minst_timedekning - 1e-12)
    grunnlag.loc[~nok_tid, 'middel_l_min'] = np.nan
    fasefelt = faser[['tid_utc', 'fase']].drop_duplicates()
    if fasefelt.tid_utc.duplicated().any():
        raise ValueError('Motstridende faser for samme time.')
    grunnlag = grunnlag.merge(fasefelt, on='tid_utc', how='left', validate='one_to_one')

    # Natt bruker alt observert volum i vinduet, også korte dekkede timer.
    # Kravet på 90 % vurderes for hele natten, ikke time for time.
    nattimer = grunnlag[grunnlag.klokkeslett.between(1, 4)]
    natt = grupper_perioder(nattimer, 240)
    natt['godkjent_natt'] = natt.forventet_minutt.gt(0) & natt.dekning.ge(minst_nattdekning - 1e-12)
    natt['middel_l_min'] = natt.middel_l_min.where(natt.godkjent_natt)
    godkjente_verdier = natt.middel_l_min.dropna()
    natt['nattmedian_l_min'] = godkjente_verdier.median()
    natt['p95_l_min'] = godkjente_verdier.quantile(0.95)
    natt['over_p95'] = natt.middel_l_min.gt(natt.p95_l_min)

    profil, _ = faseoppsummering(grunnlag, sensorliste=['Hoved'])
    profil['nok_datoer'] = profil.antall_dager.ge(minst_fasedager)
    return natt, profil


def bygg_hovedforbruk():
    timer = hent_tabell('B07_vannbalanse_felles_timer')
    faser = hent_tabell('C01_timer_med_planlagt_driftsfase')
    natt, profil = beregn_hovedforbruk(timer, faser)
    husk_tabell(natt, 'E23_hovedforbruk_natt')
    husk_tabell(profil, 'E24_hovedforbruk_faseprofil')


# %% Tabell 1–10 i masteren


def tabeller_til_masteren(tabeller):
    """Lag tabell 1–10 fra beregningstabellene som ligger i minnet."""
    resultat = {}
    # FM02 er kald tilførsel ifølge Ship Planner (24.11.2026). Kildemerket Mixed beholdes.
    rader = []
    for nummer, sensor in enumerate(sensorer):
        kategori = 'Hovedforbruk'
        if nummer >= 4:
            kategori = 'Bysse'
        beskrivelse = beskrivelser[nummer].replace('Bysse: ', '')
        beskrivelse = beskrivelse.replace(' (Ship Planner 24.11.2026)', '')
        beskrivelse = beskrivelse[0].upper() + beskrivelse[1:]
        rader.append([sensor, kategori, beskrivelse])
    resultat[1] = pd.DataFrame(rader, columns=['Sensor', 'Kategori', 'Beskrivelse'])

    dogn = tabeller['B02_dognverdier_referansetid']
    natt = tabeller['B04_natt_01_05_referansetid']
    kvalitet = tabeller['A05_datakvalitet'][[
        'sensor', 'antall_raw', 'negative', 'uavklarte_tidspunkter',
        'tidsdekning_helt_kalendervindu']].copy()
    kvalitet['tidsdekning_helt_kalendervindu'] *= 100
    kvalitet.columns = ['Sensor', 'Råpunkter', 'Negative verdier',
                        'Uavklart tid', 'Dekning (%)']
    for sensor in sensorer:
        sensor_dogn = dogn[dogn.sensor.eq(sensor)]
        sensor_natt = natt[natt.sensor.eq(sensor)]
        rad = kvalitet.Sensor.eq(sensor)
        kvalitet.loc[rad, 'Godkjente døgn'] = sensor_dogn.middel_l_min.count()
        kvalitet.loc[rad, 'Godkjente netter'] = sensor_natt.middel_l_min.count()
    kvalitet['Godkjente døgn'] = kvalitet['Godkjente døgn'].astype(int)
    kvalitet['Godkjente netter'] = kvalitet['Godkjente netter'].astype(int)
    resultat[2] = kvalitet

    resultat[3] = pd.DataFrame([
        ['Energi ved omvendt osmose', sparing_ro_kwh_m3, 'kWh/m³'],
        ['Energi ved fordampning', sparing_evap_kwh_m3, 'kWh/m³'],
        ['Kostnad', sparing_vannkostnad_usd_m3, 'USD/m³'],
        ['CO₂-utslipp', sparing_co2_kg_m3, 'kg CO₂/m³'],
    ], columns=['Omregning', 'Faktor', 'Enhet'])

    nattoversikt = natt[natt.sensor.ne('FM08')].groupby('sensor').agg(
        godkjente_netter=('middel_l_min', 'count'),
        nattmedian=('middel_l_min', 'median')).reset_index()
    nattoversikt.columns = ['Sensor', 'Godkjente netter', 'Nattmedian (l/min)']
    resultat[4] = nattoversikt

    fase = tabeller['C03_fasesammenligning_standardisert']
    fase = fase[fase.sensor.ne('FM08')][[
        'sensor', 'havn_standardisert_l_min', 'seilas_standardisert_l_min',
        'forskjell_prosent_av_seilas']].copy()
    fase.columns = ['Sensor', 'Havn (l/min)', 'Seilas (l/min)', 'Forskjell (%)']
    resultat[5] = fase

    fm06 = tabeller['E11_fm06_scenarier_oppsummering'][[
        'beskrivelse', 'godkjente_netter', 'median_natt_alle_l_min']].copy()
    fm06.columns = ['Behandling', 'Netter', 'Nattmedian (l/min)']
    resultat[6] = fm06

    tid = tabeller['E27_to_tidsalternativer_oppsummering'].set_index('sensor')
    tid = tid.loc[['Hoved', 'FM05', 'FM06']].reset_index()
    tid = tid[['sensor', 'tidsmodell', 'godkjente_netter', 'nattmedian_l_min']].copy()
    tid['tidsmodell'] = tid.tidsmodell.replace(tidsnavn_i_resultater)
    tid.columns = ['Serie', 'Tidsforutsetning', 'Netter', 'Median (l/min)']
    resultat[7] = tid

    fase_tid = tabeller['C09_to_tidsalternativer_fasesammenligning'].set_index('sensor')
    fase_tid = fase_tid.loc[['Hoved', 'FM05']].reset_index()
    fase_tid = fase_tid[['sensor', 'tidsmodell', 'havn_standardisert_l_min',
                         'seilas_standardisert_l_min', 'forskjell_prosent_av_seilas']].copy()
    fase_tid['tidsmodell'] = fase_tid.tidsmodell.replace(tidsnavn_i_resultater)
    fase_tid.columns = ['Serie', 'Tidsforutsetning', 'Havn (l/min)', 'Seilas (l/min)',
                        'Forskjell (%)']
    resultat[8] = fase_tid

    sparing = tabeller['E22_vannsparing_scenarier'].copy()
    sparing['grunnlag'] = sparing.grunnlag.map({'hoved': 'Hovedområdet', 'bysse_absolutt': 'Bysse'})
    vann = sparing[['grunnlag', 'reduksjon_prosent', 'beregnet_reduksjon_m3',
                    'rapportkostnad_usd', 'rapport_co2_kg']].copy()
    vann.columns = ['Område', 'Reduksjon (%)', 'Vann (m³)', 'Kostnad (USD)', 'CO₂ (kg)']
    resultat[9] = vann

    energi = sparing[['grunnlag', 'reduksjon_prosent', 'ro_alternativ_kwh', 'evap_alternativ_kwh']].copy()
    energi.columns = ['Område', 'Reduksjon (%)', 'Omvendt osmose (kWh)', 'Fordampning (kWh)']
    resultat[10] = energi
    return resultat


def vis_mastertabeller(mastertabeller):
    for nummer, tabell in mastertabeller.items():
        print('\nTabell', nummer)
        print(tabell.round(2).to_string(index=False))


# %% Lag grafene


import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import MaxNLocator, FuncFormatter

bla = "steelblue"
oransje = "darkorange"
gra = "gray"

korte_titler = {1: 'Datadekning etter datavask',
 2: 'Råmålinger',
 3: 'Vannføring gjennom døgnet',
 4: 'Vannføring per døgn',
 5: 'Vannføring om natten',
 6: 'Vannføring i havn og seilas',
 13: 'FM06 med ulike behandlinger av negative verdier',
 20: 'Vannføring i hovedområdet om natten',
 21: 'Hovedområdet i havn og seilas',
 22: 'Døgnprofiler ved to tolkninger av sensortid'}


def hent_tabell(navn):
    return tabeller[navn].copy()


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


def vis_grafer(figurer, nummer):
    if not isinstance(figurer, list):
        figurer = [figurer]
    for figur in figurer:
        figur.suptitle(korte_titler[nummer], fontsize=14)
        for akse in figur.axes:
            handtak, etiketter = akse.get_legend_handles_labels()
            if etiketter and akse.get_legend() is None:
                akse.legend()
        figur.tight_layout(rect=(0, 0, 1, 0.90))


def nye_grafer(antall):
    figurer = []
    akser = []
    for nummer in range(antall):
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
    """Sett inn NaN på manglende datoer, slik at råkurven får reelle brudd."""
    indeks = pd.date_range(
        sensorverdier.dato_utc.min(), sensorverdier.dato_utc.max(), freq="D"
    )
    return (
        sensorverdier.set_index("dato_utc")
        .reindex(indeks)
        .rename_axis("dato_utc")
        .reset_index()
    )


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
    # Figur 8. Dekning synliggjør at manglende målinger aldri blir nullforbruk.
    timeverdier_med_dato = timeverdier.copy()
    timeverdier_med_dato["dato"] = timeverdier_med_dato.tid_utc.dt.floor("D")
    datadekning = (
        timeverdier_med_dato.groupby(["sensor", "dato"])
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
    akse.set_yticks(range(8), sensorer)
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
    vis_grafer(fig, 1)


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
            label="P01–P99",
        )
        akse.plot(
            sensorverdier.dato_utc,
            sensorverdier["median"],
            color="saddlebrown",
            linewidth=1.7,
            marker=".",
            markersize=2.5,
            label="Median",
        )
        akse.axhline(0, color=gra, lw=0.7)
        if sensor == "FM08":
            akse.set_yscale("linear")
            akse.set_ylim(-40000, 40000)
            akse.set_yticks([-35000, -20000, 0, 20000, 35000],
                           ["−35 000", "−20 000", "0", "20 000", "35 000"])
            akse.set_title("FM08 · Lineær skala", loc="left")
        else:
            akse.set_yscale("symlog", linthresh=50)
            akse.set_yticks([-10000, -100, 0, 100, 10000],
                           ["−10 000", "−100", "0", "100", "10 000"])
            akse.set_title("FM07 · Symmetrisk logaritmisk skala", loc="left")
        akse.minorticks_off()
        akse.set_ylabel("Vannføring (l/min)")
        datoakse(akse, sensorverdier.dato_utc.min(), sensorverdier.dato_utc.max())
        akse.set_xlabel("Dato (UTC)")
        akse.grid(axis="y")
        akse.legend(loc="lower right", bbox_to_anchor=(1, 1.015), ncol=2,
                    frameon=False, borderaxespad=0)
    vis_grafer(fig, 2)


def lag_dognprofil():
    valgte_sensorer = ['FM02', 'FM03', 'FM05']
    dognprofil = hent_tabell("B03_dognprofil")
    # Figur 11–13. En timeverdi per dato. Kvartiler viser dag-til-dag-spredning.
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
    vis_grafer(fig, 3)


def lag_dogn():
    valgte_sensorer = ['FM05']
    dognverdier = hent_tabell('B02_dognverdier_referansetid')
    # Figur 14. Daglige middel er mer sammenlignbare enn ufullstendige volum.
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
    vis_grafer(fig, 4)


def lag_natt(valgte_sensorer):
    nattverdier = hent_tabell('B04_natt_01_05_referansetid')
    # Figur 15–16 og 18–19. Nattperioder er observasjoner, ingen automatisk sløsingsdiagnose.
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
    vis_grafer(fig, 5)


def lag_havn_seilas():
    valgte_sensorer = ['FM05']
    faseprofil = hent_tabell("C02_faseprofil_etter_klokkeslett")
    # Figur 21. Sammenlign fase innen samme klokktime.
    fig, akser = rutenett(valgte_sensorer)
    for sensor, akse in zip(valgte_sensorer, akser):
        for fase, farge, linje in [("Havn", bla, "-"), ("Seilas", oransje, "--")]:
            sensorverdier = (
                faseprofil[(faseprofil.sensor.eq(sensor)) & faseprofil.fase.eq(fase)]
                .set_index("klokkeslett")
                .reindex(range(24))
            )
            sensorverdier.loc[sensorverdier.antall_dager < 5, "middel_l_min"] = np.nan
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
    vis_grafer(fig, 6)


def lag_hovedforbruk():
    """Figur 17 viser nattverdier for hovedområdet."""
    stil()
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
    vis_grafer(fig, 20)


def lag_hovedfase():
    profil = hent_tabell('E24_hovedforbruk_faseprofil')
    fig, akser = nye_grafer(1)
    for fase, farge, linje in [('Havn', bla, '-'), ('Seilas', oransje, '--')]:
        valgt = profil[profil.fase.eq(fase)].set_index('klokkeslett').reindex(range(24))
        verdier = valgt.middel_l_min.where(valgt.nok_datoer.eq(True))
        akser[0].plot(range(24), verdier, color=farge, ls=linje, lw=1.8, label=fase)
    akser[0].set_title('Gjennom døgnet', loc='left')
    akser[0].set_xlabel('Klokkeslett')
    akser[0].set_ylabel('Vannføring (l/min)')
    akser[0].set_xticks([0, 4, 8, 12, 16, 20, 23])
    akser[0].set_xlim(0, 23)
    akser[0].legend(loc='best')
    for akse in akser:
        akse.grid(axis='y')
    vis_grafer(fig, 21)


def lag_fm06_scenarier():
    """Figur 22 viser tre behandlinger av FM06."""
    stil()
    perioder = hent_tabell('E10_fm06_scenarier_periodeverdier')
    oppsummering = hent_tabell("E11_fm06_scenarier_oppsummering")
    farger = [bla, gra, oransje]
    linjer = ["-", "--", ":"]

    fig, akser = nye_grafer(1)
    dognakse = akser[0]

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

    vis_grafer(fig, 13)


def lag_to_tidsalternativer():
    """Figur 23–26 sammenligner de to tidsantakelsene."""
    stil()
    profil = hent_tabell('B12_to_tidsalternativer_dognprofil')
    faseprofil = hent_tabell('C08_to_tidsalternativer_faseprofil')
    sammen = hent_tabell('C09_to_tidsalternativer_fasesammenligning')
    sensorer = ['Hoved', 'FM05']
    fig, akser = nye_grafer(2)
    for sensor, akse in zip(sensorer, np.ravel(akser)):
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
    vis_grafer(fig, 22)
    for sensor in ['FM05', 'Hoved']:
        lag_fasepaneler(faseprofil, sammen, sensor)


def tegn_fase_med_spredning(akse, faseprofil, sammen, sensor, modell):
    """Tegn faseverdier og kvartiler på klokketimene med felles støtte."""
    rad = sammen[sammen.sensor.eq(sensor) & sammen.tidsmodell.eq(modell)].iloc[0]
    timer = []
    for time in rad.felles_klokketimer.split(','):
        timer.append(int(time))
    utvalg = faseprofil[faseprofil.sensor.eq(sensor) & faseprofil.tidsmodell.eq(modell)
                        & faseprofil.klokkeslett.isin(timer)]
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


# %% Kjøring 1 Les data og beregn liter
print('Leser originaldata og beregner vannmengde. Vent litt.', flush=True)
timeverdier, havneopphold = bygg_grunnlag()

# %% Kjøring 2 Beregn tabellgrunnlaget
bygg_analysetabeller(timeverdier, havneopphold)
bygg_vannsparing()
bygg_hovedforbruk()

# %% Kjøring 3 Vis masterens 19 analysefigurer og 10 tabeller
lag_figurer()
mastertabeller = tabeller_til_masteren(tabeller)
vis_mastertabeller(mastertabeller)
plt.show()
