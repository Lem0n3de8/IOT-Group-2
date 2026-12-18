# Raspberry Pi: access for the team

How every team member reaches the Pi (`iot-pi`) from anywhere: Tailscale for the network, an SSH key for the login.
Hardware and OS settings: [hardware.md](hardware.md). **Pi admin:** Misael ([@sirbluefox](https://github.com/sirbluefox)).

| What | Where |
|---|---|
| SSH | `ssh iot-pi@iot-pi` (user `iot-pi`), key login only, no passwords |
| API and Swagger | <http://iot-pi:8000/docs> |
| Health check | <http://iot-pi:8000/health> |
| MQTT broker | `iot-pi:1883` |

All of these work only while Tailscale is running on your computer. Nothing on the Pi is reachable from the open
internet, and it must stay that way: **never forward ports** on a router to the Pi (the broker accepts anyone and
the history routes have no login).

## 1. Install Tailscale and join

1. Install Tailscale on your computer: <https://tailscale.com/download> (Windows, macOS, Linux; phones too).
2. Sign in with your own account (GitHub, Google, Microsoft or Apple login all work).
3. Ask Misael for an invite to the Pi and accept it while signed in. Afterwards `iot-pi` appears in your Tailscale
   machine list.
4. Check: `ping iot-pi`. If the short name does not resolve, use the full name or the `100.x.y.z` address that the
   Tailscale app shows for the Pi, everywhere in this document instead of `iot-pi`.

## 2. Create an SSH key

Do this once per computer. The commands are the same in a terminal on macOS and Linux and in PowerShell on Windows
10 and 11 (OpenSSH is built in).

```bash
ssh-keygen -t ed25519 -C "your-name-laptop"
```

- Press Enter to accept the default file (`~/.ssh/id_ed25519`). With the default name, `ssh` finds the key by itself.
- Choose a passphrase (recommended); it protects the key if your computer is lost.

This creates two files:

| File | What it is | Share it? |
|---|---|---|
| `~/.ssh/id_ed25519` | Private key | **Never.** Not in chat, not in git, not by email. |
| `~/.ssh/id_ed25519.pub` | Public key | Yes, this one goes to Misael. |

If you already have `~/.ssh/id_ed25519.pub`, skip `ssh-keygen` and use that key.

## 3. Send your public key to Misael

Print it and copy the single line (it starts with `ssh-ed25519`):

```bash
cat ~/.ssh/id_ed25519.pub                 # macOS, Linux
type $env:USERPROFILE\.ssh\id_ed25519.pub # Windows PowerShell
```

Send that line to Misael (team chat or a private message is fine, it is public by design). Only the line ending in
`.pub`. If what you are about to send contains `PRIVATE KEY`, stop: that is the wrong file.

Misael adds it on the Pi and tells you when you are in.

## 4. Connect

```bash
ssh iot-pi@iot-pi
```

The first time, confirm the fingerprint with `yes`.

**Key with another name or location:** pass it with `-i`, for example `ssh -i ~/.ssh/my_key iot-pi@iot-pi`. To
avoid typing it each time, add this to `~/.ssh/config` (create the file if it does not exist):

```
Host iot-pi
    HostName iot-pi
    User iot-pi
    IdentityFile ~/.ssh/my_key
```

Then `ssh iot-pi` is enough.

### Troubleshooting

| Message | Cause and fix |
|---|---|
| `Could not resolve hostname iot-pi` | Tailscale is not running or the invite was not accepted. Start Tailscale, or use the Pi's `100.x.y.z` address. |
| `Connection timed out` | The Pi is off or offline. Check its status in the Tailscale app and tell Misael. |
| `Permission denied (publickey)` | Your key is not on the Pi yet, or `ssh` is using another key. Try `ssh -i ~/.ssh/id_ed25519 iot-pi@iot-pi`; if that fails, ask Misael whether your key was added. |
| `WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED` | The Pi was reinstalled. Ask Misael to confirm, then run `ssh-keygen -R iot-pi` and connect again. |

## Rules on the Pi

- Everyone logs in as the shared user `iot-pi`. The sudo password is not shared; ask Misael for anything that needs
  root, such as packages, system settings or Docker.
- The stack runs from `~/IOT-Group-2/pi` with Docker Compose. Do not start a second copy of the service: both would
  connect to the broker as `roomrank-pi` and disconnect each other ([pi/README.md](../../../pi/README.md)).
- Do not edit files in that checkout by hand. Change code through a pull request, then update the Pi with
  `git pull` and `docker compose up -d --build`.

## For the Pi admin

Add a member (one key per line, keep the name at the end of the line so you know whose it is):

```bash
echo 'ssh-ed25519 AAAA... name-laptop' >> ~/.ssh/authorized_keys
```

Remove a member: delete their line from `~/.ssh/authorized_keys`, and remove their share in the Tailscale admin
console. Key expiry is disabled for the Pi in the Tailscale admin console, so it does not drop off the tailnet.
