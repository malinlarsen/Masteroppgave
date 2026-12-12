# Masteroppgave – vannføring på Norwegian Jade

[Master.py](kode/Master.py) beregner tabell 1–10 og tegner figur 8–26 i masteroppgaven. Resultatene vises i Python. Originalfilene forblir uendret.

## Datagrunnlag

Analysen krever fire filer som distribueres separat. Legg dem i mappen `datagrunnlag/` ved siden av `kode/`.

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

## Resultater

| Tema | Figurer | Tabeller |
| --- | --- | --- |
| Sensorer og datakvalitet | 8–10 | 1–2 |
| Døgnprofiler og nattverdier | 11–19 | 4 |
| Planlagt havn og seilas | 20–21 | 5 |
| Negative verdier fra FM06 | 22 | 6 |
| Antatt UTC og antatt lokal sensortid | 23–26 | 7–8 |
| Betingede spareberegninger | – | 3, 9–10 |

## Forutsetninger

Vannvolum beregnes med trapesmetoden. Største tillatte måleintervall er 120 sekunder. Kravet til datadekning er 80 % for timer og 90 % for døgn og netter. Øvre målehastighet på 12,19 m/s fra [PT900-manualen, vedlegg A.1](https://dam.bakerhughes.com/m/49040d603034debc/original/PT900-User-s-Manual.pdf#page=137) regnes om til l/min med indre rørdiameter for hver sensor.

Hovedanalysen antar lokal sensortid. Ruteplanen tolkes som lokal havnetid, og forrige havns klokke beholdes til neste ankomst. Tidsreferansene er uavklarte.

Hovedområdet beregnes som `FM02 + FM03 − FM01 − FM04` og omfatter byssen. Spareeksemplene for byssen bruker `FM05 + |FM06|`. Absoluttverdien av FM06 er en antakelse. Faktorene i tabell 3 kommer fra Ship Planners rapport om et annet skip. Beregningene viser hypotetiske besparelser.
