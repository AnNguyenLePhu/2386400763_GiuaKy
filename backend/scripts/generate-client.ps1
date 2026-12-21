# Sinh lai client TypeScript cho web giang vien tu OpenAPI (Windows PowerShell)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location "$root\api"
$env:FASTAPI_ENV = 'development'
..\.venv\Scripts\python.exe -c "import app.main, json; print(json.dumps(app.main.app.openapi()))" | Out-File -Encoding utf8NoBOM "$root\web\openapi.json"
Pop-Location
Push-Location "$root\web"
npm run generate-client
Pop-Location
