# RDBMS

Учебная реляционная СУБД на C++20 с собственным SQL-движком, страничным хранилищем, B+‑деревом и журналом WAL. Сервер обслуживает запросы по HTTP. Подключиться можно через CLI или графический клиент. [Документация проекта](https://db-topiteleninglmsabcerybalkaigayana.pages.dev/) · [Релизы](https://github.com/mironovnp/RDBMS/releases)

## Сборка и тестирование

Нужны CMake, компилятор с поддержкой C++20, OpenSSL и Python 3.9+ для проверки HTTP. В Ubuntu пакет разработки OpenSSL называется `libssl-dev`. В Windows можно установить `openssl:x64-windows` через vcpkg и передать его файл toolchain через `CMAKE_TOOLCHAIN_FILE`.

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --parallel 2 --target dbserver dbcli db_tests
ctest --test-dir build -C Release --output-on-failure --no-tests=error
```

## Проверка двух подключений

```bash
python3 tests/http_sessions.py build/dbserver
```

В Windows с генератором Visual Studio запустите `python tests/http_sessions.py build/Release/dbserver.exe`. Скрипт сам запускает сервер на loopback с временным каталогом данных и двумя тестовыми клиентами. Клиенты одновременно читают из одноимённых таблиц в разных базах.

```text
north_demo: north-item (20 consecutive reads)
south_demo: south-item (20 consecutive reads)
```

Этот сценарий проверяет сохранение контекста каждого подключения при одновременных запросах. Для интерактивного запуска поднимите `dbserver --host 127.0.0.1 --port 8080 --data-dir demo-data`, а в другом терминале запустите `dbcli --host 127.0.0.1 --port 8080`.

## Вклад в многопоточность и контекст подключений

Иван Немцов добавил пул потоков на HTTP-сервере, синхронизацию буфера страниц и передачу контекста выбранной базы между клиентом и сервером. [Изменения](https://github.com/mironovnp/RDBMS/commit/c5a2110)
