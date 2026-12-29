# syntax=docker/dockerfile:1
FROM node:24 AS build
WORKDIR /src
COPY . .
# The bundler needs a lot of memory.
RUN npm ci \
    && npm run build

FROM python:3.13-slim
WORKDIR /app
COPY --from=build /src/dist static
CMD ["python", "-m", "app"]
