FROM nginx:1.25-alpine

LABEL maintainer="ai-image-sentinel"
LABEL description="Minimal static frontend served by nginx"

# Copy nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy static frontend files
COPY index.html /usr/share/nginx/html/index.html

EXPOSE 80
