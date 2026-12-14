import numpy as np
import pandas as pd
from valg import (
    indre_rordiameter_mm,
    lengste_gap_sekunder,
    minst_timedekning,
    pt900_ovre_hastighet_m_s,
)


def hele_sekunder(tider):
    """Stopp hvis et tidspunkt må avrundes for å få hele sekunder."""
    return pd.DatetimeIndex(tider).as_unit("s", round_ok=False)


def sekunder_fra_1970(tider):
    """Tell sekunder fra 1. januar 1970 for både målinger og timegrenser."""
    return hele_sekunder(tider).astype("int64").to_numpy()


def analyseperiode(sensordata):
    """Finn første og siste døgn som er med i analysen."""
    starttider = []
    sluttider = []
    for data in sensordata.values():
        starttider.append(data.tid_utc.min())
        sluttider.append(data.tid_utc.max())
    return min(starttider).floor("D"), max(sluttider).ceil("D")


def tidsforskjell_per_time(tider, perioder):
    """Finn tidsforskjellen fra UTC for timer uten klokkeskift."""
    start = pd.DatetimeIndex(tider)
    slutt = start + pd.Timedelta(hours=1)
    avvik = np.full(len(start), np.nan)
    for periode in perioder.itertuples(index=False):
        hel_time = (start >= periode.fra_utc) & (slutt <= periode.til_utc)
        avvik[hel_time] = periode.offset
    return avvik


def vannforing_per_time(liter, minutter):
    """Beregn l/min bare for timer med nok måletid."""
    dekket_tid = pd.Series(minutter).replace(0, np.nan)
    vannforing = pd.Series(liter) / dekket_tid
    vannforing[minutter / 60 < minst_timedekning] = np.nan
    return vannforing.to_numpy()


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


def tall_med_komma(verdi, _):
    tekst = f"{verdi:g}"
    return tekst.replace(".", ",")


