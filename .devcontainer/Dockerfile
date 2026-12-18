FROM mcr.microsoft.com/devcontainers/python:3.11

# Install heavy system dependencies required for WeasyPrint PDF generation
RUN apt-get update && export DEBIAN_FRONTEND=noninteractive \
    && apt-get -y install --no-install-recommends \
    build-essential \
    python3-dev \
    python3-cffi \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    && apt-get clean -y \
    && rm -rf /var/lib/apt/lists/*