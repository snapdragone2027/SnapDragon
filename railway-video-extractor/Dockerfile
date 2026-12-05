FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates unzip chromium libnss3 libatk-bridge2.0-0 libatk1.0-0 libgbm1 libasound2 fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# yt-dlp uses Deno for YouTube challenge solving; WPC uses headless Chromium
# to mint per-video/session PO Tokens automatically at extraction time.
RUN curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh
ENV PATH="/usr/local/bin:${PATH}"
ENV YOUTUBEPOT_WPC_BROWSER_PATH=/usr/bin/chromium

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
