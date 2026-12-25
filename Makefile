# Shortcuts for the commands in README.md. Run them from the repo root, for example: make seed
# Plain "make" only prints this list. It changes nothing.

BACKEND = uv run --directory apps/backend

.PHONY: help migrate current seed run check web check-web

help:
	@echo make migrate   create or update the tables in the DATABASE_URL database
	@echo make current   show which migration that database is on
	@echo make seed      load the Restaurants and Dishes, overwriting existing ones
	@echo make run       start the app on this computer
	@echo make check     format, lint and test the backend
	@echo make web       start the website on this computer
	@echo make check-web lint, test and build the website

migrate:
	$(BACKEND) alembic upgrade head

current:
	$(BACKEND) alembic current

seed:
	$(BACKEND) python -m scripts.seed

run:
	$(BACKEND) uvicorn app.main:app --reload

check:
	$(BACKEND) ruff format .
	$(BACKEND) ruff check .
	$(BACKEND) pytest

# --prefix runs npm in that folder.
web:
	npm --prefix apps/web run dev

check-web:
	npm --prefix apps/web run lint
	npm --prefix apps/web test
	npm --prefix apps/web run build
