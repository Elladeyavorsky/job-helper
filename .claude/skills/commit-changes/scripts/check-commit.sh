#!/usr/bin/env bash
# Comprueba el mensaje de un commit: conventional commit con el asunto en ASCII,
# la descripción en minúscula y sin punto final. Con «!:» exige BREAKING CHANGE: en el cuerpo.
# La usan commit-changes.sh antes del commit y la comprobación de la pull request de este repositorio.

set -euo pipefail
export LC_ALL=C

if [[ $# -ne 1 ]]; then
  echo "Uso: check-commit.sh MENSAJE" >&2
  exit 1
fi

# Los tipos de tarea y los que solo describen un commit.
types='feat|fix|docs|refactor|test|chore|knowledge|build|ci|perf|style|revert'

# Como git: el asunto es el primer párrafo en una sola línea y el cuerpo es el resto.
subject=""
body=""
in_body=no
while IFS= read -r line || [[ -n "$line" ]]; do
  line=${line%"${line##*[![:space:]]}"}
  if [[ "$in_body" == yes ]]; then
    body+="${line}"$'\n'
  elif [[ -n "$line" ]]; then
    subject+="${subject:+ }${line}"
  elif [[ -n "$subject" ]]; then
    in_body=yes
  fi
done <<<"$1"

pattern="^(${types})(\([A-Za-z0-9._/-]+\))?!?: [a-z](.*[^ .])?$"
if [[ "$subject" =~ [^\ -~] || ! "$subject" =~ $pattern ]]; then
  echo "El commit no es un Conventional Commit: ${subject}" >&2
  echo "Forma: tipo(ámbito): descripción en minúscula, en ASCII y sin punto final. Tipos: ${types//|/, }." >&2
  exit 1
fi

if [[ "$subject" == *'!:'* && "$body" != *'BREAKING CHANGE:'* ]]; then
  echo "El commit ${subject} necesita BREAKING CHANGE: en el cuerpo." >&2
  exit 1
fi
