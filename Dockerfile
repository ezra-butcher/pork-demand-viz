FROM python:3.12-slim

# build_data.py fetches with curl (system trust store); everything else is stdlib
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY build_data.py serve.py index.html ./

# data/ is mounted at runtime so data.json persists and refreshes without a rebuild
VOLUME ["/app/data"]

ENV BIND=0.0.0.0 PORT=8054
EXPOSE 8054

# Honors URL_PREFIX so the probe hits a real route when served at a sub-path
# behind the shared Funnel port
HEALTHCHECK --interval=60s --timeout=5s --start-period=10s \
    CMD python -c "import os, urllib.request; p='/'+os.environ.get('URL_PREFIX','/').strip('/')+'/'; urllib.request.urlopen('http://127.0.0.1:8054'+p.replace('//','/'), timeout=4)"

CMD ["python", "serve.py"]
