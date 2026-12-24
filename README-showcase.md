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
python3 manage.py migrate
python3 manage.py runserver
```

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

## Основные маршруты API

| Маршрут | Назначение |
| --- | --- |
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
| `GET /payments/success/?session_id=...` | Проверка результата Checkout |
| `GET /payments/cancel/` | Информация после отмены Checkout |

Пример запроса на покупку:

```json
{
  "member_id": 1,
  "plan_id": 1,
  "auto_renew": false
}
```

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
