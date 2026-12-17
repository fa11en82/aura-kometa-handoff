FROM python:3.13-alpine

# tzdata: log times in your TZ
RUN apk add --no-cache tzdata \
 && mkdir -p /data /aura-staging /kometa \
 && chmod 777 /data

COPY aura-kometa-handoff.py aura-handoff.ini.example /app/

# Container defaults (an aura-handoff.ini in /data or HANDOFF_* variables override them):
#   /aura-staging  AURA's save folder        /kometa  Kometa's config folder (config.yml, assets/)
#   /data          state.json, protected.txt, replaced/, aura-handoff.ini
ENV HANDOFF_DOCKER=1 \
    HANDOFF_CONFIG=/data/aura-handoff.ini \
    INTERVAL=15 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

HEALTHCHECK --interval=5m --timeout=30s --start-period=30m --retries=2 \
  CMD ["python3", "/app/aura-kometa-handoff.py", "--health"]

ENTRYPOINT ["python3", "/app/aura-kometa-handoff.py"]
CMD ["--loop"]
