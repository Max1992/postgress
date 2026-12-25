docker build -t pg-ext .

extract
docker run --rm -v "c:/work/bisoft/databases/pg:/out" pg-ext /usr/local/bin/dump.py "postgresql://username:password@server:5432/databasename" /out

restore
docker run --rm -v "c:/work/bisoft/databases/pg:/out" pg-ext /usr/local/bin/restore.py "postgresql://username:password@host.docker.internal:5432/databasename" /out
