"""Niveles de experiencia de una oferta y el que busca la persona."""

from enum import StrEnum


class Seniority(StrEnum):
    """Vocabulario cerrado de niveles; sus valores se escriben en los criterios."""

    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
