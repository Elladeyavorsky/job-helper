"""Compara el lugar publicado con las preferencias para ofertas remotas."""

import re

from job_helper.domain.text_match import contains_term, normalize


def _location_labels(names: str) -> frozenset[str]:
    return frozenset(normalize(name) for name in names.split("|"))


_EUROPE = _location_labels("""
        Europe|Europa|EU|UE|EEA|EEE|European Union|Unión Europea|Union européenne|
        European Economic Area|Espacio Económico Europeo|Espace économique européen|
        European Single Market|Mercado Único Europeo|Marché unique européen
    """)

# Etiquetas de ubicación que pueden aparecer sin el nombre de la región.
_EUROPEAN_COUNTRIES = _location_labels("""
        Albania|Albanie|Andorra|Austria|Autriche|Belgium|Bélgica|Belgique|
        Bosnia and Herzegovina|Bosnia y Herzegovina|Bosnie-Herzégovine|
        Bulgaria|Bulgarie|Croatia|Croacia|Croatie|Cyprus|Chipre|Chypre|
        Czechia|Czech Republic|Chequia|República Checa|Tchéquie|République tchèque|
        Denmark|Dinamarca|Danemark|Estonia|Estonie|Finland|Finlandia|Finlande|
        France|Francia|Germany|Alemania|Allemagne|Greece|Grecia|Grèce|
        Hungary|Hungría|Hongrie|Iceland|Islandia|Islande|Ireland|Irlanda|Irlande|
        Italy|Italia|Italie|Kosovo|Latvia|Letonia|Lettonie|Liechtenstein|
        Lithuania|Lituania|Lituanie|Luxembourg|Luxemburgo|Malta|Malte|
        Moldova|Moldavia|Moldavie|Monaco|Mónaco|Montenegro|Monténégro|
        Netherlands|The Netherlands|Países Bajos|Pays-Bas|North Macedonia|
        Macedonia del Norte|Macédoine du Nord|Norway|Noruega|Norvège|
        Poland|Polonia|Pologne|Portugal|Romania|Rumanía|Roumanie|
        San Marino|Saint-Marin|Serbia|Serbie|Slovakia|Eslovaquia|Slovaquie|
        Slovenia|Eslovenia|Slovénie|Spain|España|Espagne|Sweden|Suecia|Suède|
        Switzerland|Suiza|Suisse|Ukraine|Ucrania|United Kingdom|UK|Reino Unido|
        Royaume-Uni|England|Inglaterra|Angleterre|Scotland|Escocia|Écosse|
        Wales|Gales|Pays de Galles|Northern Ireland|Irlanda del Norte|Irlande du Nord
    """)
_EUROPEAN_CITIES = _location_labels("""
    Barcelona|Madrid|Paris|Berlin|London|Londres|Lisbon|Lisboa|Lisbonne|Amsterdam|
    Brussels|Bruselas|Bruxelles|Dublin|Roma|Rome|Milan|Milano|Munich|München|
    Zurich|Geneva|Ginebra|Genève|Vienna|Viena|Vienne|Prague|Praga|
    Warsaw|Varsovia|Varsovie|Stockholm|Estocolmo|Copenhagen|Copenhague|Oslo|
    Helsinki|Athens|Atenas|Athènes|Budapest|Tallinn|Riga|Vilnius
    """)
_LABEL_SEPARATOR = re.compile(r"[,/()·]|\s+[–—-]\s+")
_REMOTE_LABELS = {"remote", "remoto", "remota", "teletrabajo", "teletravail"}


def matches_remote_location(location: str, preferred: str) -> bool:
    if normalize(preferred) not in {"europe", "europa"}:
        return contains_term(location, preferred)
    labels = {
        part
        for value in _LABEL_SEPARATOR.split(location)
        if (part := normalize(value)) and part not in _REMOTE_LABELS
    }
    return bool(
        labels & (_EUROPE | _EUROPEAN_COUNTRIES)
        or (len(labels) == 1 and labels <= _EUROPEAN_CITIES)
    )
