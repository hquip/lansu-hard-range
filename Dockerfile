FROM python:3.12-slim

WORKDIR /app
COPY range.py /app/range.py

# main app on 7799, internal read-only service on loopback 9900
ENV APP_HOST=0.0.0.0 APP_PORT=7799 INTERNAL_PORT=9900
EXPOSE 7799

CMD ["python3", "-u", "range.py"]
