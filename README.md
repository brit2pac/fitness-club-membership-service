# Fitness Club Membership Service

REST API для управления абонементами фитнес-клуба. Проект объединяет планы, жизненный цикл подписок, платежи и уведомления в одном Django-приложении.

![Архитектура Fitness Club Membership Service](fitness-club-docs/architecture.svg)

## Что умеет проект

- Создавать и фильтровать тарифные планы BASIC, STANDARD и PREMIUM.
- Покупать абонемент и просматривать сведения о нём и связанных платежах.
- Замораживать, возобновлять и отменять абонементы, повышать тариф.
- Создавать Stripe Checkout для платежей при наличии тестового ключа.
- Запускать ежедневные фоновые задачи через Celery и Redis.
- Отправлять сообщения администраторам клуба через Telegram-бота.
- Регистрировать пользователей по email, выдавать JWT (заголовок `Authorize`), менять и восстанавливать пароль.
- Разграничивать доступ: обычный пользователь работает только со своими абонементами, администратор видит все. Есть Django Admin на `/admin/`.

## Технологии

| Область | Инструменты |
| --- | --- |
| API | Python, Django, Django REST Framework |
| Документация API | drf-spectacular, OpenAPI, Swagger UI |
| База данных | PostgreSQL, SQLite для локального запуска |
| Фоновые задачи | Celery, Redis |
| Платежи и сообщения | Stripe Checkout, Telegram Bot API |
| Запуск | Docker Compose |

## Запуск локально

Нужен Python 3.12 или новее.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements-dev.txt
export DJANGO_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')"
export DJANGO_DEBUG=1
python3 manage.py migrate
python3 manage.py createsuperuser
python3 manage.py runserver
```

`DJANGO_SECRET_KEY` обязателен: без него проект не запустится. `DJANGO_DEBUG` по умолчанию выключен, для локальной разработки (в том числе чтобы работали стили Django Admin) включите его значением `1`. Переменные нужно задавать в каждом новом терминале. Администратор создаётся командой `createsuperuser` и входит по email и паролю в `/admin/`. Если осталась база `db.sqlite3` от версии без `users`, удалите её перед `migrate`.

### Переменные окружения

| Переменная | Значение по умолчанию | Назначение |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | нет, обязательна | Секретный ключ Django и подпись JWT |
| `DJANGO_DEBUG` | `0` | `1` включает режим отладки |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Разрешённые хосты через запятую |
| `POSTGRES_HOST`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT` | не заданы, используется SQLite | Подключение к PostgreSQL |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Брокер Celery |
| `STRIPE_SECRET_KEY`, `PUBLIC_BASE_URL` | пусто, `http://127.0.0.1:8000` | Stripe Checkout и адрес возврата |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | пусто | Уведомления в Telegram |
| `DJANGO_EMAIL_BACKEND`, `DEFAULT_FROM_EMAIL` | консольный бэкенд, `club@example.test` | Отправка писем для сброса пароля (в консольном режиме письмо печатается в терминале сервера) |

