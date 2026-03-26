lint:
	ruff format
	ruff check --fix
	ty check
	python3 scripts/codestyle_checker.py

sync:
	uv lock
	uv export --no-hashes --no-dev > requirements/prod.txt
	uv export --no-hashes --only-dev > requirements/dev.txt

up:
	docker compose up -d --build --remove-orphans

down:
	docker compose down

test:
	pytest -n 4

test-real:
	pytest --with-environment

test-cov:
	pytest --cov=onetwo -n 4
	pytest --cov=onetwo --cov-append --with-environment

playbooks:
	uv run python -m playbooks

.PHONY: lint sync up down test test-real test-cov playbooks
