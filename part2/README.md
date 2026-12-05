# Lab Queue Service – Cloud Computing HW2
# Mohammad Alinejad - 40123056

## Overview
A Python-based HTTP queue service deployed using Docker and Docker Compose.

## Requirements
- Docker
- Docker Compose
- Python 3.12 (for local testing)
- Python virtual environment (for development tests)

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/join` | Add a name to the queue and receive a ticket |
| POST | `/next` | Remove and return the next name |

### Example: Join
```bash
curl -X POST http://localhost:8000/join \
  -H "Content-Type: application/json" \
  -d '{"name":"Ali"}'
```

### Example: Next
```bash
curl -X POST http://localhost:8000/next
```

## Running with Docker Compose

Create a `.env` file based on `.env.example`, then run:

```bash
docker compose up --build -d
```

To run three application replicas:

```bash
docker compose up --build -d --scale app=3
```

Nginx acts as the reverse proxy and exposes the service on the configured host port.

## Persistent Storage

The named Docker volume `queue-data` is mounted at `/data` in all application replicas.

Queue data survives application container recreation.

## Concurrency and File Locking

Concurrent queue operations are protected using `fcntl.flock`.

The `take()` operation writes the remaining queue to a temporary file and uses `os.replace()` for atomic replacement.

## Running Tests

Activate the virtual environment and run:

```bash
python3 -m pytest -q
```

## Concurrent Join Test

```bash
python3 tools/concurrent_join.py \
  --url http://localhost:8000 \
  --count 200 \
  --workers 200 \
  --drain
```

## Configuration

- `APP_PORT`: Host port exposed by Nginx.
- `PORT`: Application container port.
- `DATA_DIR`: Queue data directory inside the container.

## PostgreSQL Bonus

The project supports PostgreSQL as an alternative queue backend.

### Architecture
- PostgreSQL 16 for persistent queue storage.
- Psycopg 3 as the database driver.
- Connection pooling with a maximum of 20 connections per application replica.
- Persistent Docker volume: `queue-postgres-data`.
- Three application replicas behind Nginx.

### Running PostgreSQL

Configure database credentials in `.env` using `.env.example`.

Run:

```bash
docker compose -f compose.yaml -f compose.postgres.yaml up --build -d --scale app=3


```

### Transaction Safety
- Queue operations use database transactions.
- `SELECT ... FOR UPDATE` serializes concurrent queue modifications.
- PostgreSQL identity columns generate unique IDs.

### Persistence
PostgreSQL data survives container restarts through the named Docker volume.

### Concurrent Testing

Run:

```bash
python3 tools/concurrent_join.py --url http://localhost:8000 --count 200 --workers 200 --drain
```

Results:
- 200 successful requests.
- Zero duplicate tickets.
- Zero missing tickets.
- All 200 entries retrieved successfully.
- Queue empty after testing.
- Final result: `passed: true`.
