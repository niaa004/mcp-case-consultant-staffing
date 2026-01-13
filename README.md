# MCP Case - Consultant Staffing (FastAPI + Docker Compose)

Two microservices in separate Docker containers:

- **consultant_api**: exposes `GET /konsulenter` with a hardcoded list of consultants
- **llm_tool_api**: exposes `GET /tilgjengelige-konsulenter/sammendrag` used as a “tool API” that an AI assistant can call

## Availability rule

- `tilgjengelighet = 100 - belastning_prosent` (clamped to 0–100)

## Run

```bash
docker compose up --build
```

## Stop
```bash
docker compose down
```

### Ports (host)

- consultant_api: http://localhost:8001
- llm_tool_api: http://localhost:8002

### Internal Docker network (service-to-service)

`llm_tool_api` fetches data from `consultant_api` over the Docker network, e.g.:

- `CONSULTANT_API_BASE_URL=http://consultant_api:8000`

> Note: It is common that the API listens on one port **inside** the container (e.g. `8000`) while being mapped to another port on the **host** (e.g. `8001`).

## Test

### Health

```bash
curl "http://localhost:8001/health"
curl "http://localhost:8002/health"
```

### List all consultants

```bash
curl "http://localhost:8001/konsulenter"
```

### Summary

#### Spec parameter name (URL-encoded)

```bash
curl "http://localhost:8002/tilgjengelige-konsulenter/sammendrag?min_tilgjengelighet_prosent=50&p%C3%A5krevd_ferdighet=python"
```

#### ASCII-friendly alias

```bash
curl "http://localhost:8002/tilgjengelige-konsulenter/sammendrag?min_tilgjengelighet_prosent=50&paakrevd_ferdighet=python"
```

## Notes / design choices

- The summary is generated deterministically (no LLM required) for predictability, low cost, and testability.
- Upstream connectivity/JSON issues return `502 Bad Gateway` with a clear error message.
- Supports both `påkrevd_ferdighet` and `paakrevd_ferdighet` to avoid URL-encoding pitfalls in clients.

## Env (optional)

This project can optionally generate the summary via OpenRouter.
Create a `.env` file next to `docker-compose.yml`:

USE_LLM_SUMMARY=false
OPENROUTER_API_KEY=sk-or-v1-REPLACE_ME
OPENROUTER_MODEL=openai/gpt-4o-mini

## What I’d do next
- Add a couple of small pytest tests for filtering logic + error handling
- Add structured logging and request IDs for easier debugging in production
- Consider caching consultant responses briefly if traffic grows
- Document the API usage and point to the built-in OpenAPI/Swagger UI at `/docs` (e.g. http://localhost:8001/docs and http://localhost:8002/docs)