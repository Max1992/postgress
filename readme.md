# Окружение для работы с PostgreSQL и pgAdmin (`pg_ext`)

Набор инструментов в Docker для локальной работы с базой данных PostgreSQL через веб-интерфейс pgAdmin, а также утилита **`pg_ext`** (на базе Python, `psql` и **migra**) для выгрузки, сравнения и накатывания миграций структуры базы данных.

---

## Утилита `pg_ext`

Позволяет выгружать схему БД в файлы, генерировать SQL-миграции (`diff`) и обновлять целевую базу данных без необходимости устанавливать утилиты PostgreSQL и `migra` локально. Во всех командах директория **`/out`** используется по умолчанию.

### 1. Сборка образа

Выполните в директории с `Dockerfile`:

```bash
docker build -t pg-ext .
```

### 2. Выгрузка структуры базы данных (`dump`)

Сохраняет дамп структуры из указанной базы в примонтированную локальную папку (по умолчанию в `/out`):

```bash
docker run --rm -v "/[путь_к_папке]:/out" pg-ext dump "postgresql://[username]:[password]@[server]:5432/[databasename]"
```

*(При необходимости можно указать другую директорию внутри контейнера вторым аргументом: `dump "<db_url>" /custom_dir`).*

### 3. Восстановление структуры базы данных (`restore`)

Разворачивает сохранённый дамп структуры (по умолчанию из `/out`) в целевую базу данных:

```bash
docker run --rm -v "/[путь_к_папке]:/out" pg-ext restore "postgresql://[username]:[password]@host.docker.internal:5432/[databasename]"
```

### 4. Генерация SQL-миграции (`diff`)

Сравнивает текущую целевую базу данных с эталонной структурой (по умолчанию из `/out`, разворачивая её во временную БД `_migra_stage_tmp`) и формирует SQL-скрипт миграции через `migra --unsafe` (включая операции `DROP` и `ALTER` для колонок и типов):

* **Вывести SQL-миграцию в консоль:**
  ```bash
  docker run --rm -v "/[путь_к_папке]:/out" pg-ext diff "postgresql://[username]:[password]@host.docker.internal:5432/[databasename]"
  ```

* **Сохранить SQL-миграцию сразу в файл внутри примонтированной папки:**
  ```bash
  docker run --rm -v "/[путь_к_папке]:/out" pg-ext diff "postgresql://[username]:[password]@host.docker.internal:5432/[databasename]" /out/migration.sql
  ```

*(Если схема лежит не в `/out`, путь к папке передаётся третьим аргументом: `diff "<db_url>" /out/migration.sql /custom_dir`).*

### 5. Обновление структуры базы данных (`update`)

Поддерживает два режима работы в зависимости от переданного пути (если путь не указан, используется папка `/out`). Все изменения накатываются в **единой транзакции** (`--single-transaction`) с остановкой при первой ошибке (`ON_ERROR_STOP=1`):

* **Сгенерировать и сразу применить изменения из папки со схемой `/out`:**
  ```bash
  docker run --rm -v "/[путь_к_папке]:/out" pg-ext update "postgresql://[username]:[password]@host.docker.internal:5432/[databasename]"
  ```

* **Накатить готовый `.sql` файл миграции:**
  ```bash
  docker run --rm -v "/[путь_к_папке]:/out" pg-ext update "postgresql://[username]:[password]@host.docker.internal:5432/[databasename]" /out/migration.sql
  ```

### 6. Запись логов выполнения в файл (опционально)

Синтаксис сохранения консольного вывода в файл на хост-машине зависит от используемого терминала:

* **Linux / macOS / Git Bash:**
  ```bash
  docker run --rm -v "/[путь_к_папке]:/out" pg-ext dump "postgresql://[username]:[password]@[server]:5432/[databasename]" > dump.log 2>&1
  ```

* **Windows PowerShell:**
  ```powershell
  docker run --rm -v "/[путь_к_папке]:/out" pg-ext dump "postgresql://[username]:[password]@[server]:5432/[databasename]" *> dump.log
  ```

* **Windows CMD (командная строка):**
  ```cmd
  docker run --rm -v "/[путь_к_папке]:/out" pg-ext dump "postgresql://[username]:[password]@[server]:5432/[databasename]" > dump.log
  ```

*(Примечание: не используйте флаг `-t` при перенаправлении вывода в файл, чтобы избежать попадания лишних управляющих символов в лог. В Windows CMD не используйте конструкцию `2>&1` в конце команды — из-за особенностей парсинга амперсанда она может создавать пустой файл `$!` вместо записи ошибок).*

---

## Примечания по параметрам и сборке

* **`/[путь_к_папке]`** — абсолютный путь к локальной директории на вашем компьютере (например, `C:/dumps` в Windows или `/Users/name/dumps` в macOS/Linux).
* **`[username]:[password]`** — логин и пароль пользователя PostgreSQL. Для команд `diff` и `update` (при работе с папкой) пользователь должен иметь права на создание/удаление баз данных (`CREATEDB`) и доступ к системной БД `postgres`, так как создаётся временная база `_migra_stage_tmp`.
* **`[server]`** — адрес сервера БД (`host.docker.internal`, если база запущена локально на хосте, или имя контейнера, если в общей Docker-сети).
* **`[databasename]`** — имя целевой базы данных. При необходимости отключить SSL передайте параметр в URL: `postgresql://.../db?sslmode=disable`.
* **Формат переноса строк (для Windows):** файлы скриптов (`entrypoint.sh`, `dump.py`, `restore.py`) должны использовать окончания строк **Unix (`LF`)**, а не Windows (`CRLF`). Если при запуске контейнера возникает ошибка `exec /usr/local/bin/entrypoint.sh: no such file or directory`, переведите формат конца строк в `LF` в вашем редакторе (например, в Notepad++: *Правка → Формат конца строк → Unix (LF)*) и пересоберите образ.
