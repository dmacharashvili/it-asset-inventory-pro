# vlab InventoryPro - backend API image
# Code is bind-mounted at runtime (docker-compose.yml), so a `git pull` is live immediately
# (uvicorn --reload). The image only holds Python + dependencies; rebuild when requirements.txt changes.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# copy code too, so the image also works without the bind mount
COPY . .

EXPOSE 8000
ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
