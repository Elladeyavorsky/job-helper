"""Modalidad de un puesto."""

from enum import StrEnum


class Modality(StrEnum):
    """Vocabulario cerrado de modalidades."""

    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
