# 开发入口（Windows）。等价于 Makefile，避免依赖 make。
# 用法：.\scripts\dev.ps1 setup | test | seed | run | clean
param(
    [Parameter(Position = 0)]
    [ValidateSet("setup", "test", "seed", "run", "clean")]
    [string]$Task = "test"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"

function Invoke-Python {
    param([string[]]$Args)
    if (-not (Test-Path $py)) {
        throw "未找到 .venv，请先运行：.\scripts\dev.ps1 setup"
    }
    & $py @Args
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

switch ($Task) {
    "setup" {
        python -m venv .venv
        Invoke-Python @("-m", "pip", "install", "-U", "pip")
        Invoke-Python @("-m", "pip", "install", "-e", ".[dev]")
        Write-Host "环境就绪。运行 .\scripts\dev.ps1 test 验证。" -ForegroundColor Green
    }
    "test" { Invoke-Python @("-m", "pytest", "-q") }
    "seed" { Invoke-Python @("scripts/build_seed.py") }
    "run"  { Invoke-Python @("-m", "uvicorn", "hrd.serving.api:app", "--reload") }
    "clean" {
        Remove-Item -Recurse -Force .venv, .pytest_cache -ErrorAction SilentlyContinue
        Get-ChildItem -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
        Write-Host "已清理。" -ForegroundColor Green
    }
}
