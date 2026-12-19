#!/bin/sh
# End to end through the running Compose stack: a sensor message goes in by the broker, the ranking comes out.
# Run from pi/ after `docker compose up -d --build`, with PI_SIMULATOR=0 (issue #36).
set -eu
API="${API:-http://localhost:8000}"
WEB="${WEB:-http://localhost:${WEB_PORT:-80}}"

wait_for() {  # wait_for <description> <url> <pattern>
    for _ in $(seq 1 60); do
        if curl -fs "$2" 2>/dev/null | grep -q "$3"; then
            echo "ok: $1"
            return 0
        fi
        sleep 1
    done
    echo "FAILED: $1"
    curl -s "$2" || true
    echo
    return 1
}

wait_for "service up, broker connected" "$API/health" '"mqtt":"connected"'
wait_for "rooms synced" "$API/api/v1/rooms" '"Room_1"'
docker compose exec -T mqtt mosquitto_pub -t confortroom/Room_1/sensors -s < ../sensors/message-example.json
wait_for "sensor message stored" "$API/api/v1/rooms/Room_1/readings/latest" '"temperature"'
wait_for "room ranked on that message" "$API/api/v1/ranking" '"rank":1,"room":{"id":"Room_1"'
wait_for "user interface served" "$WEB/" '<div id="root">'
wait_for "admin interface served" "$WEB/admin/" '/admin/assets/'
wait_for "API reachable through the web server" "$WEB/api/v1/rooms" '"Room_1"'
