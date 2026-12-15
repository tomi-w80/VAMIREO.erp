FROM node:22-alpine AS build
WORKDIR /app
# VERSION, CHANGELOG.md und die Handbücher aus dem Wurzelverzeichnis (Build-Kontext „root“,
# siehe compose.yaml) – die Anwendung zeigt genau die Handbücher ihrer Version (TA-H02)
COPY --from=root VERSION CHANGELOG.md /
COPY --from=root docs/BENUTZERHANDBUCH.md docs/ADMINISTRATION.md /docs/
COPY --from=root docs/bilder /docs/bilder
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
# Sicherheitsupdates der Systempakete beim Bauen (HL-601: Trivy prüft das fertige Image)
USER root
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY docker/security-headers.conf /etc/nginx/vamireo/security-headers.conf
COPY --chmod=755 docker/15-realip.sh /docker-entrypoint.d/15-realip.sh
COPY --from=build /app/dist /usr/share/nginx/html
# Lesbar für nginx (101), auch wenn die Arbeitskopie nur für root lesbar ist (umask 077)
RUN chmod -R a+rX /usr/share/nginx/html /etc/nginx/conf.d /etc/nginx/vamireo
# Das Basisabbild läuft bereits als nginx (101); hier ausdrücklich, damit es nicht verloren geht
USER 101
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
