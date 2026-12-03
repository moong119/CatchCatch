# CatchCatch 로컬 실행 (Windows PowerShell)
# 사용법: 저장소 폴더에서  .\run_local.ps1
#   - 처음 한 번은 가상환경 생성과 패키지 설치를 자동으로 한다.
#   - http://localhost:8000 에서 그림판 화면과 API가 함께 열린다.
#   - 계정은 local_data\users.json 에 저장되어 서버를 다시 켜도 남는다.

param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# 1) 가상환경
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "가상환경(.venv)을 만드는 중..." -ForegroundColor Cyan
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "가상환경을 만들지 못했습니다. python이 설치돼 있는지 확인하세요." }
}
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

# 2) 패키지 설치 (requirements 파일이 바뀌었을 때만 다시 설치)
$stamp = ".venv\.requirements-hash"
$reqHash = (Get-FileHash "app\requirements.txt").Hash + (Get-FileHash "app\requirements-dev.txt").Hash
$installedHash = if (Test-Path $stamp) { (Get-Content $stamp -Raw).Trim() } else { "" }

if ($installedHash -ne $reqHash) {
    Write-Host "패키지를 설치하는 중... (처음 한 번은 몇 분 걸릴 수 있음)" -ForegroundColor Cyan
    & $py -m pip install --disable-pip-version-check -q -r "app\requirements-dev.txt"
    if ($LASTEXITCODE -ne 0) { throw "패키지 설치에 실패했습니다." }
    Set-Content -Path $stamp -Value $reqHash
}

# 3) 로컬 데이터 폴더와 JWT 서명 키 (처음 한 번 무작위로 만들고 계속 사용)
New-Item -ItemType Directory -Force "local_data" | Out-Null
$secretFile = "local_data\jwt-secret.txt"
if (-not (Test-Path $secretFile)) {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    Set-Content -Path $secretFile -Value ([Convert]::ToBase64String($bytes))
}

# 4) 환경 변수
$env:STORAGE_BACKEND = "file"
$env:LOCAL_DATA_DIR = "local_data"
$env:SERVE_WEB = "1"
$env:JWT_SECRET = (Get-Content $secretFile -Raw).Trim()
$env:ALLOWED_ORIGINS = "http://localhost:$Port,http://127.0.0.1:$Port"

# 5) Gemini API 키 (local_data\gemini-api-key.txt 에 키 한 줄만 넣어 두면 된다)
#    키 없이 흐름만 보고 싶으면 실행 전에  $env:AI_PROVIDER = "fake"
$keyFile = "local_data\gemini-api-key.txt"
if (-not $env:GEMINI_API_KEY -and (Test-Path $keyFile)) {
    $keyText = Get-Content $keyFile -Raw
    if ($keyText) { $env:GEMINI_API_KEY = $keyText.Trim() }
}
if (-not $env:AI_PROVIDER) { $env:AI_PROVIDER = "gemini" }
if (-not $env:AI_TIMEOUT_SECONDS) { $env:AI_TIMEOUT_SECONDS = "20" }

if ($env:AI_PROVIDER -eq "gemini" -and -not $env:GEMINI_API_KEY) {
    Write-Host ""
    Write-Host "  [주의] Gemini API 키가 없습니다. 채점(제출)하면 '키가 설정되지 않았다'는 오류가 납니다." -ForegroundColor Yellow
    Write-Host "         $keyFile 파일을 만들고 키 한 줄만 넣은 뒤 다시 실행하세요." -ForegroundColor Yellow
}

# 6) 실행 (서버가 뜰 시간을 조금 준 뒤 브라우저를 연다)
Write-Host ""
Write-Host "  CatchCatch  ->  http://localhost:$Port" -ForegroundColor Green
Write-Host "  API 문서    ->  http://localhost:$Port/docs"
Write-Host "  AI          ->  $($env:AI_PROVIDER) $(if ($env:GEMINI_MODEL) { $env:GEMINI_MODEL } else { '(기본 모델)' })"
Write-Host "  종료        ->  Ctrl + C"
Write-Host "  ※ 이 창 안을 마우스로 클릭하면 서버가 멈춥니다. 멈추면 Esc를 누르세요."
Write-Host ""

Start-Job -ScriptBlock { param($url) Start-Sleep -Seconds 3; Start-Process $url } -ArgumentList "http://localhost:$Port" | Out-Null

& $py -m uvicorn app.main:app --reload --reload-dir app --port $Port
