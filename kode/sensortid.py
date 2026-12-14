import numpy as np
import pandas as pd
from mellomtabeller import husk_tabell
from perioder import fase_for_timer, faseoppsummering
from regnemetoder import (
    analyseperiode,
    finn_utc,
    forventet_minutter,
    hele_sekunder,
    integrer,
    klokkeperioder,
    nedre_kvartil,
    ovre_kvartil,
    ovre_maalomraade_l_min,
    summer_liter,
    tidsforskjell_per_time,
    vannforing_per_time,
)
from valg import minst_nattdekning, minst_timedekning
from vannbalanse import SENSORER_BALANSE, felles_timegrunnlag


def sensor_omregning(data, modell, perioder):
    """Utelat målinger med usikkert tidspunkt og alle målinger med samme UTC-tid."""
    resultat = data.copy()
    lokal = hele_sekunder(resultat.created_time)
    if modell == 'T4':
        tidspunkt, antall, periodenummer = finn_utc(lokal, perioder)
    else:
        tidspunkt = lokal
        antall = np.ones(len(lokal), dtype=int)
        periodenummer = np.full(len(lokal), -1, dtype=int)
        for nummer, periode in enumerate(perioder.itertuples(index=False)):
            passer = (tidspunkt >= periode.fra_utc) & (tidspunkt < periode.til_utc)
            periodenummer[passer] = nummer
        antall[periodenummer < 0] = 0
    resultat['tid_utc'] = tidspunkt
    resultat['klokkeperiode'] = periodenummer
    kollisjon = resultat.tid_utc.notna() & resultat.duplicated('tid_utc', keep=False)
    vurderbar_tid = (antall == 1) & ~kollisjon
    uavklarte_tider = resultat.loc[~vurderbar_tid, 'created_time']
    resultat = resultat[vurderbar_tid].sort_values('tid_utc').reset_index(drop=True)
    # Unngå å beregne volum over en måling med usikkert tidspunkt.
    resultat['lokal_kildetid'] = hele_sekunder(resultat.created_time)
    if len(uavklarte_tider) and len(resultat):
        uklare = np.sort(hele_sekunder(uavklarte_tider).to_numpy())
        lokale_tider = resultat.lokal_kildetid.to_numpy()
        venstre = np.searchsorted(uklare, lokale_tider[:-1], side='right')
        hoyre = np.searchsorted(uklare, lokale_tider[1:], side='left')
        bryt = np.zeros(len(resultat), dtype=bool)
        bryt[1:] = hoyre > venstre
        resultat['klokkeperiode'] = resultat.klokkeperiode.astype(str) + ':' + np.cumsum(bryt).astype(str)
    return resultat


def merk_timer(timer, perioder, havn):
    """Finn lokal tid og planlagt fase for hele timer."""
    timer = timer.copy()
    avvik = tidsforskjell_per_time(timer.tid_utc, perioder)
    timer['offset_timer'] = avvik
    timer['klokketid'] = timer.tid_utc + pd.to_timedelta(avvik, unit='h')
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
    periode = data.klokkeperiode.to_numpy()
    samme_periode = periode[:-1] == periode[1:]
    volum, minutter = integrer(data.tid_utc, vann, gyldig, start, slutt,
        intervall_tillatt=samme_periode)
    return pd.DataFrame({
        "tid_utc": pd.date_range(start, slutt, freq="h", inclusive="left"),
        "observert_liter": volum,
        "dekket_minutt": minutter,
        "middel_l_min": vannforing_per_time(volum, minutter),
    })


def beregn_tidsammenligning(sensordata, havn):
    alle_netter = []
    alle_profiler = []
    alle_faser = []
    alle_sammen = []
    perioder = klokkeperioder(havn)
    for modell in ['T2', 'T4']:
        omregnet = {}
        for sensor in SENSORER_BALANSE:
            omregnet[sensor] = sensor_omregning(sensordata[sensor], modell, perioder)
        start, slutt = analyseperiode(omregnet)
        modell_timer = []
        for sensor in ['FM05', 'FM06']:
            timer = sensor_timer(omregnet[sensor], sensor, start, slutt)
            timer = merk_timer(timer, perioder, havn)
            timer['sensor'] = sensor
            modell_timer.append(timer)
        # Bruk bare tiden der alle målerne fra FM01 til FM07 har data.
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
        # For hver klokktime teller hver dato én gang.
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
