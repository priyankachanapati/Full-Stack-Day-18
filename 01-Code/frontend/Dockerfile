# syntax=docker/dockerfile:1.7
# Day 18: web image. Stage 1 builds the React app with Node; stage 2 is an unprivileged nginx that serves the
# static files and forwards /api/* to the API container, so the browser talks to one origin (no CORS) and the
# API is not exposed by itself. No Node, no source, no node_modules in the final image.

FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY . .
# A path, not a host: the same image works on any domain.
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/healthz || exit 1
