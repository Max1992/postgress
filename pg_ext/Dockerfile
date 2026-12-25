FROM postgres:16-alpine

RUN apk add --no-cache python3 py3-pip \
    && pip3 install --no-cache-dir --break-system-packages "setuptools<81" "psycopg[binary]" migra

COPY dump.py restore.py dump_data.py restore_data.py entrypoint.sh /usr/local/bin/

RUN chmod +x /usr/local/bin/dump.py /usr/local/bin/restore.py /usr/local/bin/dump_data.py /usr/local/bin/restore_data.py /usr/local/bin/entrypoint.sh

ENTRYPOINT ["entrypoint.sh"]
