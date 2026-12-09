"""Comando: abre Chrome para iniciar sesión en LinkedIn."""

import sys

from job_helper.application import DomainError
from job_helper.composition import build_log_in_to_linkedin


def main() -> int:
    """Abre la ventana de login y espera a que se cierre; 1 si hay un error de dominio."""
    try:
        build_log_in_to_linkedin().execute()
    except DomainError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
