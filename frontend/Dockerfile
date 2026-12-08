# Static React build served by nginx, for a Railway service with Root Directory = "frontend".
FROM node:22-slim AS build
WORKDIR /web
COPY package*.json ./
RUN npm ci
COPY . .
# Railway passes service variables to the build as args when declared; baked into the bundle by Vite.
ARG VITE_API_URL=""
ENV VITE_API_URL=$VITE_API_URL
# vite.config.ts writes into ../backend for the single-service build; override for this one.
RUN npm run build -- --outDir /web/dist --emptyOutDir

FROM nginx:1.27-alpine
# The official image renders /etc/nginx/templates/*.template with env vars (so $PORT) at startup.
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /web/dist /usr/share/nginx/html
ENV PORT=8080
EXPOSE 8080
