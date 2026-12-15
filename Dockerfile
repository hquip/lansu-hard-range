FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY range.py /app/range.py
COPY afterimage/ /app/afterimage/

# main app on 7799, internal read-only service on loopback 9900
ENV APP_HOST=0.0.0.0 APP_PORT=7799 INTERNAL_PORT=9900
EXPOSE 7799

CMD ["python3", "-u", "range.py"]
