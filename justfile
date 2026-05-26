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

# Start n8n and postgres
up *args:
    docker compose up -d {{args}}

# Stop services
down *args:
    docker compose down {{args}}

# Show service logs
logs *args:
    docker compose logs -f {{args}}

# Restart n8n
restart:
    docker compose restart n8n

# Show service status
ps:
    docker compose ps

# Run Gmail MCP server (stdio transport for Claude Code)
gmail-mcp:
    uv run gmail-mcp

# Authenticate Gmail MCP (first-time OAuth setup)
gmail-auth:
    uv run python -c "from ai_admin.gmail_mcp.auth import get_credentials; get_credentials()"

# --- Invoice processing ---

# list all vendor invoice directories
invoice-vendors:
    @ls -1 invoices/ | grep -v .gitkeep
