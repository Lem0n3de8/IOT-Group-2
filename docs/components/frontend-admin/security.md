# Security: login, accounts and API tokens

**Owner:** Grégoire | **Decisions:** D21 and D24 (closed UI) in [architecture.md](../../architecture.md), agreed in
[#7](https://github.com/Lem0n3de8/IOT-Group-2/issues/7) | **Implementation:**
[#45](https://github.com/Lem0n3de8/IOT-Group-2/issues/45)

The rules for who may call what on the Pi, and how, as built. Set-up on the Pi:
[runbook](../pi/runbook.md#admin-login-first-time).

## Goal and scope

We store very little about people: a free username, a password hash, a role, and with booking which account reserved
which slot (NFR5). Security is proportionate to that: one login for everyone (D24), the JWT bonus, and no extra
infrastructure on the Pi.

| What | Protected by | Where |
|---|---|---|
| Admin routes: sensor status, alert history and handling, accounts | Admin JWT | This document |
| Rankings, rooms, facilities, events, criteria, readings and gaps, active alerts | JWT of any logged-in user (D24) | This document |
| Bookings | JWT; limits per account (BR6); own bookings only, except for an admin | D25 in [architecture.md](../../architecture.md) |
| Secrets (admin password hash, token secret, secret shared with the calendar and facilities services) | Environment only, never committed (NFR4) | [Secrets](#secrets) |
| Comm. B (MQTT broker) | Nothing yet: the broker accepts anyone | Security module, [#100](https://github.com/Lem0n3de8/IOT-Group-2/issues/100) |
| SSH and remote access to the Pi | Keys and Tailscale | [pi/access.md](../pi/access.md) |

## Roles and routes

| Role | Who | Gets |
|---|---|---|
| anonymous | Anyone on the network | Only `/health`, Swagger and the login |
| `user` | End users, through UI1 (D24) | Ranking, criteria, rooms, facilities, events, readings with their history and gaps, active alerts, own password |
| `admin` | The administrator, through UI2 | Everything a user gets, sensor status, alert history and handling, and the account routes |

Third-party developers use a normal `user` account ([#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)).

The protected routes are the ones marked `bearerAuth` in [`pi/openapi.yaml`](../../../pi/openapi.yaml):

| Route | Access |
|---|---|
| `GET /api/v1/rooms/{roomId}/readings`, `/gaps` | user or admin; always needs a login, also with `USER_LOGIN_REQUIRED=0` |
| `GET /api/v1/alerts/history`, `POST /api/v1/alerts/{alertId}/acknowledge`, `/close` | admin |
| `GET /api/v1/sensors/status` | admin |
| `GET`, `POST /api/v1/users`, `DELETE /api/v1/users/{username}` | admin |
| Ranking, criteria, rooms, facilities, events, latest readings, active alerts | user or admin (D24) |
| `POST /api/v1/auth/password` | user or admin, for their own account only |
| `POST /api/v1/auth/login`, `/health`, Swagger | public |

Every route marked `bearerAuth` in the contract lists its roles in `x-roles`. A new admin route is protected by
marking it in the contract and adding the `require_admin()` dependency, a route for every logged-in person by
`require_user()`. `USER_LOGIN_REQUIRED=0` switches off only the user check, for the time a front end has no login
page yet (default on; it has no effect while the checks are off).

## User accounts (D24, [#98](https://github.com/Lem0n3de8/IOT-Group-2/issues/98))

- Accounts are rows of the table `app_user` (migration `004_app_user.sql`): username (3 to 64 letters, digits or
  `. _ @ -`, unique without regard to case), Argon2id hash, role `user` or `admin`, creation time.
- The administrator of the environment (below) is the first account and cannot be deleted through the API. It creates
  the others with `POST /api/v1/users` (password of 12 characters or more). There is no
  self-registration. The administrator hands over a first password, which the user then changes with
  `POST /api/v1/auth/password` (current and new password; wrong ones count as failed logins). Usernames are pseudonyms: do not use a full name.
- Failed logins are counted per username (5 in a minute, then `429`), and 100 in a minute for all names together, so
  one person cannot lock out the others and guessing many names stays expensive.
- A deleted account can still read until its token expires (one hour, no revocation, D21), but no longer store
  anything. Its saved preference sets and its future bookings are deleted with it.

## Credentials

- The first administrator, from the environment: `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH`. Other accounts are in the database (see above).
- The password is hashed with **Argon2id** (`argon2-cffi`, library defaults).
  [`pi/tools/hash_password.py`](../../../pi/tools/hash_password.py) asks for the password twice (12 characters or
  more) and prints the hash, which is then put in the environment of the deployment. Another hash type is refused at
  start-up, so a password pasted by mistake is caught.
- An unknown username and a wrong password give the same `401` and the same message, so the response does not tell
  which one was wrong. The password is checked in both cases, so they also take the same time.

## Token

| Rule | Value |
|---|---|
| Format and library | JWT, PyJWT |
| Algorithm | `HS256`; verification accepts `HS256` only (no `none`, no algorithm taken from the token) |
| Secret | `JWT_SECRET`, at least 32 random bytes. With auth enabled, the service refuses to start if it is missing or shorter |
| Claims | `sub` (username), `roles` (`["user"]` or `["admin"]`), `iat`, `exp`, `iss: roomrank-pi`, `aud: roomrank-api`; all required and checked |
| Lifetime | 1 h, 30 s leeway. No refresh route: the admin logs in again |
| Logout | UI2 forgets the token. There is no server-side revocation |
| Revoke every token | Change `JWT_SECRET` and restart the service |

## API behaviour

- `require_admin()` in [`pi/app/api/deps.py`](../../../pi/app/api/deps.py) stays the single place that decides
  access, so routes do not change when the rules do.
- A missing, malformed, expired or wrongly signed token gives `401`
  `unauthorized` with the usual `{code, message}` body and a `WWW-Authenticate: Bearer` header. One message for all
  these cases. A valid token with the wrong role gives `403` `forbidden`, so that a UI does not end a good session
  ([#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)).
- Login answers:

  | Status | Code | When |
  |---|---|---|
  | `200` | | `{token, expiresAt, role}` |
  | `400` | `invalid_parameter` | Username or password missing, empty or too long |
  | `401` | `login_failed` | Wrong username or password |
  | `429` | `too_many_attempts` | 5 failed logins within a minute; `Retry-After` gives the seconds to wait |
  | `501` | `login_unavailable` | No admin account configured and checks off (simulator mode); UI2 opens a demo session |

- The failed logins are counted **per account, not per IP address**: behind Caddy every request reaches the
  service from the same address, and a forwarded address could be faked on port 8000. Once 5 failures fall within a
  minute, every login for that name is refused, the right password too, until the oldest is a minute old. An attempt counts from
  the moment it arrives until its password proves right, so parallel attempts cannot get past the limit. Failed and
  blocked logins are logged, without the username (people type their password there by mistake). The count is in memory,
  which is correct because the service runs one worker ([#20](https://github.com/Lem0n3de8/IOT-Group-2/issues/20)),
  and resets on restart.
- `AUTH_ENABLED` (`1` or `0`, anything else stops the service) switches the checks on. It is **off by default in
  simulator mode**, so UI1, ranking and test work need no token, and **on otherwise**, so the demo and production
  set-up cannot be left open by accident. With it on, the service refuses to start unless the secret, username and
  hash are all set and valid. A partial set-up is refused even with the checks off.

## Where the code is

The architecture test ([`pi/tests/test_architecture.py`](../../../pi/tests/test_architecture.py)) lets `app/api`
import only fastapi, pydantic and starlette. So the JWT and hashing libraries stay out of `api`:

| Layer | Piece |
|---|---|
| [`ports/auth.py`](../../../pi/app/ports/auth.py) | `AuthPort`: hash check, issue token, verify token |
| [`adapters/jwt_auth.py`](../../../pi/app/adapters/jwt_auth.py) | PyJWT and Argon2 implementation of `AuthPort` |
| [`services/auth_service.py`](../../../pi/app/services/auth_service.py) | Login logic, rate limit, `AUTH_ENABLED`, start-up checks |
| [`api/routes_auth.py`](../../../pi/app/api/routes_auth.py), [`api/deps.py`](../../../pi/app/api/deps.py) | Login and account routes, and `require_user()` and `require_admin()` calling the service |
| `repositories/` (`UserRepository`, memory and PostgreSQL) | Account storage |

The only change to the architecture test: `jwt` and `argon2` join the third-party imports allowed in `adapters`.

## UI2

- The token is kept in memory only, never in `localStorage` (nor `sessionStorage`). A page reload means logging in
  again.
- It is sent as `Authorization: Bearer <token>` on every call.
- Any `401` on an admin route, and reaching `expiresAt`, end the session and return to the login screen.
- `429` shows "Too many attempts"; a wrong password shows one message, whatever was wrong; `400` asks for both fields.
- When the Pi answers `501` on login (simulator mode without an admin account), UI2 opens a labelled demo session.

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
demo because the network is closed, the accounts are pseudonyms and the token lasts one hour.

HTTPS is part of the security module ([#100](https://github.com/Lem0n3de8/IOT-Group-2/issues/100)) and only a configuration change: give the Caddyfile a site name with `tls internal`
(Caddy's own local certificate authority) and publish port 443. Browsers then warn until the Caddy root certificate
is trusted on the demo machine. It protects the login only if port 8000 is no longer published, or bound to
`127.0.0.1`.

## Accepted risks

| Risk | Effect | Mitigation |
|---|---|---|
| Plain HTTP on the lab network | Password and token readable on that network | Closed network; 1 h tokens; HTTPS in Caddy planned ([#100](https://github.com/Lem0n3de8/IOT-Group-2/issues/100)) |
| No server-side revocation | A stolen token works until it expires | 1 h lifetime; changing `JWT_SECRET` revokes all |
| The first admin account is shared | No record of which person used it | Give each administrator an account of their own; keep the shared one for set-up |
| Bookings link an account to a room and a time | Someone with access to the database could see who sits where | Pseudonyms only; the link is deleted 30 days after the event or with the account; an administrator sees bookings, never whose they are; the calendar service never gets the username (D25) |
| Rate limit per account, in memory | Someone on the network can block one account's login for a minute at a time; a restart resets the count | Closed network; one worker; a valid token keeps working meanwhile; the Argon2 hash is slow to brute-force anyway |

## Third-party developers

A developer gets a `user` account and logs in with `POST /api/v1/auth/login`, like a UI. In Swagger, the button
**Authorize** takes the token. The brief asks for APIs that are "public first" and secured as a bonus; we go straight to
the bonus: the documentation is public, the data needs a token ([#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)).

## Rejected

| Option | Why not |
|---|---|
| HTTP basic auth | Loses the JWT bonus; the browser sends the password on every request |
| RS256 | Only helps when the server that issues tokens and the one that checks them differ; here they are the same process |
| JWT for end users | Rejected in D21 because D11 kept rankings public; D24 reverses that and extends this mechanism to users |
| A separate `client` role with its own tokens | A second mechanism to secure, for no gain over a user account ([#93](https://github.com/Lem0n3de8/IOT-Group-2/issues/93)) |
| Token in `localStorage` | Outlives the session and is readable by any script on the page |

## Checks

From [#45](https://github.com/Lem0n3de8/IOT-Group-2/issues/45) and NFR4, on 2026-12-21. Tests in
[`pi/tests/test_auth.py`](../../../pi/tests/test_auth.py); the admin routes are read from the contract, so a new
`bearerAuth` route is covered without editing the test.

- [x] `401` on every admin route without a token, and with an expired, wrongly signed, `alg: none`, other-audience,
  other-issuer, role-less or malformed token; same body and `WWW-Authenticate` header every time
- [x] `200` with a valid token; public routes work without one; every route is open with the checks off
- [x] Login: token valid for one hour; wrong password and unknown user give the same answer; the sixth failure in a
  minute is `429`, the right password too, and logins work again after the minute; ten parallel wrong logins reach
  the password check only five times; `expiresAt` equals the token's `exp`
- [x] The service refuses to start with the checks on and a missing secret, username or hash, a secret under 32
  bytes, a hash that is not Argon2id, or an `AUTH_ENABLED` other than `0` or `1`; with the checks off, it refuses a
  partial set-up
- [x] No known vulnerability in PyJWT, argon2-cffi and their dependencies (`pip-audit`)
- [x] Swagger shows the `bearerAuth` scheme on the same routes as the contract, and the login route
- [x] Secret scan of the changed files (`detect-secrets`): only the throwaway test values
- [x] Run by hand: the service with checks on and UI2 through its dev proxy; login, wrong password and the dashboard
  with a real token
- [ ] On the Pi, with the Compose stack ([runbook](../pi/runbook.md#admin-login-first-time))
