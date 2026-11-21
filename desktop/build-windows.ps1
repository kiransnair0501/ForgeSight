param(
  [switch]$Clean
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$frontendRoot = Join-Path $repoRoot "frontend"
$backendRoot = Join-Path $repoRoot "backend"
$python = Join-Path $backendRoot ".venv\Scripts\python.exe"
$frontendDist = Join-Path $frontendRoot "dist"
$rapidOcrRoot = Join-Path $backendRoot ".venv\Lib\site-packages\rapidocr"
$outputRoot = Join-Path $repoRoot "artifacts\windows"

if (-not (Test-Path $python)) {
  throw "Backend environment not found. Create backend\.venv and install backend\requirements.txt first."
}

Push-Location $frontendRoot
try {
  $env:VITE_API_BASE_URL = ""
  npm.cmd run build
  if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
} finally {
  Remove-Item Env:VITE_API_BASE_URL -ErrorAction SilentlyContinue
  Pop-Location
}

if (-not (Test-Path (Join-Path $frontendDist "index.html"))) {
  throw "Frontend build did not produce frontend\dist\index.html."
}
foreach ($model in @("PP-OCRv6_det_small.onnx", "ch_ppocr_mobile_v2.0_cls_mobile.onnx", "PP-OCRv6_rec_small.onnx")) {
  if (-not (Test-Path (Join-Path $rapidOcrRoot "models\$model"))) {
    throw "Required default RapidOCR model is missing: $model"
  }
}

if ($Clean -and (Test-Path $outputRoot)) {
  $resolvedOutput = (Resolve-Path $outputRoot).Path
  $resolvedArtifacts = (Resolve-Path (Join-Path $repoRoot "artifacts")).Path
  if (-not $resolvedOutput.StartsWith($resolvedArtifacts, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to clean a build path outside the project artifacts directory."
  }
  Remove-Item -LiteralPath $resolvedOutput -Recurse -Force
}

& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
  & $python -m pip install "pyinstaller==6.13.0"
  if ($LASTEXITCODE -ne 0) { throw "Could not install PyInstaller into backend\.venv." }
}

New-Item -ItemType Directory -Force -Path $outputRoot | Out-Null
Push-Location $backendRoot
try {
  $arguments = @(
    "-m", "PyInstaller", "--clean", "--noconfirm", "--onedir", "--console",
    "--name", "ForgeSight",
    "--distpath", $outputRoot,
    "--workpath", (Join-Path $repoRoot "artifacts\pyinstaller-work"),
    "--specpath", (Join-Path $repoRoot "artifacts\pyinstaller-spec"),
    "--add-data", "$frontendDist;frontend_dist",
    "--add-data", "$(Join-Path $rapidOcrRoot 'config.yaml');rapidocr",
    "--add-data", "$(Join-Path $rapidOcrRoot 'default_models.yaml');rapidocr",
    "--add-data", "$(Join-Path $rapidOcrRoot 'models\PP-OCRv6_det_small.onnx');rapidocr\models",
    "--add-data", "$(Join-Path $rapidOcrRoot 'models\ch_ppocr_mobile_v2.0_cls_mobile.onnx');rapidocr\models",
    "--add-data", "$(Join-Path $rapidOcrRoot 'models\PP-OCRv6_rec_small.onnx');rapidocr\models",
    "--hidden-import", "rapidocr.inference_engine.onnxruntime.main",
    "--hidden-import", "rapidocr.inference_engine.onnxruntime.provider_config",
    "--hidden-import", "app.main",
    "desktop_launcher.py"
  )
  & $python @arguments
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
} finally {
  Pop-Location
}

Write-Host "Build complete: $(Join-Path $outputRoot 'ForgeSight\ForgeSight.exe')"
