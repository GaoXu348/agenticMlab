FROM node:20-alpine AS build
WORKDIR /app

COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY . .

ARG VITE_BACKEND_HTTP
ARG VITE_BACKEND_WS
ENV VITE_BACKEND_HTTP=$VITE_BACKEND_HTTP
ENV VITE_BACKEND_WS=$VITE_BACKEND_WS

RUN npm run build

FROM nginx:alpine AS runtime
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 3000
CMD ["nginx", "-g", "daemon off;"]
