# Use Python 3.13 as specified in pyproject.toml
FROM python:3.13-slim

# Set working directory
WORKDIR /app

# Copy project files
COPY pyproject.toml README.md ./
COPY src/ src/

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir .

# Create a non-root user for security
RUN groupadd --gid 1001 app && \
    useradd --uid 1001 --gid 1001 --create-home --shell /bin/bash app && \
    chown -R 1001:1001 /app && \
    mkdir -p /app/omemo_keys && \
    chown -R 1001:1001 /app/omemo_keys

# Switch to the non-root user
USER app

# Create a volume for OMEMO key persistence (directory)
VOLUME /app/omemo_keys

# Healthcheck: verify the bot's heartbeat file is fresh (< 2 min)
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --retries=3 \
    CMD python3 -c "import time, pathlib; t=pathlib.Path('/app/heartbeat'); exit(0 if t.exists() and time.time()-float(t.read_text().strip())<120 else 1)"

# Default command
CMD ["python3", "-m", "holmesbot.holmesbot"]
