"""Kjør analysen med F5 i Spyder."""

import matplotlib.pyplot as plt
from arbeidsflyt import lag_metodeflyt
from grafer import lag_figurer
from les_data import bygg_grunnlag
from mellomtabeller import tabeller
from perioder import bygg_analysetabeller
from resultater import (
    bygg_hovedforbruk,
    bygg_vannsparing,
    tabeller_til_masteren,
    vis_mastertabeller,
)


if __name__ == "__main__":
    tabeller.clear()
    timeverdier, havneopphold = bygg_grunnlag()
    bygg_analysetabeller(timeverdier, havneopphold)
    bygg_vannsparing()
    bygg_hovedforbruk()

    mastertabeller = tabeller_til_masteren(tabeller)
    vis_mastertabeller(mastertabeller)

    with plt.rc_context():
        lag_metodeflyt()
    lag_figurer()
    plt.show()
