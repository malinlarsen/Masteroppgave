from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from mellomtabeller import husk_tabell
from regnemetoder import (
    analyseperiode,
    hele_sekunder,
    integrer,
    klokkeperioder,
    lag_timetabell,
    ovre_maalomraade_l_min,
)
from sensortid import bygg_tidsammenligning, sensor_omregning
from valg import SONER, hoved_tidsmodell, sensorer
from vannbalanse import bygg_vannbalanse_scenario


datamappe = Path(__file__).resolve().parents[1] / "datagrunnlag"


def les_metadata():
    """Les de fire første feltene. Resten av raden har feil skilletegn."""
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
    """Regn om fra lokal tid i hver havn til UTC."""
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
            raise ValueError("Kontroller datoene for havneopphold som krysser midnatt.")
    husk_tabell(rute, "A03_ruteplan_kontrollert")
    havn = rute.dropna(subset=["ankomst_utc", "avgang_utc"]).copy()
    assert (
        havn.ankomst_utc.iloc[1:].to_numpy() >= havn.avgang_utc.iloc[:-1].to_numpy()
    ).all()
    return havn


def les_ramalinger():
    """Kontroller sensorfilen og behold én utgave av hver måling."""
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
    # Kontroller at raw og outlier har samme måleverdier.
    assert set(outlier_malinger.processing_type) == {"outlier"}
    koblingsnokkel = ["created_time", "subtag", "raw_sensor_data_id"]
    par = ramalinger.merge(
        outlier_malinger,
        on=koblingsnokkel,
        suffixes=("_raw", "_outlier"),
        validate="one_to_one",
    )
    assert len(par) == len(ramalinger) == len(outlier_malinger)
    assert par.value_raw.eq(par.value_outlier).all()
    # Begge tidsantakelsene bruker de samme råmålingene.
    ramalinger['tid_utc'] = hele_sekunder(ramalinger.created_time)
    assert ramalinger.tid_utc.notna().all() and ramalinger.id.is_unique
    return ramalinger


def bygg_grunnlag():
    les_metadata()
    havn = les_rute()
    ramalinger = les_ramalinger()
    kildegrunnlag = {}
    hovedgrunnlag = {}
    perioder = klokkeperioder(havn)
    for sensor in sensorer:
        kilde = ramalinger[ramalinger.subtag.eq(sensor + '_flow')].copy()
        kildegrunnlag[sensor] = kilde
        hovedgrunnlag[sensor] = sensor_omregning(kilde, hoved_tidsmodell, perioder)
    start, slutt = analyseperiode(hovedgrunnlag)
    timer = pd.date_range(start, slutt, freq="h", inclusive="left")
    timeblokker = []
    kvalitet = []
    diagnostikk = []
    scenarieblokker = []
    for sensor in sensorer:
        sensordata = hovedgrunnlag[sensor]
        assert sensordata.tid_utc.is_unique and sensordata.tid_utc.is_monotonic_increasing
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
        timegrunnlag = lag_timetabell(sensor, timer, volum, minutt, perioder)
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

        # Sammenlign målt fortegn med absoluttverdien.
        if sensor == "FM06":
            for behandling, vann in [
                ("signert", vannforing),
                ("hypotetisk_absolutt", np.abs(vannforing)),
            ]:
                alternative_liter, alternative_minutter = integrer(
                    sensordata.tid_utc, vann, innenfor_ovre_grense, start, slutt,
                    intervall_tillatt=samme_klokkeperiode,
                )
                alternativ = lag_timetabell(
                    sensor, timer, alternative_liter, alternative_minutter, perioder, behandling
                )
                scenarieblokker.append(alternativ)
    timegrunnlag = pd.concat(timeblokker, ignore_index=True)
    husk_tabell(pd.DataFrame(kvalitet), "A05_datakvalitet")
    husk_tabell(pd.concat(diagnostikk), "A06_raverdier_dognkvantiler")
    husk_tabell(timegrunnlag, "B01_timeverdier_utc")
    husk_tabell(pd.concat(scenarieblokker, ignore_index=True), "B06_timeverdier_scenarier")

    bygg_vannbalanse_scenario(hovedgrunnlag, start, slutt, perioder)
    bygg_tidsammenligning(kildegrunnlag, havn)
    return timegrunnlag, havn
