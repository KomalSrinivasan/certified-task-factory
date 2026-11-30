FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update && apt-get install -y --no-install-recommends git less \
    && rm -rf /var/lib/apt/lists/*

# Shallow fetch of the exact base commit: no future history to peek at.
RUN git init -q /app && cd /app \
    && git remote add origin https://github.com/pallets/click \
    && git fetch -q --depth 1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && git checkout -q -B main FETCH_HEAD \
    && git remote remove origin && rm -f .git/FETCH_HEAD \
    && git config --global user.email dev@example.com && git config --global user.name dev

WORKDIR /app
RUN pip install --no-cache-dir -q pytest==8.4.2 && pip install --no-cache-dir -q --no-deps -e .
