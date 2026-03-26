# ADR 0008: Аутентификация: project token и auth token

## Status

Accepted

## Context

Запросы к платформе делятся на два контура: (1) runtime — выдача флагов и приём событий от внешних сервисов от имени проекта; (2) управление — проекты, эксперименты, метрики, отчёты от имени пользователя. Идентификация в каждом контуре разная: проект vs пользователь.

## Decision

- **Runtime API** (`POST /runtime/requestFlags`, `POST /runtime/events`): аутентификация через **project token**. Токен выдаётся через `POST /projects/{projectId}/issueToken` и передаётся в заголовке `Authorization: Bearer <token>`. По токену определяется проект и доступ к его event types, экспериментам и флагам. Реализация: RuntimeAuthMiddleware, проверка project token (PASETO/JWT-like с ключом PROJECT_TOKEN_KEY).
- **Management API** (проекты, эксперименты, метрики, отчёты, IAM): аутентификация **пользователя** через IAM (логин/пароль, выдача auth token). Права проверяются через ProjectPermissionGuard по ролям в проекте (ADMIN, EXPERIMENTER, REVIEWER, VIEWER). См. [onetwo/experiments/domain/permissions.py](onetwo/experiments/domain/permissions.py).

Запросы к runtime предполагаются в закрытом контуре от доверенных сервисов; project token достаточен для идентификации проекта и не привязан к пользователю платформы.

## Consequences

- **Плюсы**: чёткое разделение контуров; один тип токена на runtime упрощает интеграцию; управление доступом по ролям в проекте.
- **Минусы**: два механизма аутентификации (project token vs user auth) нужно документировать и поддерживать.
- См. README, секция «Decision» и «D. Описание» (роли).
