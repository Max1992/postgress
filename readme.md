# Утилиты для работы со схемой и данными PostgreSQL (`pg-tools`)

Набор PowerShell-скриптов на базе Docker-образа **`pg-ext`** (Python, `psql` и **migra**) для выгрузки и восстановления структуры и данных PostgreSQL, генерации SQL-миграций и их безопасного транзакционного применения.

---

## 1. Подготовка и сборка образа

### Сборка Docker-образа
Перед первым использованием соберите локальный Docker-образ (выполните в директории с `Dockerfile`):

```powershell
docker build -t pg-ext .
```

### Разблокировка `.ps1` скриптов после скачивания в Windows
Если вы скачали архив или файлы скриптов из браузера / Git, Windows по умолчанию помечает их как небезопасные (поток `Zone.Identifier`) и при запуске выдаст ошибку **`UnauthorizedAccess` / `выполнение сценариев отключено в этой системе`** или запросит подтверждение для каждого файла.

Чтобы снять блокировку со всех скриптов в папке и разрешить запуск локальных сценариев, выполните один раз в PowerShell:

```powershell
# Снять пометку «скачано из интернета» со всех .ps1 файлов в папке pg-tools
Get-ChildItem -Path "C:\путь\к\pg-tools\*.ps1" | Unblock-File

# Разрешить выполнение локальных скриптов для текущего пользователя (если ранее не настраивалось)
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

*(Совет: добавьте папку `pg-tools` в системную переменную среды `PATH` в Windows — тогда скрипты можно будет вызывать из любой директории проекта без указания полного пути к ним).*

---

## 2. Общие параметры скриптов

Все скрипты автоматически экранируют спецсимволы в пароле и по умолчанию используют текущую рабочую директорию (`(Get-Location).Path`).

**Обязательные параметры подключения для всех команд:**
* **`-ServerName`** — адрес сервера БД (например, `host.docker.internal` для локального сервера или IP/домен удалённого сервера).
* **`-DatabaseName`** — имя базы данных (в скриптах структуры также используется как имя подпапки внутри `-OutputDir` / `-SourceDir`).
* **`-UserName`** — имя пользователя PostgreSQL.
* **`-Password`** — пароль пользователя (может содержать любые спецсимволы).

---

## 3. Работа со структурой базы данных

### Выгрузка схемы (`dump.ps1`)
Создаёт при необходимости директорию `-OutputDir` и выгружает структуру БД по отдельным `.sql` файлам в подпапку `<OutputDir>\<DatabaseName>`:

```powershell
.\dump.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" -OutputDir "C:\work\pg"
```

### Развёртывание схемы с нуля (`restore.ps1`)
Создаёт целевую БД (если она отсутствует) и разворачивает структуру из подпапки `<SourceDir>\<DatabaseName>` *(в `-SourceDir` указывается родительская папка, без имени самой базы)*:

```powershell
.\restore.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" -SourceDir "C:\work\pg"
```

---

## 4. Генерация и применение SQL-миграций

### Генерация файла миграции (`diff.ps1`)
Сравнивает целевую БД с подпапкой `<SourceDir>\<DatabaseName>` (разворачивая её во временную БД `_migra_stage_tmp`) и сохраняет SQL-скрипт изменений по пути `-OutFile` (по умолчанию `.\migrate.sql`; может располагаться в любой отдельной директории).

**Обязательный флаг направления (`-Direction`):**
* **`--from-folder`** — привести БД к виду файлов из папки (миграция «папка → БД»).
* **`--from-db`** — сгенерировать обратную миграцию (привести структуру папки к виду текущей БД, «БД → папка»).

```powershell
# Обновление БД под локальные файлы (в -SourceDir указывается родительская папка)
.\diff.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" -Direction --from-folder -OutFile "C:\work\pg\migrate.sql" -SourceDir "C:\work\pg"

# Обратная миграция от БД к папке
.\diff.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" -Direction --from-db -OutFile "C:\work\pg\revert.sql" -SourceDir "C:\work\pg"
```

### Применение файла миграции (`migrate.ps1`)
Накатывает указанный SQL-файл `-MigrateFile` на целевую БД в **единой транзакции** (`--single-transaction`) с остановкой при первой ошибке и выводом выполняемых запросов в лог:

```powershell
.\migrate.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" -MigrateFile "C:\work\pg\migrate.sql"
```

---

## 5. Работа с данными таблиц

### Выгрузка данных по списку (`dump-data.ps1`)
Берёт список таблиц из файла `-TablesFile` (по умолчанию `tables.txt` в текущей директории; формат: `schema.table_name` по одному на строку, поддерживаются комментарии `#`) и выгружает данные в CSV-файлы (UTF-8 с заголовками) напрямую в папку `-TargetDir`:

```powershell
.\dump-data.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" -TargetDir "C:\work\pg\data" -TablesFile "C:\work\pg\tables.txt"
```

### Загрузка данных обратно (`restore-data.ps1`)
Автоматически находит все `.csv` файлы в папке `-SourceDir`, в единой транзакции отключает триггеры, очищает целевые таблицы, загружает данные и актуализирует счётчики последовательностей (`SERIAL` / `IDENTITY`):

```powershell
.\restore-data.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" -SourceDir "C:\work\pg\data"
```

*(Примечание: при загрузке данных в набор выгруженных таблиц должны входить все дочерние таблицы, ссылающиеся на очищаемые справочники по внешним ключам, иначе PostgreSQL заблокирует `TRUNCATE`).*

---

## 6. Запись логов выполнения в файл (опционально)

Для сохранения полного вывода любого скрипта в лог-файл в PowerShell используйте оператор `*>`:

```powershell
.\dump.ps1 -ServerName "host.docker.internal" -DatabaseName "AVON_231226" -UserName "postgres" -Password "pwd" *> dump.log
```

---

## Примечания

* Для работы `diff.ps1` пользователь PostgreSQL должен иметь права на создание и удаление баз данных (`CREATEDB`) и доступ к системной БД `postgres`.
* При редактировании внутренних файлов образа (`entrypoint.sh`, `*.py`) в Windows сохраняйте окончания строк в формате **Unix (`LF`)**.

---

## Полезные SQL-запросы

### Подсчёт точного количества строк во всех таблицах БД
Удобно для сверки объёма данных до и после выгрузки/загрузки (`dump-data.ps1` / `restore-data.ps1`), а также для быстрого формирования списка таблиц `tables.txt`:

```sql
SELECT 
    table_schema || '.' || table_name AS "tblName",
    ((xpath('/row/cnt/text()', xml_count))[1])::text::bigint AS row_count
FROM (
    SELECT 
        table_schema,
        table_name,
        query_to_xml(format('SELECT count(*) AS cnt FROM %I.%I', table_schema, table_name), false, true, '') AS xml_count
    FROM information_schema.tables
    WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
      AND table_type = 'BASE TABLE'
) t
ORDER BY row_count DESC;
```
