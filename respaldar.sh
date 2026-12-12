#!/usr/bin/env bash
set -euo pipefail

project_dir="${PROJECT_DIR:-/srv/libreria}"
compose_file="$project_dir/compose.prod.yaml"
backup_dir="$HOME/respaldos"
backup_date="$(date +%F)"
sql_backup="$backup_dir/libreria-$backup_date.sql.gz"
sql_tmp=""

if [[ ! -f "$compose_file" ]]; then
    printf 'No se encontró el archivo de Compose: %s\n' "$compose_file" >&2
    exit 1
fi

mkdir -p "$backup_dir"
sql_tmp="$(mktemp "$backup_dir/.libreria-$backup_date.XXXXXX")"
trap 'if [[ -n "$sql_tmp" ]]; then rm -f -- "$sql_tmp"; fi' EXIT

docker compose -f "$compose_file" exec -T db pg_dump -U postgres postgres | gzip -c > "$sql_tmp"
mv -f -- "$sql_tmp" "$sql_backup"
sql_tmp=""

media_backup="$backup_dir/media-$backup_date"
docker compose -f "$compose_file" cp web:/code/media "$media_backup"
touch "$media_backup"

find "$backup_dir" -mindepth 1 -maxdepth 1 -type f -name 'libreria-*.sql.gz' -mtime +7 -exec rm -f -- {} +
find "$backup_dir" -mindepth 1 -maxdepth 1 -type d -name 'media-*' -mtime +7 -exec rm -rf -- {} +

printf 'Respaldo completado: %s y %s\n' "$sql_backup" "$media_backup"