Открой документацию API на [http://127.0.0.1:8000/docs/](http://127.0.0.1:8000/docs/). OpenAPI-схема доступна на [http://127.0.0.1:8000/schema/](http://127.0.0.1:8000/schema/).

Без `POSTGRES_HOST` используется SQLite. Для Celery нужны запущенный Redis и отдельные процессы worker и beat.

```bash
celery -A club.celery:app worker --loglevel=INFO
celery -A club.celery:app beat --loglevel=INFO
```

## Запуск через Docker Compose

```bash
cp .env.sample .env
docker compose up --build
```

Swagger будет доступен на [http://localhost:8000/docs/](http://localhost:8000/docs/). Для Stripe используй только тестовый секретный ключ. Значение `PUBLIC_BASE_URL` должно соответствовать адресу, по которому клиент откроет страницы успешной или отменённой оплаты. Токен бота и идентификатор Telegram-чата указываются только в локальном `.env`.

## Аутентификация

1. `POST /users/` с `{"email": "user@example.test", "password": "..."}` регистрирует пользователя. Email хранится в нижнем регистре и уникален без учёта регистра.
2. `POST /users/token/` с теми же данными возвращает `access` и `refresh`.
3. Токен передаётся в заголовке **`Authorize: Bearer <access>`** (не `Authorization`). В Swagger нажмите Authorize и введите `Bearer <access>`.
4. `POST /users/token/refresh/` с `{"refresh": "..."}` возвращает новый `access`.

Пароль меняется только запросом `POST /users/me/password/` с `old_password` и `new_password`. Через `PATCH /users/me/` пароль изменить нельзя.

Права доступа: без токена API отвечает 401 (кроме регистрации, получения токена, сброса пароля и страниц `/payments/success/` и `/payments/cancel/`). Обычный пользователь видит и меняет только свои абонементы, чужие для него дают 404. Фильтр `member_id` в списке абонементов работает только у администратора. Планы читают все вошедшие пользователи, изменяют только администраторы. Ручное продление доступно только администратору.

## Основные маршруты API

| Маршрут | Назначение |
| --- | --- |
| `POST /users/` | Регистрация |
| `POST /users/token/` | Получение JWT |
| `POST /users/token/refresh/` | Обновление access-токена |
| `GET, PUT, PATCH /users/me/` | Свой профиль (email, имя) |
| `POST /users/me/password/` | Смена пароля с проверкой старого |
| `POST /users/password-reset/` | Запрос письма для сброса пароля |
| `POST /users/password-reset/confirm/` | Новый пароль по `uid` и `token` из письма |
| `GET /plans/?tier=BASIC` | Список планов с фильтром по уровню |
| `POST /plans/` | Создание плана |
| `GET /plans/{id}/` | Информация о плане |
| `PATCH /plans/{id}/` | Изменение плана |
| `DELETE /plans/{id}/` | Удаление плана |
| `GET /memberships/` | Список абонементов с фильтрами |
| `POST /memberships/` | Покупка абонемента |
| `GET /memberships/{id}/` | Детали абонемента и платежей |
| `POST /memberships/{id}/freeze/?from=YYYY-MM-DD&to=YYYY-MM-DD` | Заморозка |
| `POST /memberships/{id}/resume/` | Возобновление |
| `POST /memberships/{id}/cancel/` | Отмена и выключение автопродления |
| `POST /memberships/{id}/upgrade/?plan_id=ID` | Повышение плана |
| `POST /memberships/{id}/extend/?days=N` | Ручное продление на 1–365 дней |
| `GET /payments/success/?session_id=...` | Проверка результата Checkout |
| `GET /payments/cancel/` | Информация после отмены Checkout |

Пример запроса на покупку:

```json
{
  "plan_id": 1,
  "auto_renew": false
}
```

Поле `member_id` нужно только администратору, чтобы оформить абонемент другому участнику. Обычный пользователь оформляет абонемент себе.

Списки (`/plans/`, `/memberships/`) разбиты на страницы по 50 записей: ответ содержит `count`, `next`, `previous` и `results`, следующая страница запрашивается параметром `?page=2`.

Коды ошибок: удаление плана, на который есть абонементы, возвращает 409; сбой Stripe при покупке или повышении плана возвращает 502, а изменения откатываются (абонемент не создаётся, прежний план восстанавливается), так что запрос можно повторить.

Заморозка допускается один раз и максимум на 30 дней. Доплата при повышении рассчитывается по оставшимся дням абонемента.

## Скриншоты

В эту версию README добавлена схема архитектуры. Реальные скриншоты экранов проекта пока не приложены. Добавь снимки работающего API в `fitness-club-docs/screenshots/` и вставь их сюда в Markdown, когда они будут готовы. Не используй тестовые пароли, токены, платёжные данные или персональные данные на снимках.

## Проверки проекта

```bash
python manage.py check
python manage.py makemigrations --check
pytest
ruff check .
ruff format --check .
```

Перед этими командами задайте `DJANGO_SECRET_KEY` (см. запуск). `pytest` использует `club/test_settings.py` с тестовым ключом и задавать переменные не требует.

Для Stripe и Telegram тесты используют подмены. Реальную доставку уведомлений и оплату нужно отдельно проверить с тестовыми данными.

## Структура

```text
club/          настройки Django, URL и Celery
plans/         планы членства и API
memberships/   модель и жизненный цикл абонемента
payments/      платежи и Stripe Checkout
notifications/ отправка сообщений и фоновые задачи
users/         модуль пользователей проекта
tests/         автоматические проверки
```

## Следующие шаги для команды

Регламент предусматривает доску задач, отдельные ветки и PR, проверки перед слиянием и два одобрения команды. Эти пункты выполняются в общем GitHub-репозитории группы.
