# Production source is production/source; the root development tree is not shipped.
FROM node:22-alpine AS build
RUN apk add --no-cache python3
WORKDIR /app/production/source/frontend
COPY production/ /app/production/
RUN python3 /app/production/check_source.py && npm ci
ENV VITE_API_URL=/api/v1 VITE_CANDIDATE_ONLY=true VITE_LEGAL_CONTENT_APPROVED=true
RUN npm run build && node scripts/check-built-assets.mjs

# Retain the current reviewed proxy, security controls and runtime dependencies.
# Pin the currently served runtime and retain its assets for already open client sessions.
FROM sha256:de9b06ca932034e7ba0bf4284a252a3443d4be37e5eb63e9bbbba49663721859
COPY --from=build --chown=nginx:nginx /app/production/source/frontend/dist/ /usr/share/nginx/html/
RUN sed -i "s@script-src 'self'; connect-src 'self'@script-src 'self' https://www.googletagmanager.com; connect-src 'self' https://www.google-analytics.com https://region1.google-analytics.com@" /etc/nginx/conf.d/default.conf
RUN su nginx -s /bin/sh -c 'test -r /usr/share/nginx/html/index.html'
