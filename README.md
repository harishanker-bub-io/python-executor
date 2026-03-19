# python-executor

Small local sandbox service for executing short Python “tool blocks”.

## API

- `GET /health` → `{ "status": "ok" }`
- `POST /execute`
  - Request:
    - `code` (string): Python code that defines `entrypoint(args)` or `async def entrypoint(args)`
    - `args` (any JSON): passed to `entrypoint(args)`
    - `timeoutMs` (optional int): hard timeout in milliseconds
  - Response:
    - `{ ok, result, stdout, stderr, error }`

## Run

From this folder:

```bash
docker compose up --build
```

## Example

```bash
curl -s http://localhost:8080/execute \
  -H 'content-type: application/json' \
  -d '{
    "code": "def entrypoint(args):\n    print(\"hi\")\n    return {\"sum\": args[\"a\"] + args[\"b\"]}\n",
    "args": {"a": 2, "b": 3},
    "timeoutMs": 2000
  }' | jq
```

