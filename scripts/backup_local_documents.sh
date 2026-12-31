# Helper sourced by backup.sh and restore.sh.
local_document_volume() {
  "${COMPOSE[@]}" run --rm --no-deps -T --entrypoint sh api -ec '
    root=${STORAGE_LOCAL_ROOT:-/tmp/lifepilot-documents}
    if [ "${STORAGE_BACKEND:-local}" = s3 ] || [ "$root" != /tmp/lifepilot-documents ] || ! mountpoint -q "$root"; then
      echo "The local backup and restore require the api_documents mount at /tmp/lifepilot-documents" >&2
      exit 1
    fi
    case "$1" in
      backup) exec tar -cf - -C "$root" . ;;
      check-empty|restore)
        first_entry="$(find "$root" -mindepth 1 -maxdepth 1 -print -quit)"
        if [ -n "$first_entry" ]; then
          echo "The target api_documents volume must be empty" >&2
          exit 1
        fi
        if [ "$1" = restore ]; then
          exec tar --no-same-owner --no-same-permissions -xf - -C "$root"
        fi
        ;;
    esac
  ' sh "$1"
}
