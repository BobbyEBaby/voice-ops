# The Voice Ops online server (relay.py) in a container, for any host that runs one: Fly.io (fly.toml), Render,
# Railway... Run ONE copy only: the matches live in its memory, so two copies would split them.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY relay.py battle.py ./
ENV PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080
USER nobody
CMD ["python", "relay.py"]
