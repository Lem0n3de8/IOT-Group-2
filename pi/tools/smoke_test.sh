#!/bin/sh
# End to end through the running Compose stack: a sensor message goes in by the broker, the ranking comes out.
# Run from pi/ after `docker compose up -d --build`, with PI_SIMULATOR=0 (issue #36).
set -eu  # every curl has --max-time: a service that accepts and never answers must fail the run, not hang it
API="${API:-http://localhost:8000}"
WEB="${WEB:-http://localhost:${WEB_PORT:-80}}"

wait_for() {  # wait_for <description> <url> <pattern>
    for _ in $(seq 1 60); do
        if curl -fs --max-time 5 "$2" 2>/dev/null | grep -q "$3"; then
            echo "ok: $1"
            return 0
        fi
        sleep 1
    done
    echo "FAILED: $1"
    curl -s --max-time 5 "$2" || true
    echo
    return 1
}

wait_for "service up, broker connected" "$API/health" '"mqtt":"connected"'
wait_for "rooms synced" "$API/api/v1/rooms" '"Room_1"'
docker compose exec -T mqtt mosquitto_pub -t confortroom/Room_1/sensors -s < ../sensors/message-example.json
wait_for "sensor message stored" "$API/api/v1/rooms/Room_1/readings/latest" '"temperature"'
wait_for "room ranked on that message" "$API/api/v1/ranking" '"rank":1,"room":{"id":"Room_1"'

# Admin routes (decision D21): closed without a token; with ADMIN_PASSWORD set, a login opens them.
status=$(curl -s --max-time 5 -o /dev/null -w '%{http_code}' "$API/api/v1/sensors/status")
if [ "$status" = 401 ]; then echo "ok: admin route needs a token"; else echo "FAILED: admin route gave $status"; exit 1; fi
if [ -n "${ADMIN_PASSWORD:-}" ]; then
    token=$(curl -fs --max-time 5 -H 'Content-Type: application/json' \
        -d "{\"username\":\"${ADMIN_USERNAME:-admin}\",\"password\":\"$ADMIN_PASSWORD\"}" \
        "$API/api/v1/auth/login" | sed -n 's/.*"token":"\([^"]*\)".*/\1/p')
    if curl -fs --max-time 5 -H "Authorization: Bearer $token" "$API/api/v1/sensors/status" | grep -q '"stale"'; then
        echo "ok: admin login and token"
    else
        echo "FAILED: admin login and token"
        exit 1
    fi
fi
wait_for "user interface served" "$WEB/" '<div id="root">'
wait_for "admin interface served" "$WEB/admin/" '/admin/assets/'
wait_for "API reachable through the web server" "$WEB/api/v1/rooms" '"Room_1"'
