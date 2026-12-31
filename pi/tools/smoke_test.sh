#!/bin/sh
# End to end through the running Compose stack: a sensor message goes in by the broker, the ranking comes out.
# Run from pi/ after `docker compose up -d --build`, with PI_SIMULATOR=0 (issue #36).
set -eu  # every curl has --max-time: a service that accepts and never answers must fail the run, not hang it
API="${API:-http://localhost:8000}"
WEB="${WEB:-http://localhost:${WEB_PORT:-80}}"

TOKEN=""
get() {  # get <curl arguments>: sends the token once there is one (the UI is closed, decision D24)
    if [ -n "$TOKEN" ]; then curl -fs --max-time 5 -H "Authorization: Bearer $TOKEN" "$@"; else curl -fs --max-time 5 "$@"; fi
}
login() {  # login <username> <password>: the token on stdout
    curl -fs --max-time 5 -H 'Content-Type: application/json' -d "{\"username\":\"$1\",\"password\":\"$2\"}" \
        "$API/api/v1/auth/login" | sed -n 's/.*"token":"\([^"]*\)".*/\1/p'
}
code() {  # code <url> [token]: the HTTP status
    if [ -n "${2:-}" ]; then curl -s --max-time 5 -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $2" "$1"
    else curl -s --max-time 5 -o /dev/null -w '%{http_code}' "$1"; fi
}

wait_for() {  # wait_for <description> <url> <pattern>
    for _ in $(seq 1 60); do
        if get "$2" 2>/dev/null | grep -q "$3"; then
            echo "ok: $1"
            return 0
        fi
        sleep 1
    done
    echo "FAILED: $1"
    get "$2" || true
    echo
    return 1
}

wait_for "service up, broker connected" "$API/health" '"mqtt":"connected"'
# The whole UI is closed (decision D24): rooms and ranking need a token. ADMIN_PASSWORD is the throwaway admin of the run.
if [ -n "${ADMIN_PASSWORD:-}" ]; then
    TOKEN=$(login "${ADMIN_USERNAME:-admin}" "$ADMIN_PASSWORD")
    if [ -n "$TOKEN" ]; then echo "ok: admin login and token"; else echo "FAILED: admin login"; exit 1; fi
fi
if [ "$(code "$API/api/v1/rooms")" = 401 ]; then echo "ok: rooms need a token"; elif [ -z "$TOKEN" ]; then :; else echo "FAILED: rooms are open"; exit 1; fi
wait_for "rooms synced" "$API/api/v1/rooms" '"Room_1"'
docker compose exec -T mqtt mosquitto_pub -t confortroom/Room_1/sensors -s < ../sensors/message-example.json
wait_for "sensor message stored" "$API/api/v1/rooms/Room_1/readings/latest" '"temperature"'
wait_for "room ranked on that message" "$API/api/v1/ranking" '"rank":1,"room":{"id":"Room_1"'

# Emergency module (#51): an alert takes the room out of the ranking, the next normal message brings it back.
sed 's/{/{"kind":"alert","alertType":"gas",/' ../sensors/message-example.json | docker compose exec -T mqtt mosquitto_pub -t confortroom/Room_1/sensors -s
wait_for "alert is active" "$API/api/v1/alerts" '"type":"gas","state":"active"'
wait_for "room in alert is not ranked" "$API/api/v1/ranking" '"reasons":\["alert"'
docker compose exec -T mqtt mosquitto_pub -t confortroom/Room_1/sensors -s < ../sensors/message-example.json
wait_for "alert ended by a normal message" "$API/api/v1/alerts" '^\[\]$'

# Booking (#94) through the real calendar service, tomorrow at 02:00 UTC, when nothing else is booked.
if [ -n "$TOKEN" ]; then
    day=$(date -u -d tomorrow +%F)
    book() {
        curl -s --max-time 10 -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
            -d "{\"start\":\"${day}T02:00:00Z\",\"end\":\"${day}T03:00:00Z\"}" "$API/api/v1/rooms/Room_1/bookings"
    }
    booked=$(book | sed -n 's/.*"id":"\([^"]*\)".*/\1/p')
    if [ -n "$booked" ]; then echo "ok: room booked"; else echo "FAILED: booking: $(book)"; exit 1; fi
    if book | grep -q '"slot_taken"'; then echo "ok: second booking of the slot refused"; else echo "FAILED: double booking"; exit 1; fi
    if get "$API/api/v1/rooms/Room_1/events?from=${day}T02:00:00Z&to=${day}T03:00:00Z" | grep -q '"start"'; then echo "ok: the Pi knows the booking"; else echo "FAILED: booking not synced"; exit 1; fi
    get -X DELETE "$API/api/v1/bookings/$booked" && echo "ok: booking cancelled"
fi

# Admin routes (decision D21) stay closed to users (decision D24): a user account reads rooms but not the sensor status.
if [ -n "$TOKEN" ]; then
    if [ "$(code "$API/api/v1/sensors/status")" = 401 ]; then echo "ok: admin route needs a token"; else echo "FAILED: admin route is open"; exit 1; fi
    if get "$API/api/v1/sensors/status" | grep -q '"stale"'; then echo "ok: admin token opens the admin route"; else echo "FAILED: admin route"; exit 1; fi
    user="smoke-user"
    password="smoke-$(date +%s)-password"
    created=$(curl -s --max-time 5 -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
        -d "{\"username\":\"$user\",\"password\":\"$password\"}" "$API/api/v1/users")
    if [ "$created" = 201 ] || [ "$created" = 409 ]; then echo "ok: user account created"; else echo "FAILED: creating a user gave $created"; exit 1; fi
    if [ "$created" = 201 ]; then
        user_token=$(login "$user" "$password")
        [ "$(code "$API/api/v1/rooms" "$user_token")" = 200 ] && echo "ok: user reads rooms" || { echo "FAILED: user cannot read rooms"; exit 1; }
        [ "$(code "$API/api/v1/sensors/status" "$user_token")" = 403 ] && echo "ok: user is kept out of the admin routes" || { echo "FAILED: user reaches an admin route"; exit 1; }
        curl -s --max-time 5 -o /dev/null -X DELETE -H "Authorization: Bearer $TOKEN" "$API/api/v1/users/$user"
    fi
fi
wait_for "user interface served" "$WEB/" '<div id="root">'
wait_for "admin interface served" "$WEB/admin/" '/admin/assets/'
wait_for "API reachable through the web server" "$WEB/api/v1/rooms" '"Room_1"'
