"""Perfil de la persona que busca empleo."""

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class Profile:
    """Una sección del perfil por campo, con su texto en Markdown."""

    summary: str
    experience: str
    education: str
    stack_mastered: str
    stack_learning: str
    languages: str
    looking_for: str
    not_wanted: str
    ideal_offer_examples: str
    rejected_offer_examples: str
