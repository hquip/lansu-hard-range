FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN mkdir -p /run/receipt /run/desk /app/range_files \
    && chown 11003:21000 /run/receipt \
    && chown 11002:21000 /run/desk \
    && chown 11001:21000 /app/range_files \
    && chmod 0750 /run/receipt /run/desk /app/range_files

FROM base AS receipt
COPY isolation/worker.py /app/worker.py
USER 11003:21000
CMD ["python3", "-I", "-B", "/app/worker.py"]

FROM base AS judge
COPY afterimage/ /app/afterimage/
COPY isolation/desk_service.py /app/desk_service.py
USER 11002:21000
ENV DESK_RECEIPTS=worker
CMD ["python3", "/app/desk_service.py"]

FROM base AS entry
RUN mkdir /run/range && chown 11001:21000 /run/range && chmod 0750 /run/range
COPY isolation/entry.py /app/entry.py
USER 11004:21000
EXPOSE 7799
CMD ["python3", "-I", "-B", "/app/entry.py"]

FROM base AS web
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
RUN mkdir /run/range && chown 11001:21000 /run/range && chmod 0750 /run/range
COPY range.py /app/range.py
COPY isolation/gateway.py /app/gateway.py
USER 11001:21000

# Only the separate entry service publishes a TCP port.
ENV DESK_TRANSPORT=unix INTERNAL_PORT=9900

CMD ["python3", "-u", "range.py"]
