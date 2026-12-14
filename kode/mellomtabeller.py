tabeller = {}


def husk_tabell(tabell, navn):
    tabeller[navn] = tabell.copy()


def hent_tabell(navn):
    return tabeller[navn].copy()
