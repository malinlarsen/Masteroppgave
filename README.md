# Masteroppgave – vannføring på Norwegian Jade

[Master.py](kode/Master.py) beregner tabell 1–10 og tegner figur 7–26 i masteroppgaven. Resultatene vises i Python. Originalfilene forblir uendret.

## Datagrunnlag

De fire originalfilene fra Ship Planner AS er ikke inkludert av hensyn til konfidensialitet. Analysen krever godkjent tilgang til alle fire. Legg dem i en lokal mappe kalt `datagrunnlag` ved siden av `kode`. Behold de opprinnelige filnavnene.

| Fil | Innhold |
| --- | --- |
| `sensor_data_validated_2.csv` | Målinger og tidsstempler |
| `sensors-metadata.csv` | Målevariabler og enheter |
| `sensors-water.csv` | Målepunkter FM01–FM08 |
| `Norwegian_Jade_Itinerary_2024.xls` | Planlagte ankomster og avganger |

## Kjøring

Bruk Python 3.12 og pakkene i [requirements.txt](requirements.txt). I Spyder åpner du `kode/Master.py` og kjører hele filen med F5. Tabellene vises i konsollen. Skriv for eksempel `mastertabeller[8]` for å hente tabell 8.

Fra prosjektmappen på macOS eller Linux kan du også kjøre

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python kode/Master.py
```

## Koden

[Master.py](kode/Master.py) viser rekkefølgen på beregningene. Hjelpefilene ligger i samme mappe.

| Filer | Oppgave |
| --- | --- |
| `valg.py`, `les_data.py` | Grenser, innlesing og datavask |
| `regnemetoder.py`, `sensortid.py` | Volum, tidsforskjeller og de to tolkningene av sensortid |
| `perioder.py`, `vannbalanse.py` | Døgn, natt, havn, seilas og samtidige målinger |
| `mellomtabeller.py`, `resultater.py` | Dele tabeller mellom beregninger, beregne spareeksempler og vise tabell 1–10 |
| `arbeidsflyt.py` | Figur 7 |
| `grafstil.py`, `grafer.py`, `tidsgrafer.py` | Felles oppsett og figur 8–26 |

## Resultater

| Tema | Figurer | Tabeller |
| --- | --- | --- |
| Sensorer og datakvalitet | 8–10 | 1–2 |
| Døgnprofiler og nattverdier | 11–19 | 4 |
| Planlagt havn og seilas | 20–21 | 5 |
| Negative verdier fra FM06 | 22 | 6 |
| Antatt UTC og antatt lokal sensortid | 23–26 | 7–8 |
| Betingede spareberegninger | – | 3, 9–10 |

Figur 1–6 er illustrasjoner og foto. Figur 7 viser metoden. Figur 8–26 bygger på målingene. Noen figurer er beskåret i oppgaven.

## Forutsetninger

Vannvolum beregnes med trapesmetoden. Største tillatte måleintervall er 120 sekunder. Kravet til datadekning er 80 % for timer og 90 % for døgn og netter. Øvre målehastighet på 12,19 m/s fra [PT900-manualen, vedlegg A.1](https://dam.bakerhughes.com/m/49040d603034debc/original/PT900-User-s-Manual.pdf#page=137) regnes om til l/min med indre rørdiameter for hver sensor.

Hovedanalysen antar lokal sensortid. Ruteplanen tolkes som lokal havnetid, og forrige havns klokke beholdes til neste ankomst. Tidsreferansene er uavklarte.

Hovedområdet beregnes som `FM02 + FM03 − FM01 − FM04` og omfatter byssen. Spareeksemplene for byssen bruker `FM05 + |FM06|`. Absoluttverdien av FM06 er en antakelse. Faktorene i tabell 3 kommer fra Ship Planners rapport om et annet skip. Beregningene viser hypotetiske besparelser.
