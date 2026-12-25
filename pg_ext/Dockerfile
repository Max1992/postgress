FROM postgres:16-alpine

RUN apk add --no-cache python3

COPY dump.py restore.py /usr/local/bin/
COPY entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/entrypoint.sh

ENTRYPOINT ["entrypoint.sh"]
