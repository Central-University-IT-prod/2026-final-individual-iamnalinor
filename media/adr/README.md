# Architecture Decision Records (ADR)

Краткий индекс архитектурных решений платформы OneTwo.

| # | ADR | Описание |
|---|-----|----------|
| 0001 | [Stateless runtime и кэш проектов](0001-stateless-runtime-cache.md) | Запрос флагов без обращения к БД: данные из Redis (ProjectCache), алгоритм на MurmurHash3; детерминированность и идемпотентность. |
| 0002 | [PASETO для decision token](0002-paseto-decision-token.md) | Решение кодируется в токен (pyseto v4 local), передаётся клиенту и возвращается с событиями — без серверного state. |
| 0003 | [Разделение ExperimentOptions и остальных настроек](0003-experiment-options-vs-settings.md) | Options редактируются только в DRAFT с логированием; метрики, автопилот, уведомления и traffic_share можно менять после запуска. |
| 0004 | [Ревью отдельно от статуса эксперимента](0004-review-decoupled-from-status.md) | Ревью не переводит статус автоматически; переход в RUNNING — явное действие (по аналогии с GitLab). |
| 0005 | [ClickHouse: одна таблица на тип событий](0005-clickhouse-one-table-per-event-type.md) | Для каждого event type создаётся своя таблица для эффективной записи и чтения под метрики. |
| 0006 | [Дедупликация событий в Redis (7 дней)](0006-event-deduplication-redis.md) | При записи батча дедупликация по event_id в окне 7 дней через Redis; дубли принимаются, но не пишутся в БД. |
| 0007 | [Метрики: Python-подобные выражения → SQL](0007-metric-expressions-to-sql.md) | Выражения парсятся через ast.parse, компилируются в SQL для ClickHouse; count/mean/sum/pNN и subset-функции. |
| 0008 | [Аутентификация: project token и auth token](0008-auth-project-token-vs-auth-token.md) | Runtime API — Bearer = project token; управление проектами и экспериментами — пользовательская аутентификация (IAM). |
| 0009 | [Автопилот и guardrails в одном механизме](0009-autopilot-and-guardrails-unified.md) | Один набор правил: query + период + приоритет + действие; guardrails — правила с негативными действиями и высоким приоритетом. |
| 0010 | [Единое приложение Litestar + Dishka по модулям](0010-litestar-dishka-modules.md) | Один backend с модулями runtime, experiments, analytics, iam, notify, autopilot; DI через Dishka, порты и in-memory реализации. |
| 0011 | [Сеть и масштабирование: Docker Compose + Swarm](0011-docker-compose-swarm.md) | Изолированная сеть, firewall как однонаправленный прокси; Swarm — масштабирование только backend, stateful в одной реплике. |
| 0012 | [Тесты: лёгкий и тяжёлый режим](0012-tests-light-heavy-mode.md) | Лёгкий: in-memory без инфраструктуры; тяжёлый: полный docker-compose; playbooks — E2E сценарии. |
