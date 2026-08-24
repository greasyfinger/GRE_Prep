# Frontend image: build the Vite app, serve the static bundle with nginx and
# proxy /api to the backend service.
FROM node:22-slim AS build

WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# In the container the app talks to the backend via the nginx /api proxy.
ENV VITE_API_BASE_URL=/api/v1
# Optional leaderboard page URL, baked in at build time. Empty => the frontend
# hides the leaderboard section entirely.
ARG VITE_LEADERBOARD_URL=""
ENV VITE_LEADERBOARD_URL=$VITE_LEADERBOARD_URL
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY infra/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