def integrer(tid, verdi, gyldig, start, slutt, intervall_tillatt):
    """Beregn liter og målt tid for hver time med trapesmetoden.

    Et målepar brukes bare når begge punkter er godkjent og avstanden
    mellom dem er høyst 120 sekunder. Lange hull fylles ikke.
    """
    # 1. Hver rad inneholder to målinger som følger etter hverandre.
    sekunder = sekunder_fra_1970(tid)
    vann = np.asarray(verdi, dtype=float)
    gyldig = np.asarray(gyldig, dtype=bool)
    assert len(sekunder) == len(vann) == len(gyldig)
    par = pd.DataFrame({
        "fra": sekunder[:-1],
        "til": sekunder[1:],
        "vann_fra": vann[:-1],
        "vann_til": vann[1:],
        "gyldig_fra": gyldig[:-1],
        "gyldig_til": gyldig[1:],
    })
    par["varighet"] = par.til - par.fra

    # 2. Bruk bare godkjente målepar uten klokkeskift.
    godkjent = par.gyldig_fra & par.gyldig_til
    godkjent &= par.varighet > 0
    godkjent &= par.varighet <= lengste_gap_sekunder
    godkjent = godkjent & np.asarray(intervall_tillatt, dtype=bool)
    forste_del = par[godkjent].copy()
    minutter_for_deling = forste_del.varighet / 60
    gjennomsnitt = (forste_del.vann_fra + forste_del.vann_til) / 2
    liter_for_deling = np.sum(gjennomsnitt.to_numpy() * minutter_for_deling.to_numpy())

    # 3. Del målepar ved hele timer. Fordel volumet mellom de to timene.
    neste_time = (forste_del.fra // 3600 + 1) * 3600
    krysser_grensen = forste_del.til > neste_time
    andre_del = forste_del[krysser_grensen].copy()
    grense = neste_time[krysser_grensen]
    andel = (grense - andre_del.fra) / andre_del.varighet
    endring = andre_del.vann_til - andre_del.vann_fra
    vann_ved_grense = andre_del.vann_fra + andel * endring

    forste_del.loc[krysser_grensen, "til"] = grense
    forste_del.loc[krysser_grensen, "vann_til"] = vann_ved_grense
    andre_del["fra"] = grense
    andre_del["vann_fra"] = vann_ved_grense
    deler = pd.concat([forste_del, andre_del], ignore_index=True)

    # 4. Liter = gjennomsnittlig vannføring × antall minutter.
    minutter = (deler.til - deler.fra).to_numpy() / 60
    vann_fra = deler.vann_fra.to_numpy()
    vann_til = deler.vann_til.to_numpy()
    liter = (vann_fra + vann_til) / 2 * minutter

    # 5. Summer liter og minutter per time.
    start_sekund = sekunder_fra_1970([start])[0]
    timenummer = ((deler.fra.to_numpy() - start_sekund) // 3600).astype(int)
    antall_timer = int((slutt - start).total_seconds() // 3600)
    volum = np.bincount(timenummer, weights=liter, minlength=antall_timer).astype(float)
    dekning = np.bincount(timenummer, weights=minutter, minlength=antall_timer).astype(float)
    assert np.all(dekning <= 60 + 1e-8)
    assert np.isclose(volum.sum(), liter_for_deling, rtol=1e-10)
    volum[dekning == 0] = np.nan

    return volum, dekning


def lag_timetabell(sensor, timer, liter, minutter, perioder, behandling=None):
    """Samle volum, måletid og gjennomsnitt for hver time."""
    tabell = pd.DataFrame({"sensor": sensor, "tid_utc": timer})
    if behandling is not None:
        tabell["behandling"] = behandling
    tabell["observert_liter"] = liter
    tabell["dekket_minutt"] = minutter
    tabell["dekning"] = minutter / 60
    tabell["middel_l_min"] = vannforing_per_time(liter, minutter)
    return lokale_timer(tabell, perioder)


def lokale_timer(timeverdier, perioder):
    """Regn om til lokal tid og utelat timer som krysser et klokkeskift."""

    resultat = timeverdier.copy()
    tidsavvik = tidsforskjell_per_time(resultat.tid_utc, perioder)
    resultat['offset_timer'] = tidsavvik
    resultat['referansetid'] = resultat.tid_utc + pd.to_timedelta(tidsavvik, unit='h')
    resultat['dato'] = resultat.referansetid.dt.floor('D')
    resultat['klokkeslett'] = resultat.referansetid.dt.hour
    resultat['klokketime_vurderbar'] = np.isfinite(tidsavvik)

    ugyldig_time = ~resultat.klokketime_vurderbar
    for kolonne in resultat.columns:
        er_volum = kolonne.endswith('_liter')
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


def klokkeperioder(havn):
    """Del ruteplanen i perioder med samme tidsforskjell fra UTC."""
    havn = havn.sort_values('ankomst_utc').reset_index(drop=True)
    lokal_ankomst = pd.to_datetime(havn.dato.dt.strftime('%Y-%m-%d') + ' ' + havn['Arrival Time'])
    offset = (lokal_ankomst - havn.ankomst_utc).dt.total_seconds().to_numpy() / 3600
    if (offset != np.round(offset)).any():
        raise ValueError('Tidsforskjellen fra UTC må være et helt antall timer.')
    fra = [havn.ankomst_utc.iloc[0]]
    avvik = [int(offset[0])]
    for havnenummer in range(1, len(havn)):
        if offset[havnenummer] == avvik[-1]:
            continue
        grense = havn.ankomst_utc.iloc[havnenummer]
        fra.append(grense)
        avvik.append(int(offset[havnenummer]))
    return pd.DataFrame({
        'fra_utc': fra,
        'til_utc': fra[1:] + [havn.avgang_utc.iloc[-1]],
        'offset': avvik,
    })


def finn_utc(lokale_tider, perioder):
    """Finn UTC-tiden når det lokale klokkeslettet har én mulig tolkning."""
    # Ved klokkeskift kan et klokkeslett falle bort eller forekomme to ganger.
    lokal = hele_sekunder(lokale_tider)
    antall = np.zeros(len(lokal), dtype=int)
    utc = np.full(len(lokal), np.datetime64('NaT'), dtype='datetime64[s]')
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
    """Finn lengden på døgnet eller natten, også ved klokkeskift."""
    if periode == 'Døgn':
        fra, til = dato, dato + pd.Timedelta(days=1)
    else:
        fra, til = dato + pd.Timedelta(hours=1), dato + pd.Timedelta(hours=5)
    utc, antall, _ = finn_utc([fra, til], perioder)
    if (antall != 1).any() or utc[1] <= utc[0]:
        return np.nan
    return (utc[1] - utc[0]).total_seconds() / 60
