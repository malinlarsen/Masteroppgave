import numpy as np
import pandas as pd
from mellomtabeller import husk_tabell
from perioder import grupper_perioder
from regnemetoder import lokale_timer, ovre_maalomraade_l_min, sekunder_fra_1970
from valg import lengste_gap_sekunder, minst_dogndekning


SENSORER_BALANSE = ["FM01", "FM02", "FM03", "FM04", "FM05", "FM06", "FM07"]


def beregn_delvolum(punktverdier, venstre, hoyre, andel_fra, andel_til, minutter):
    """Beregn liter for den delen av måleintervallet som er felles."""
    # Ugyldige målepar utelates fra summeringen.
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
    """Beregn volum bare i tidsrom der alle valgte sensorer har gyldige målinger."""
    sensorliste = SENSORER_BALANSE
    grenser = pd.date_range(start, slutt, freq="h")
    timer = grenser[:-1]
    timegrenser = sekunder_fra_1970(grenser)
    start_sekund = timegrenser[0]
    slutt_sekund = timegrenser[-1]
    tidsserier = {}
    alle_grenser = [timegrenser]
    for sensor in sensorliste:
        data = sensordata[sensor]
        tidspunkt = sekunder_fra_1970(data.tid_utc)
        verdi = np.asarray(data.value, dtype=float)
        if len(tidspunkt) > 1:
            assert np.all(np.diff(tidspunkt) > 0), sensor
        tidsserier[sensor] = (tidspunkt, verdi)
        i_perioden = (tidspunkt >= start_sekund) & (tidspunkt <= slutt_sekund)
        alle_grenser.append(tidspunkt[i_perioden])

    # Del opp tiden ved hver måling og ved hver hele time.
    grenser_tid = np.unique(np.concatenate(alle_grenser))
    fra_tid = grenser_tid[:-1]
    til_tid = grenser_tid[1:]
    felles_gyldig = np.ones(len(fra_tid), dtype=bool)
    liter_per_sensor = {}
    minutter = (til_tid - fra_tid) / 60

    for sensor in sensorliste:
        tidspunkt, verdi = tidsserier[sensor]
        if len(tidspunkt) < 2:
            felles_gyldig[:] = False
            liter_per_sensor[sensor] = np.zeros(len(fra_tid))
            continue
        # Finn målingen før eller ved starten og den neste målingen.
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
            & (gap <= lengste_gap_sekunder)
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

    timeindeks = (fra_tid[felles_gyldig] - start_sekund) // 3600
    dekket_minutt = np.bincount(timeindeks, weights=minutter[felles_gyldig], minlength=len(timer))
    assert np.all(dekket_minutt <= 60 + 1e-8)
    resultat = pd.DataFrame({"tid_utc": timer, "felles_dekket_minutt": dekket_minutt})
    for sensor, liter in liter_per_sensor.items():
        volum = np.bincount(timeindeks, weights=liter[felles_gyldig], minlength=len(timer)).astype(float)
        volum[dekket_minutt == 0] = np.nan
        resultat[f"{sensor.lower()}_liter"] = volum
    # Separate tilførsler ifølge Ship Planner 24.11.2026. Returkoblingen er uavklart.
    tilfort_liter = resultat.fm02_liter + resultat.fm03_liter
    resultat["hoved_liter"] = tilfort_liter - resultat.fm01_liter - resultat.fm04_liter
    return resultat


def bygg_vannbalanse_scenario(sensordata, start, slutt, perioder):
    timer = felles_timegrunnlag(sensordata, start, slutt)
    timer = lokale_timer(timer, perioder)
    husk_tabell(timer, 'B07_vannbalanse_felles_timer')
    grunnlag = timer.copy()
    grunnlag['sensor'] = 'Hoved'
    grunnlag['observert_liter'] = grunnlag.hoved_liter
    grunnlag['dekket_minutt'] = grunnlag.felles_dekket_minutt
    dogn = grupper_perioder(grunnlag, 1440)
    dogn['godkjent_dogn'] = dogn.dekning.ge(minst_dogndekning - 1e-12)
    husk_tabell(dogn, 'E12_vannbalanse_dogn')
