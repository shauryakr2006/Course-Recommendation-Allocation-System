#!/usr/bin/env bash
# Small interactive helper for the Flask elective-allocation portal.
# It never writes database passwords to disk or places them in command arguments.

set -Eeuo pipefail

# Do not allow an inherited xtrace setting to print commands containing secrets.
set +x 2>/dev/null || true

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "${SCRIPT_DIR}/web/app.py" ]]; then
  PROJECT_ROOT="$SCRIPT_DIR"
else
  PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
fi

fail() {
  printf 'Error: %s\n' "$*" >&2
  exit 1
}

if [[ ! -f "${PROJECT_ROOT}/web/app.py" ]]; then
  fail "Could not find web/app.py. Keep portal-dev.sh in the repository root or scripts/."
fi

cd "$PROJECT_ROOT"

usage() {
  cat <<'USAGE'
Usage:
  ./portal-dev.sh setup-live
  ./portal-dev.sh setup-sandbox
  ./portal-dev.sh setup-all
  ./portal-dev.sh migrate-sandbox
  ./portal-dev.sh account teacher USERNAME
  ./portal-dev.sh account student USN_OR_SR
  ./portal-dev.sh run [FLASK_RUN_OPTIONS...]

Database credentials are requested interactively and are not saved by this script.
For setup commands, enter the schema-owner credentials for the relevant database.
For account/run commands, enter the restricted runtime credentials.

Optional connection overrides (export before running this script):
  MYSQL_HOST, MYSQL_PORT, MYSQL_SOCKET
USAGE
}

prompt_db_credentials() {
  local area="$1"
  local purpose="$2"
  local user_var pass_var label db_user db_password

  case "$area" in
    portal)
      user_var='PORTAL_DB_USER'
      pass_var='PORTAL_DB_PASSWORD'
      label='Portal (elective_portal)'
      ;;
    sandbox)
      user_var='SANDBOX_DB_USER'
      pass_var='SANDBOX_DB_PASSWORD'
      label='Source sandbox (elective_sandbox; migration only)'
      ;;
    *)
      fail "Internal error: unknown database area '$area'."
      ;;
  esac

  printf '%s database credentials (%s)\n' "$label" "$purpose"
  read -r -p '  MySQL username: ' db_user
  [[ -n "$db_user" ]] || fail 'Database username cannot be empty.'

  read -r -s -p '  MySQL password: ' db_password
  printf '\n'
  [[ -n "$db_password" ]] || fail 'Database password cannot be empty.'

  printf -v "$user_var" '%s' "$db_user"
  printf -v "$pass_var" '%s' "$db_password"
  export "$user_var" "$pass_var"
  unset db_password
}

ensure_portal_secret_key() {
  # Honour a key supplied by the caller. Otherwise keep one private, persistent
  # key outside the repository so sessions survive restarts and new terminals.
  if [[ -n "${PORTAL_SECRET_KEY:-}" ]]; then
    export PORTAL_SECRET_KEY
    return
  fi

  local config_dir secret_file
  config_dir="${XDG_CONFIG_HOME:-${HOME}/.config}/course-recommendation-allocation-system"
  secret_file="${config_dir}/portal_secret_key"

  mkdir -p "$config_dir"
  chmod 700 "$config_dir"

  if [[ ! -s "$secret_file" ]]; then
    umask 077
    python -c 'import secrets; print(secrets.token_hex(32))' > "$secret_file"
    chmod 600 "$secret_file"
    printf 'Created a persistent local Flask secret key at %s\n' "$secret_file"
  fi

  PORTAL_SECRET_KEY="$(<"$secret_file")"
  [[ -n "$PORTAL_SECRET_KEY" ]] || fail 'Could not read or generate PORTAL_SECRET_KEY.'
  export PORTAL_SECRET_KEY
}

run_flask() {
  python -m flask --app web.app "$@"
}

command_name="${1:-}"
[[ -n "$command_name" ]] || { usage; exit 2; }
shift

case "$command_name" in
  setup-live)
    (($# == 0)) || fail 'setup-live does not accept extra arguments.'
    prompt_db_credentials portal 'schema-owner account; required to install tables and routines'
    run_flask setup-live
    ;;

  setup-sandbox)
    (($# == 0)) || fail 'setup-sandbox does not accept extra arguments.'
    prompt_db_credentials portal 'schema-owner account; sandbox tables are namespaced in elective_portal'
    run_flask setup-sandbox
    ;;

  setup-all)
    (($# == 0)) || fail 'setup-all does not accept extra arguments.'
    prompt_db_credentials portal 'schema-owner account; setup-live installs both portal and namespaced sandbox schemas'
    run_flask setup-live
    printf '\nPortal and namespaced sandbox schemas are ready.\n'
    ;;

  migrate-sandbox)
    (($# == 0)) || fail 'migrate-sandbox does not accept extra arguments.'
    prompt_db_credentials portal 'schema-owner account; required for the elective_portal target'
    prompt_db_credentials sandbox 'read-only account; required to read the elective_sandbox source'
    run_flask migrate-sandbox
    ;;

  account)
    (($# == 2)) || fail 'Use: account teacher USERNAME  OR  account student USN_OR_SR.'
    role="$1"
    identifier="$2"
    case "$role" in
      teacher|student) ;;
      *) fail "Role must be 'teacher' or 'student'." ;;
    esac
    prompt_db_credentials portal 'runtime account; needs the portal permissions required to create accounts'
    run_flask account "$role" "$identifier"
    ;;

  run)
    ensure_portal_secret_key
    prompt_db_credentials portal 'runtime account for the live portal'
    run_flask run "$@"
    ;;

  -h|--help|help)
    usage
    ;;

  *)
    usage >&2
    fail "Unknown command '$command_name'."
    ;;
esac
