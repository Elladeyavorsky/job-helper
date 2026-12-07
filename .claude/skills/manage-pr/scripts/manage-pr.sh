#!/usr/bin/env bash
# Crea una PR contra la rama base, en draft salvo con --simple-mode, asignada al usuario autenticado y con la etiqueta del tipo.
# En GitLab crea un merge request con gitlab.mjs.

set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)

root=$(git rev-parse --show-toplevel 2>/dev/null) || {
  echo "No es un repositorio git." >&2
  exit 1
}
cd "$root"

# Rama base: GIT_WORKFLOW_BASE, staging si existe en origin, o la rama por defecto de origin.
detect_base() {
  local head candidate
  if [[ -n "${GIT_WORKFLOW_BASE:-}" ]]; then
    if [[ ! "$GIT_WORKFLOW_BASE" =~ ^[A-Za-z0-9._/-]+$ ]]; then
      echo "GIT_WORKFLOW_BASE tiene que ser el nombre de una rama." >&2
      return 1
    fi
    echo "${GIT_WORKFLOW_BASE#origin/}"
    return
  fi
  if git show-ref --verify --quiet refs/remotes/origin/staging; then
    echo "staging"
    return
  fi
  if head=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null); then
    echo "${head#origin/}"
    return
  fi
  for candidate in main master; do
    if git show-ref --verify --quiet "refs/remotes/origin/${candidate}"; then
      echo "$candidate"
      return
    fi
  done
  echo "No se pudo detectar la rama base. Defínela con GIT_WORKFLOW_BASE." >&2
  return 1
}

