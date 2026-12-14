import numpy as np
import pandas as pd
from mellomtabeller import hent_tabell, husk_tabell
from perioder import faseoppsummering, grupper_perioder
from valg import (
    beskrivelser,
    hoved_tidsmodell,
    indre_rordiameter_mm,
    minst_fasedager,
    minst_nattdekning,
    minst_timedekning,
    sensorer,
    sparing_co2_kg_m3,
    sparing_evap_kwh_m3,
    sparing_prosent,
    sparing_ro_kwh_m3,
    sparing_vannkostnad_usd_m3,
    tidsnavn_i_resultater,
)


def lag_grunnlag(timer, dogn):
    """Summer volumene for byssen og hovedområdet på de samme godkjente datoene."""
    godkjente = dogn.loc[dogn.godkjent_dogn, 'dato']
    utvalg = timer[timer.dato.isin(godkjente)].copy()
    utvalg = utvalg[utvalg.felles_dekket_minutt.gt(0)]
    if utvalg.empty:
        raise ValueError('Ingen godkjent måletid til spareberegningen.')
    felt = ['fm05_liter', 'fm06_liter', 'hoved_liter']
    if utvalg[felt].isna().any().any():
        raise ValueError('Mangler volum for én eller flere målere i samme tidsrom.')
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
    """Beregn mulige besparelser hvis vannproduksjonen går like mye ned som forbruket."""
    # RO og EVAP er to alternativer. Kostnad og CO₂ har egne faktorer.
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
    husk_tabell(sparing, 'E22_vannsparing_scenarier')


def beregn_hovedforbruk(timer, faser):
    """Beregn vannføring i hovedområdet ut fra liter og felles måletid."""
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

    # Vurder dekningen for hele natten, også når en enkelt time har få målinger.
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


def tabeller_til_masteren(tabeller):
    """Velg rader og kolonner til tabell 1–10."""
    resultat = {}
    # FM02 er kald tilførsel ifølge Ship Planner (24.11.2026). Kildemerket Mixed beholdes.
    rader = []
    for nummer, sensor in enumerate(sensorer):
        kategori = 'Hovedforbruk'
        if nummer >= 4:
            kategori = 'Bysse'
        beskrivelse = beskrivelser[nummer].removeprefix('Bysse: ')
        beskrivelse = beskrivelse.split(' (')[0].capitalize()
        rader.append([sensor, kategori, beskrivelse, indre_rordiameter_mm[sensor]])
    resultat[1] = pd.DataFrame(rader, columns=['Sensor', 'Kategori', 'Beskrivelse', 'Indre rørdiameter (mm)'])

    dogn = tabeller['B02_dognverdier_referansetid']
    natt = tabeller['B04_natt_01_05_referansetid']
    kvalitet = tabeller['A05_datakvalitet'][[
        'sensor', 'antall_raw', 'negative', 'uavklarte_tidspunkter',
        'tidsdekning_helt_kalendervindu']].copy()
    kvalitet['tidsdekning_helt_kalendervindu'] *= 100
    kvalitet.columns = ['Sensor', 'Råpunkter', 'Negative verdier',
                        'Uavklart tid', 'Dekning (%)']
    antall_dogn = dogn.groupby('sensor').middel_l_min.count()
    antall_netter = natt.groupby('sensor').middel_l_min.count()
    kvalitet['Godkjente døgn'] = kvalitet.Sensor.map(antall_dogn).fillna(0).astype(int)
    kvalitet['Godkjente netter'] = kvalitet.Sensor.map(antall_netter).fillna(0).astype(int)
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
