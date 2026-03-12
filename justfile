# Run all checks
check: lint typecheck test

# Run tests
test *args:
    uv run pytest {{args}}

# Run linter
lint:
    uv run ruff check src tests

# Run formatter check
fmt-check:
    uv run ruff format --check src tests

# Format code
fmt:
    uv run ruff format src tests

# Run type checker
typecheck:
    uv run pyright src tests

# Fix lint issues
fix:
    uv run ruff check --fix src tests

# Sync dependencies
sync:
    uv sync

# Run the app
run *args:
    uv run ai-admin {{args}}
