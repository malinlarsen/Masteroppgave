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
