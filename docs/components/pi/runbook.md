# Runbook

How to run RoomRank on the Raspberry Pi. Getting onto the Pi: [access.md](access.md). All commands run in
`~/IOT-Group-2/pi`.

## What runs

`docker compose` starts six containers, all restarted automatically after a crash or a reboot.

| Service | What it is | Address |
|---|---|---|
| `web` | UI1, UI2 and a proxy to the API | `http://iot-pi/` and `http://iot-pi/admin/` |
| `api` | The Pi service | `http://iot-pi:8000/docs` |
| `facilities`, `calendar` | Comm. C and D services | ports 8001 and 8002, `/docs` |
| `mqtt` | Broker for the sensor node | port 1883 |
| `db` | PostgreSQL | not reachable from outside |

The broker accepts anyone ([#20](https://github.com/Lem0n3de8/IOT-Group-2/issues/20)) and everything travels as plain
HTTP: run this on a closed network only. Every route except `/health`, Swagger and the login needs a token (D21, D24).

## Start and update

First time: `cp .env.example .env`, choose a database password (put the same one in `DATABASE_URL`) and set
`PI_SIMULATOR=0`. Then, and after every update:

```bash
git pull
sudo docker compose up -d --build
curl -s localhost:8000/health
```

`/health` must say `"status":"ok"` and `"mqtt":"connected"`. `lastReadingAt` is the last sensor message,
`lastSyncAt` the last reading of the facilities and calendar services.

### Admin login (first time)

With `PI_SIMULATOR=0` the admin routes need a token (decision D21,
[security.md](../frontend-admin/security.md)), and `api` does not start without these three values in the same
environment file as the database password:

1. `ADMIN_USERNAME=admin` (or another name).
2. `ADMIN_PASSWORD_HASH='…'`: run `sudo docker compose run --rm --no-deps api python tools/hash_password.py`, type
   the password twice (12 characters or more) and paste the printed line as it is. Keep the single quotes: without
   them Compose reads every `$` in the hash as a variable. The password itself is never stored.
3. `JWT_SECRET=` followed by the output of `openssl rand -hex 32`.

Then `sudo docker compose up -d` and log in at `http://iot-pi/admin/`. Every user needs an account too (decision D24):
the admin creates them with `POST /api/v1/users` (Swagger at `/docs`, button Authorize, paste the token of the login).
Until the user page has its login screen ([#99](https://github.com/Lem0n3de8/IOT-Group-2/issues/99)) set
`USER_LOGIN_REQUIRED=0` in the same file, so the ranking stays readable for UI1; remove the line afterwards. Changing `JWT_SECRET` logs everyone out;
changing the password means a new hash and a restart.

## Demo rooms (Room_2 to Room_5)

Only Room_1 has a real node. This publishes **simulated** readings for the other four, every 30 s:

```bash
sudo docker compose up -d --build demo         # start; it also comes back after a reboot
sudo docker compose logs --tail 5 demo         # one line per round
sudo docker compose stop demo                  # stop; the four rooms turn stale after 2 minutes
```

The readings are stored like real ones, so stop it when the demo is over. `DEMO_OPTIONS` in `.env` changes how it runs
(then `up -d demo` again): `--follow Room_1` starts from the real node's readings, `--start-hour 8 --speed 60` plays a
day in 24 minutes, so the ranking changes while you watch. What each room does:
[sensors/README.md](../../../sensors/README.md#demo-rooms-simulated).

## Look and stop

```bash
sudo docker compose ps
sudo docker compose logs --tail 50 -f api      # or web, facilities, calendar, mqtt, db
sudo docker compose restart api
sudo docker compose stop                       # keeps all data
```

## Settings

All in `.env`, described in [`pi/.env.example`](../../../pi/.env.example). Apply with `sudo docker compose up -d`.
Criteria and profiles are in `ml/criteria.json` and are reloaded while running.

## Backup

Sensor history is in the database only.

```bash
sudo docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/roomrank-$(date +%F).sql
```

## When something is wrong

| Symptom | Check |
|---|---|
| `"mqtt":"disconnected"` | `docker compose ps mqtt`; an `apt`-installed Mosquitto may hold port 1883 |
| No rooms | `docker compose logs facilities api` |
| Every sensor stale | Node powered and on the network; `BROKER_IP` in the firmware; `mosquitto_sub -t 'confortroom/#' -v` in the `mqtt` container |
| Room message rejected | `ROOM_ID` in the firmware must be a room the facilities service knows (`Room_1` to `Room_5`) |
| Web page does not load | Another program on port 80: set `WEB_PORT` in `.env` |
| `api` restarts in a loop | `docker compose logs api`: usually the password in `DATABASE_URL` differs from `POSTGRES_PASSWORD` |
| Wrong times | `timedatectl` must say the clock is synchronised |
| `api` exits with "authentication is misconfigured" | The message names the missing or wrong value: see [Admin login](#admin-login-first-time) |
| Login answers "too many failed logins" | 5 failures within a minute block every login for that minute; wait |

The password is fixed when the database is first created; changing it in `.env` later does not change it.
