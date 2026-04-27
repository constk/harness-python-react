# Frontend dev container — Vite dev server on :5173.
#
# docker-compose.yml mounts the host's frontend/ over /app and a separate
# anonymous volume over /app/node_modules so platform-native deps survive.
# The node_modules baked into this image is the production-resolved set the
# CI image scan inspects; the bind-mount overrides it at runtime.
#
# For a real deployment, add a multi-stage build that runs `npm run build`
# and copies dist/ onto an nginx:alpine; for the template's local-dev focus
# the dev server is sufficient.

FROM node:24-slim

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci || npm install

COPY . .

EXPOSE 5173

# --host 0.0.0.0 so the dev server is reachable from outside the container.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]
