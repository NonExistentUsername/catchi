.PHONY: run migrate migrate-docker test

migrate:
	poetry run python scripts/migrate_telegram_id_to_profile_id.py
	poetry run python scripts/migrate_profile_cat_to_house.py
	poetry run python scripts/migrate_backfill_house_capacity.py

# Runs the migration inside the docker-compose stack against the shared
# `app_data` named volume. Uses a one-off container that does NOT depend on
# the bot/webapp/engine being up — those stay stopped during the migration
# so nothing else writes to the data files concurrently.
#
# Requires a rebuild after Dockerfile changes:
#     docker compose build
migrate-docker:
	docker compose run --rm --no-deps bot \
		python scripts/migrate_telegram_id_to_profile_id.py
	docker compose run --rm --no-deps bot \
		python scripts/migrate_profile_cat_to_house.py
	docker compose run --rm --no-deps bot \
		python scripts/migrate_backfill_house_capacity.py

test:
	poetry run pytest
