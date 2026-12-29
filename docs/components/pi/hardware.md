# Raspberry Pi: hardware and limits

Hardware, operating system and the limits they impose on the Pi service. Component overview: [README.md](README.md).

## Hardware / OS specs

| Item | Value |
|---|---|
| Model | Raspberry Pi 4 Model B |
| RAM | 4 GB |
| Storage | 64 GB microSD |
| OS | Raspberry Pi OS Lite (64-bit), Debian 13 "Trixie" (headless, no GUI); Docker needs the 64-bit image |
| Access | SSH only (headless), public-key login only; remote access over Tailscale ([access.md](access.md)) |
| Network | Ethernet to the same network as the Arduino; address not yet assigned |
| Connection to Arduino | MQTT over Ethernet (USB serial as fallback) |
| Software | Mosquitto broker, PostgreSQL, the RoomRank service (Python 3.11+) |

## OS install settings

Flashed with Raspberry Pi Imager (Device: Raspberry Pi 4, OS: Raspberry Pi OS Lite (64-bit)), with these
OS customisation settings:

| Setting | Value |
|---|---|
| Hostname | `iot-pi` (reach it as `iot-pi.local` on the LAN, `iot-pi` on the tailnet) |
| Username | `iot-pi` |
| Password | set, but never written in git; ask the Pi admin |
| Keyboard layout | `de` |
| SSH | enabled, "Allow public-key authentication only" |
| Wi-Fi | not recorded (a member's home network) |

The Pi is on Tailscale, so every team member can reach it from anywhere. How to get access (Tailscale invite,
creating an SSH key and sending the public key to Misael): [access.md](access.md).

After the first boot:

```bash
sudo apt update && sudo apt full-upgrade -y
sudo rpi-eeprom-update -a && sudo reboot             # bootloader update
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up                                     # open the printed link to add the Pi to the tailnet
sudo usermod -aG dialout iot-pi                       # USB serial to the Arduino (fallback link) without sudo
```

Then disable key expiry for the Pi in the Tailscale admin console. Plain `tailscale up` (not `--ssh`) keeps login on the SSH keys, so the Pi is still reachable on the LAN if Tailscale
is down.

## Constraints from the hardware

- 4 GB RAM and no GUI: services must be light. Prefer one small API process plus one database; avoid heavy stacks (e.g. full Grafana + Prometheus + ELK on the same Pi).
- microSD wears out under constant writes: keep logging modest and watch the write volume ([database.md](database.md)).
- The Pi has no real-time clock: use NTP so sensor timestamps and calendar comparisons are correct.
