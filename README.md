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

Заморозка допускается один раз и максимум на 30 дней. Доплата при повышении рассчитывается по оставшимся дням абонемента.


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
