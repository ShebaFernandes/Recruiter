# Production source is production/source; the root development tree is not shipped.
FROM node:22-alpine AS build
RUN apk add --no-cache python3
WORKDIR /app/production/source/frontend
COPY production/ /app/production/
RUN python3 /app/production/check_source.py && npm ci
ENV VITE_API_URL=/api/v1 VITE_CANDIDATE_ONLY=true VITE_LEGAL_CONTENT_APPROVED=true
RUN npm run build && node scripts/check-built-assets.mjs

# Retain the current reviewed proxy, security controls and runtime dependencies.
# This pinned image must be present on the production builder; do not substitute an old base.
FROM sha256:c0ee0279542c9e524366f48b776c2fba6a8144ad0c9b5a8464849b1c7bde126f
COPY --from=build --chown=nginx:nginx /app/production/source/frontend/dist/ /usr/share/nginx/html/
RUN sed -i "s@script-src 'self'; connect-src 'self'@script-src 'self' https://www.googletagmanager.com; connect-src 'self' https://www.google-analytics.com https://region1.google-analytics.com@" /etc/nginx/conf.d/default.conf
RUN su nginx -s /bin/sh -c 'test -r /usr/share/nginx/html/index.html'
