# ADR 0011: Сеть и масштабирование: Docker Compose + Swarm

## Status

Accepted

## Context

Требование ТЗ: во время эксплуатации решение не должно иметь доступа в интернет. Нужна возможность горизонтально масштабировать backend при росте нагрузки без масштабирования stateful-сервисов (PostgreSQL, ClickHouse, Redis).

## Decision

- **Сеть**: в docker-compose используется изолированная сеть `isolated` (internal). Контейнеры приложения (postgres, clickhouse, redis, backend, nginx, mailpit, mattermost) не имеют исходящего доступа к хосту/интернету. **Firewall** — отдельный контейнер (alpine/socat), подключён к `isolated` и `public`; пробрасывает порты (5432, 6379, 8123, 9000, 1025) только **от хоста к контейнерам**. Таким образом доступ извне возможен через firewall, обратный доступ контейнеров наружу — нет.
- **Масштабирование**: для production предусмотрен **Docker Swarm** через override `docker-compose.swarm.yml`. Backend запускается в нескольких репликах (по умолчанию 3); endpoint_mode: vip — встроенный балансировщик Swarm. Postgres, ClickHouse, Redis, Nginx в Swarm заданы с replicas: 1 (stateful и edge не масштабируются в этом конфиге). Образ backend для production рекомендуется собирать и указывать через image (registry), а не build.

Команды: `docker swarm init`, `docker stack deploy -c docker-compose.yml -c docker-compose.swarm.yml onetwo`, `docker service scale onetwo_backend=5` для изменения числа реплик backend.

## Consequences

- **Плюсы**: выполнение требования по отсутствию доступа в интернет; горизонтальное масштабирование backend без изменения stateful-сервисов; rolling update и rollback для backend.
- **Минусы**: один экземпляр БД и Redis — единые точки отказа и ограничение по их производительности.
- См. README, секция «Запуск» (firewall) и «Docker Swarm и масштабирование backend»; [docker-compose.yml](docker-compose.yml), [docker-compose.swarm.yml](docker-compose.swarm.yml).
