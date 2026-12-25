FROM postgres:16-alpine

RUN apk add --no-cache python3

COPY dump.py /usr/local/bin/dump.py
COPY restore.py /usr/local/bin/restore.py

RUN chmod +x /usr/local/bin/dump.py /usr/local/bin/restore.py

ENTRYPOINT ["python3"]
