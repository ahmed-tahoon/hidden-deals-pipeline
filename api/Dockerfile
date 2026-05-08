FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json ./
RUN npm install --omit=optional --no-audit --no-fund --include=dev

FROM node:20-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY package.json tsconfig.json ./
COPY src ./src
RUN npx tsc

FROM node:20-alpine AS runtime
ENV NODE_ENV=production \
    PORT=4000 \
    LISTINGS_PATH=/data/listings.json
WORKDIR /app

COPY package.json ./
RUN npm install --omit=dev --omit=optional --no-audit --no-fund

COPY --from=build /app/dist ./dist

RUN addgroup -S app && adduser -S app -G app && \
    mkdir -p /data && chown -R app:app /app /data
USER app

EXPOSE 4000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD wget --quiet --tries=1 --spider http://127.0.0.1:4000/health || exit 1

CMD ["node", "dist/server.js"]
