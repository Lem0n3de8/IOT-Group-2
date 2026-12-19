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

The broker accepts anyone and the history routes have no login yet: run this on a closed network only.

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

The password is fixed when the database is first created; changing it in `.env` later does not change it.