# El simple mode abre la pull request lista: --simple-mode va al final.
draft=yes
if [[ $# -gt 0 && "${!#}" == --simple-mode ]]; then
  draft=no
  set -- "${@:1:$#-1}"
fi

if [[ $# -lt 4 || $# -gt 5 || -z "$1" || -z "$2" || -z "$3" || -z "$4" ]]; then
  echo "Uso: manage-pr.sh RAMA TITULO CUERPO TIPO [BASE] [--simple-mode]" >&2
  exit 1
fi

branch=$1
title=$2
body=$3
type=$4

if [[ ! -f "$body" || ! -r "$body" ]]; then
  echo "El fichero del cuerpo debe existir y ser legible." >&2
  exit 1
fi

if [[ $# -eq 5 ]]; then
  base=$5
  if [[ ! "$base" =~ ^[A-Za-z0-9._/-]+$ ]]; then
    echo "La base tiene que ser el nombre de una rama." >&2
    exit 1
  fi
  base=${base#origin/}
else
  base=$(detect_base)
fi

# Quita comentarios HTML y código; deja el texto visible del cuerpo.

pr_body_in_fence=0
pr_body_in_comment=0
pr_body_fence_char=''
pr_body_visible=''

pr_body_strip_html_comments() {
  local s=$1
  pr_body_visible=''
  while true; do
    if [[ $pr_body_in_comment -eq 1 ]]; then
      if [[ "$s" == *'-->'* ]]; then
        s=${s#*'-->'}
        pr_body_in_comment=0
      else
        return 0
      fi
    elif [[ "$s" == *'<!--'* ]]; then
      pr_body_visible+=${s%%'<!--'*}
      s=${s#*'<!--'}
      pr_body_in_comment=1
    else
      pr_body_visible+=$s
      return 0
    fi
  done
}

pr_body_strip_inline_code() {
  local s=$1 out='' rest=''
  while [[ -n "$s" ]]; do
    if [[ "$s" == *'`'* ]]; then
      out+=${s%%'`'*}
      rest=${s#*'`'}
      if [[ "$rest" == *'`'* ]]; then
        s=${rest#*'`'}
      else
        out+='`'$rest
        s=''
      fi
    else
      out+=$s
      s=''
    fi
  done
  printf '%s' "$out"
}

pr_body_ltrim() { local s=$1; printf '%s' "${s#"${s%%[![:space:]]*}"}"; }
pr_body_rtrim() { local s=$1; printf '%s' "${s%"${s##*[![:space:]]}"}"; }

# github_issue_numbers_only_in_closes FILE
# Falla si hay un `#N` visible fuera de una línea propia `Closes #N`.
github_issue_numbers_only_in_closes() {
  local file=$1
  local section=''
  local lineno=0 line trimmed vtrim scanned
  pr_body_in_fence=0
  pr_body_in_comment=0
  pr_body_fence_char=''
  while IFS= read -r line || [[ -n "$line" ]]; do
    lineno=$((lineno + 1))
    line=${line%$'\r'}
    trimmed=$(pr_body_rtrim "$(pr_body_ltrim "$line")")
    if [[ $pr_body_in_fence -eq 1 ]]; then
      if [[ "${trimmed:0:3}" == "$pr_body_fence_char$pr_body_fence_char$pr_body_fence_char" ]]; then
        pr_body_in_fence=0
      fi
      continue
    fi
    pr_body_strip_html_comments "$line"
    vtrim=$(pr_body_rtrim "$(pr_body_ltrim "$pr_body_visible")")
    if [[ "${vtrim:0:3}" == '```' || "${vtrim:0:3}" == '~~~' ]]; then
      pr_body_fence_char=${vtrim:0:1}
      pr_body_in_fence=1
      continue
    fi
    if [[ "$vtrim" == '## Cómo probarlo' ]]; then
      section=como_probarlo
    elif [[ "$vtrim" =~ ^#{1,6}[[:space:]] ]]; then
      section=''
    fi
    scanned=$(pr_body_rtrim "$(pr_body_ltrim "$(pr_body_strip_inline_code "$pr_body_visible")")")
    if [[ "$section" == como_probarlo ]]; then
      continue
    fi
    if [[ "$scanned" =~ ^Closes\ #[1-9][0-9]*$ ]]; then
      continue
    fi
    if [[ "$scanned" =~ \#[0-9]+ ]]; then
      echo "${file}:${lineno}: un #N solo puede ir en una línea Closes #/Closes #N; el cuerpo no nombra la issue de otra forma." >&2
      return 1
    fi
  done <"$file"
  return 0
}

# Sin Node: dice si el repositorio es de GitLab, por GIT_WORKFLOW_FORGE (entorno o .env) o por origin.
looks_like_gitlab() {
  local declared=${GIT_WORKFLOW_FORGE:-} top common file line
  if [[ -z "$declared" ]] && top=$(git rev-parse --show-toplevel 2>/dev/null); then
    file="${top}/.env"
    if [[ ! -f "$file" ]]; then
      common=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || common=""
      file="$(dirname "$common")/.env"
    fi
    if [[ -f "$file" ]]; then
      line=$(grep -E '^[[:space:]]*(export[[:space:]]+)?GIT_WORKFLOW_FORGE[[:space:]]*=' "$file" | tail -n 1) || line=""
      declared=$(sed -E "s/^[^=]*=//; s/[[:space:]]+#.*$//; s/[\"'[:space:]]//g" <<<"$line")
    fi
  fi
  if [[ -n "$declared" ]]; then
    grep -qix 'gitlab' <<<"$declared"
    return
  fi
  # El host tiene que ser gitlab.com, no un nombre que lo contenga ni una ruta.
  git remote get-url origin 2>/dev/null | grep -qiE '^([a-z+]+://)?([^/@]*@)?(altssh\.)?gitlab\.com[:/]'
}

forge=github
if command -v node >/dev/null 2>&1; then
  forge=$(node "${here}/gitlab.mjs" forge) || exit $?
  if [[ "$forge" != github && "$forge" != gitlab ]]; then
    echo "No se pudo saber si el forge es GitHub o GitLab." >&2
    exit 1
  fi
elif looks_like_gitlab; then
  echo "Node no está instalado. Hace falta Node 24 o superior para GitLab." >&2
  exit 1
fi

if [[ "$forge" == gitlab ]]; then
  existing=$(node "${here}/gitlab.mjs" mr find "$branch" "$base")
else
  source "${here}/gh.sh"
  load_github_token
  existing=$(gh pr list --head "$branch" --base "$base" --state open --json url --jq '.[0].url // empty')
fi
if [[ -n "$existing" ]]; then
  echo "La pull request de ${branch} hacia ${base} ya existía: ${existing}"
  echo "No se ha tocado su cuerpo."
  exit 0
fi

# El título y el cuerpo se comprueban después de buscar la PR: una PR abierta antes de estas reglas se sigue encontrando.
bash "${here}/check-title.sh" "$title" >/dev/null || exit 1

if [[ "$forge" == gitlab ]]; then
  # GitLab: rechaza un `#N` en cualquier parte del cuerpo.
  if grep -Eq '#[0-9]' "$body"; then
    echo "El cuerpo no nombra la issue: deja «Closes #» sin número, lo completa link-pr-to-issue." >&2
    exit 1
  fi
  ready_args=()
  if [[ "$draft" == no ]]; then
    ready_args=(--simple-mode)
  fi
  node "${here}/gitlab.mjs" mr create "$branch" "$title" "$body" "$type" "$base" "${ready_args[@]+"${ready_args[@]}"}"
  echo "Base: ${base}"
  exit 0
fi

# GitHub: un `#N` visible solo en `Closes #N`. Cómo probarlo, comentarios y código quedan fuera.
if ! github_issue_numbers_only_in_closes "$body"; then
  exit 1
fi

label_args=()
if bash "${here}/ensure-label.sh" "$type"; then
  label_args=(--label "$type")
else
  status=$?
  [[ $status -eq 2 ]] || exit "$status"
fi

draft_args=()
if [[ "$draft" == yes ]]; then
  draft_args=(--draft)
fi

gh pr create --base "$base" --head "$branch" --title "$title" --body-file "$body" "${draft_args[@]+"${draft_args[@]}"}" --assignee "@me" "${label_args[@]+"${label_args[@]}"}"
echo "Base: ${base}"
