#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

echo "Checking Python syntax"
python3 -c 'import ast, pathlib; ast.parse(pathlib.Path("app.py").read_text(encoding="utf-8")); print("PASS app.py")'

echo "Checking Compose syntax"
docker compose config --quiet
echo "PASS compose.yaml"

echo "Checking container state"
docker compose ps

echo "Checking health endpoint"
curl --fail --silent --show-error http://127.0.0.1:8081/health

echo "Checking main page HTTP status"
status="$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8081/)"
test "$status" = "200"
echo "PASS HTTP $status"
