FROM node:26-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG VITE_MAP_STYLE_LIGHT
ARG VITE_MAP_STYLE_DARK
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /src/dist /usr/share/nginx/html
ENV MAP_TILES_ORIGIN=https://tiles.openfreemap.org
EXPOSE 8080
