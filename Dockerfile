FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --chown=65534:65534 src src
COPY --chown=65534:65534 examples examples
COPY --chown=65534:65534 tests tests
COPY --chown=65534:65534 scripts scripts
USER 65534:65534
EXPOSE 3000
CMD ["python", "scripts/demo.py"]
