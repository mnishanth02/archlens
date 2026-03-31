# ============================================================
# Web frontend — multi-stage build
# Stage 1: Build React app with Vite
# Stage 2: Serve static files with nginx
# ============================================================

# --- Stage 1: Build ---
FROM node:20-slim AS builder

# Install pnpm
RUN npm install -g pnpm@9

WORKDIR /workspace

# Copy workspace configuration files first (layer caching)
COPY pnpm-workspace.yaml ./
COPY package.json ./
COPY .npmrc* ./

# Copy package.json files for all workspace packages
# (pnpm needs these to resolve the dependency graph)
COPY apps/web/package.json apps/web/
COPY packages/api-client/package.json packages/api-client/

# Install dependencies (cached unless package.json or lockfile changes)
COPY pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# Copy TypeScript configs
COPY tsconfig.base.json ./
COPY apps/web/tsconfig.json apps/web/
COPY apps/web/tsconfig.app.json* apps/web/
COPY apps/web/tsconfig.node.json* apps/web/

# Copy source code and build configuration
COPY apps/web/vite.config.ts apps/web/
COPY apps/web/index.html apps/web/
COPY apps/web/src/ apps/web/src/
COPY apps/web/public/ apps/web/public/

# Copy api-client source if it exists (will be needed in Phase 3+)
COPY packages/api-client/src/ packages/api-client/src/

# Build the web app
WORKDIR /workspace/apps/web
RUN pnpm build

# --- Stage 2: Serve ---
FROM nginx:1.27-alpine AS production

# Remove default nginx config
RUN rm /etc/nginx/conf.d/default.conf

# Copy custom nginx config
COPY infra/docker/nginx.conf /etc/nginx/conf.d/default.conf

# Copy built static files from builder stage
COPY --from=builder /workspace/apps/web/dist /usr/share/nginx/html

RUN touch /var/run/nginx.pid && \
    chown -R nginx:nginx /usr/share/nginx/html /var/cache/nginx /var/log/nginx /etc/nginx/conf.d /var/run/nginx.pid

USER nginx

EXPOSE 8080

CMD ["nginx", "-g", "daemon off;"]
