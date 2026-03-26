# ADR 0010: Единое приложение Litestar + Dishka по модулям

## Status

Accepted

## Context

Требуется один backend с чётким разделением ответственности: runtime (флаги, события), эксперименты (проекты, эксперименты, ревью, отчёты), аналитика (метрики, запросы к событиям), IAM, уведомления, автопилот. Нужна тестируемость без поднятия всей инфраструктуры (подмена хранилищ и кэшей).

## Decision

- **Один процесс приложения** на базе **Litestar**. Маршруты сгруппированы по логическим модулям: Runtime (requestFlags, events), Experiments (projects, experiments, reviews, reports, guards), Analytics (metrics, query), IAM (auth, profile), Notify (внутреннее использование), Autopilot (runIteration).
- **Dependency Injection** через **Dishka**: один AsyncContainer, провайдеры по модулям (SharedProvider, ExperimentsProvider, RuntimeProvider, AnalyticsProvider, IAMProvider, NotifyProvider, AutopilotProvider). Контроллеры получают зависимости через `FromDishka[...]`.
- **Порты (protocols)** для ключевых зависимостей: ProjectCache, EventReader, EventWriter, DecisionTokenizer и др. Реализации: production (Redis, ClickHouse, PASETO) и тестовые (RepoProjectCache, MemoryEventReader и т.д.). Выбор реализации через конфигурацию/провайдеры (например, TestExperimentsProvider, TestRuntimeProvider при тестах).

Реализация: [onetwo/app.py](onetwo/app.py) — сборка контейнера, CONTROLLERS, setup_dishka; модули onetwo/runtime, onetwo/experiments, onetwo/analytics, onetwo/iam, onetwo/notify, onetwo/autopilot. Соглашения по коду: [media/CODESTYLE.md](media/CODESTYLE.md) (протоколы, импорты из .public).

## Consequences

- **Плюсы**: единая точка входа, понятная структура по модулям; подмена реализаций в тестах без инфраструктуры; согласованный стиль (Dishka, порядок DI, протоколы).
- **Минусы**: монолит в одном процессе — масштабирование только горизонтальное (несколько реплик backend).
- См. README, секция «E. Архитектура», C4 L2/L3; [media/CODESTYLE.md](media/CODESTYLE.md).
