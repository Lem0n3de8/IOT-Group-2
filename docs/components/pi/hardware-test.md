# Test on the real hardware

For Misael (issue #22, #20). About an hour. Nothing here has run on the real Pi or Arduino yet, so problems are
expected: copy the output of the failing step into issue #22 and carry on with what still works.

## 1. Pi (once)

1. Raspberry Pi OS Lite **64-bit**, connected to the same network as the Arduino, with internet access (the clock
   comes from NTP): `timedatectl` must say `System clock synchronized: yes`.
2. Install Docker Engine with the Compose plugin: <https://docs.docker.com/engine/install/debian/>.
3. If Mosquitto was installed with `apt`, stop it, the stack brings its own broker: `sudo systemctl disable --now mosquitto`
4. Get the code and start it:

```bash
git clone https://github.com/Lem0n3de8/IOT-Group-2.git && cd IOT-Group-2/pi
cp .env.example .env        # choose a password, put the same one in DATABASE_URL, set PI_SIMULATOR=0
sudo docker compose up -d --build
curl -s localhost:8000/health
```

Expected: `"status":"ok"` and `"mqtt":"connected"`.

## 2. Arduino

Follow [`sensors/README.md`](../../../sensors/README.md) step 2 (firmware). Set `BROKER_IP` to the Pi's address
(`hostname -I`) and keep `ROOM_ID` = `Room_1`.

## 3. Checks

| # | Do | Expected |
|---|---|---|
| 1 | `sudo docker compose exec mqtt mosquitto_sub -t 'confortroom/#' -v` | One message per cycle from `Room_1` |
| 2 | `curl -s localhost:8000/api/v1/rooms/Room_1/readings/latest` | Temperature, humidity, sound, light, pressure and air quality, `"stale":false`, values that make sense |
| 3 | Unplug the Arduino's network cable for 5 minutes, then run step 2 again while it is unplugged | `"stale":true` |
| 4 | Plug it in again, wait 2 minutes, step 2 | `"stale":false`, without restarting anything |
| 5 | `curl -s -w '\n%{time_total} s\n' localhost:8000/api/v1/ranking` | `Room_1` ranked; time well under 2 s |
| 6 | `sudo reboot`, wait 2 minutes, `curl -s localhost:8000/health` | `"status":"ok"` without starting anything by hand |

## 4. Send back

The output of steps 2, 5 and 6, plus:

```bash
cat /proc/device-tree/model; uname -m; df -h /; sudo docker stats --no-stream; sudo docker compose logs api --tail 50
```

Also note how warm or loud the room was compared with what the sensors said; it helps to calibrate the thresholds.

## Remote access

The team reaches the Pi over Tailscale: [access.md](access.md). Do not forward SSH,
port 8000 or port 1883 from the home router: the broker accepts anyone and the Pi's routes are open while `USER_LOGIN_REQUIRED=0` is set.
