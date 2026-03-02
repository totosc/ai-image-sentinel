FROM nginx:1.25-alpine

LABEL maintainer="ai-image-sentinel"
LABEL description="Minimal static frontend served by nginx"

# Copy nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy static frontend files
COPY index.html /usr/share/nginx/html/index.html

EXPOSE 80

# Health check: verify nginx is serving the frontend.
# wget is available in nginx:alpine; no extra install needed.
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -qO /dev/null http://localhost/ || exit 1
