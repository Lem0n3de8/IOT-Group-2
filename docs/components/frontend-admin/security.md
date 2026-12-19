# Security: admin login and API tokens

**Owner:** Grégoire | **Decision:** D21 in [architecture.md](../../architecture.md), agreed in
[#7](https://github.com/Lem0n3de8/IOT-Group-2/issues/7) | **Implementation:**
[#45](https://github.com/Lem0n3de8/IOT-Group-2/issues/45)

The rules for who may call what on the Pi, and how. The Pi side is designed here but not built yet: today every
route is open (see [Current state](#current-state)).

## Goal and scope

We hold no personal data (NFR5), so security is kept proportionate: protect the admin side and earn the JWT bonus,
without extra infrastructure on the Pi.

| What | Protected by | Where |
|---|---|---|
| Admin routes of API 1 (sensor history, gaps, sensor status) | Admin JWT | This document |
| Rankings, rooms, facilities, events, criteria | Nothing: public by D11 | |
| Secrets (admin password hash, token secret) | Environment only, never committed (NFR4) | [Secrets](#secrets) |
| Comm. B (MQTT broker) | Out of scope here | Pi setup, [#20](https://github.com/Lem0n3de8/IOT-Group-2/issues/20) |
| SSH and remote access to the Pi | Keys and Tailscale | [pi/access.md](../pi/access.md) |

## Roles and routes

| Role | Who | Gets |
|---|---|---|
| anonymous | End users, UI1, anyone on the network | Public routes |
| `admin` | The administrator, through UI2 | Public routes and the admin routes |
| `client` | Third-party developers | Stretch goal, see [Stretch](#stretch-third-party-tokens) |

The admin routes are the ones marked `bearerAuth` in [`pi/openapi.yaml`](../../../pi/openapi.yaml):

| Route | Access |
|---|---|
| `GET /api/v1/rooms/{roomId}/readings` | admin |
| `GET /api/v1/rooms/{roomId}/gaps` | admin |
| `GET /api/v1/sensors/status` | admin |
| `POST /api/v1/auth/login` | public |
| Every other route, `/health` and Swagger | public |

A new admin route is protected by marking it `bearerAuth` in the contract and adding the `require_admin()` dependency.

## Credentials

- One admin account, from the environment: `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH`. No users table.
- The password is hashed with **Argon2id** (`argon2-cffi`, library defaults). A small script prints the hash for a
  given password, which is then put in the environment of the deployment.
- An unknown username and a wrong password give the same `401` and the same message, so the response does not tell
  which one was wrong.

## Token

| Rule | Value |
|---|---|
| Format and library | JWT, PyJWT |
| Algorithm | `HS256`; verification accepts `HS256` only (no `none`, no algorithm taken from the token) |
| Secret | `JWT_SECRET`, at least 32 random bytes. With auth enabled, the service refuses to start if it is missing or shorter |
| Claims | `sub` (username), `role: "admin"`, `iat`, `exp`, fixed `iss` and `aud`, all checked |
| Lifetime | 1 h, 30 s leeway for clock differences. No refresh route: the admin logs in again |
| Logout | UI2 forgets the token. There is no server-side revocation |
| Revoke every token | Change `JWT_SECRET` and restart the service |

## API behaviour

- `require_admin()` in [`pi/app/api/deps.py`](../../../pi/app/api/deps.py) stays the single place that decides
  access, so routes do not change when the rules do.
- A missing, malformed, expired or wrongly signed token gives `401` with the usual `{code, message}` body and a
  `WWW-Authenticate: Bearer` header. One message for all these cases.
- `403` is reserved for a second role (the `client` stretch goal) and not used for now.
- Login allows 5 failed attempts per minute per IP address, counted in memory, then answers `429`. In-memory counting
  is correct because the service runs one worker ([#20](https://github.com/Lem0n3de8/IOT-Group-2/issues/20)); it
  resets on restart.
- `AUTH_ENABLED` switches the checks on. It is **off by default in simulator mode**, so UI1, ranking and test work
  need no token, and **on otherwise**, so the demo and production set-up cannot be left open by accident.

## Where the code goes

The architecture test ([`pi/tests/test_architecture.py`](../../../pi/tests/test_architecture.py)) lets `app/api`
import only fastapi, pydantic and starlette. So the JWT and hashing libraries stay out of `api`:

| Layer | Piece |
|---|---|
| `ports/` | `AuthPort`: hash check, issue token, verify token |
| `adapters/` | PyJWT and Argon2 implementation of `AuthPort` |
| `services/auth_service.py` | Login logic, rate limit, `AUTH_ENABLED` |
| `api/` | Login route, and `require_admin()` calling the service |

The only change to the architecture test: `jwt` and `argon2` join the third-party imports allowed in `adapters`.

## UI2

- The token is kept in memory only, never in `localStorage` (nor `sessionStorage`). A page reload means logging in
  again.
- It is sent as `Authorization: Bearer <token>` on every call. UI2 already does so, although the Pi does not check it
  yet.
- Any `401` on an admin route, and reaching `expiresAt`, end the session and return to the login screen.
- `429` shows "Too many attempts"; a wrong password shows one message, whatever was wrong.
- While the Pi answers `501` on login (not built), UI2 opens a labelled demo session.

Tested in [`frontend/admin/src/auth/SessionProvider.test.tsx`](../../../frontend/admin/src/auth/SessionProvider.test.tsx)
and [`frontend/admin/src/api/client.test.ts`](../../../frontend/admin/src/api/client.test.ts).

## Secrets

- `JWT_SECRET` and `ADMIN_PASSWORD_HASH` live only in the environment of the machine that runs the service. The
  committed example configuration holds placeholders, never real values.
- The password itself is never stored anywhere, only its hash.
- Before each release, the repository and its history are scanned for secrets (NFR4).

## Transport

On the Pi, the `web` container ([`frontend/Caddyfile`](../../../frontend/Caddyfile), from
[#84](https://github.com/Lem0n3de8/IOT-Group-2/pull/84)) serves UI1 at `/` and UI2 at `/admin/`, and passes `/api`,
`/health` and Swagger on to the service. Browsers therefore see UI2 and the API on one origin: the token header needs
no CORS permission, and `CORS_ORIGINS` (D19) only matters for pages served from elsewhere.

| Path | Encrypted | Note |
|---|---|---|
| Team member to the Pi over Tailscale | Yes (WireGuard) | How we reach the Pi from home ([pi/access.md](../pi/access.md)) |
| Browser to Caddy on the lab network (port 80) | **No**, plain HTTP | Accepted for the demo, see below |
| Direct calls to the service (port 8000) | **No** | Still published for dev servers and tests; bypasses Caddy |

On plain HTTP the admin password and the token can be read by anyone on the same network. We accept this for the
demo because the network is closed, the data is not personal and the token lasts one hour.

HTTPS is a stretch goal and now only a configuration change: give the Caddyfile a site name with `tls internal`
(Caddy's own local certificate authority) and publish port 443. Browsers then warn until the Caddy root certificate
is trusted on the demo machine. It protects the login only if port 8000 is no longer published, or bound to
`127.0.0.1`.

## Accepted risks

| Risk | Effect | Mitigation |
|---|---|---|
| Plain HTTP on the lab network | Password and token readable on that network | Closed network; 1 h tokens; HTTPS in Caddy as a stretch |
| No server-side revocation | A stolen token works until it expires | 1 h lifetime; changing `JWT_SECRET` revokes all |
| One shared admin account | No record of which person did what | Read-only admin side; nothing to undo |
| Rate limit in memory | Reset by a restart | One worker; the Argon2 hash is slow to brute-force anyway |

## Stretch: third-party tokens

The API bonus (option 2 in #7, US17): a `client` role for third parties. `POST /api/v1/auth/token` exchanges a
`client_id` and `client_secret` for a JWT with `role: "client"`. `require_admin()` becomes `require_role(...)`, the
history routes accept `admin` or `client`, and the ranking stays public. Same mechanism, no redesign.

## Rejected

| Option | Why not |
|---|---|
| HTTP basic auth | Loses the JWT bonus; the browser sends the password on every request |
| RS256 | Only helps when the server that issues tokens and the one that checks them differ; here they are the same process |
| JWT for end users | Contradicts D11: rankings are public |
| Token in `localStorage` | Outlives the session and is readable by any script on the page |

## Current state

On 2026-12-19:

- **Pi:** not built. `require_admin()` allows every caller and the login route answers `501`
  ([#45](https://github.com/Lem0n3de8/IOT-Group-2/issues/45)).
- **Contract:** the login route and `bearerAuth` are in `pi/openapi.yaml`. The `429` response on login is still to add
  with #45.
- **UI2:** done as described above.

## Checks

From [#45](https://github.com/Lem0n3de8/IOT-Group-2/issues/45) and NFR4:

- [ ] `401` on every admin route without a token, with an expired token and with a wrongly signed token (test)
- [ ] `200` with a valid token; public routes work without one (test)
- [ ] Login: wrong password, unknown user and the sixth failure in a minute (`429`) (test)
- [ ] Service refuses to start with auth enabled and a short or missing secret (test)
- [ ] No secret in the repository or its history (scan)
- [ ] Swagger shows the scheme and the login route
