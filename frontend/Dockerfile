# Builds both web apps and serves them with the API behind one origin (issue #10).
FROM node:22-alpine AS build
WORKDIR /src/user
COPY user/package.json user/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY user ./
RUN npm run build
WORKDIR /src/admin
COPY admin/package.json admin/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY admin ./
RUN npm run build -- --base=/admin/

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/user/dist /srv/user
COPY --from=build /src/admin/dist /srv/admin
