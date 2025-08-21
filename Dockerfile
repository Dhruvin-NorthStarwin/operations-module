# Production Dockerfile for Operations Management Service with UV package manager
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/Backend

# Create app directory
WORKDIR /app

# Install system dependencies and UV
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gcc \
        libpq-dev \
        curl \
        netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

# Install UV package manager
RUN pip install uv

# Copy requirements and install Python dependencies with UV
COPY Backend/operations/requirements.txt .
RUN uv pip install --system --no-cache -r requirements.txt

# Copy Backend directory (includes operations and shared modules)
COPY Backend/ ./Backend/

# Set working directory to operations service
WORKDIR /app/Backend/operations

# Ensure static files and templates directories exist and have correct permissions
RUN mkdir -p /app/Backend/operations/static /app/Backend/operations/templates \
    && chmod -R 755 /app/Backend/operations/static /app/Backend/operations/templates

# Create non-root user for security
RUN adduser --disabled-password --gecos '' --uid 1006 operationsuser \
    && chown -R operationsuser:operationsuser /app
USER operationsuser

# Health check for operations service
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD sh -c 'curl -f http://localhost:${PORT:-8000}/health || exit 1'

# Expose operations service port
EXPOSE 8000

# Start operations service with Railway's PORT environment variable
CMD ["sh", "-c", "python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2"]
