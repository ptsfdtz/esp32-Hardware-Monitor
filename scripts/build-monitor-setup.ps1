$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$DistDir = Join-Path $Root "dist"
$CargoTargetDir = if ([string]::IsNullOrWhiteSpace($env:CARGO_TARGET_DIR)) {
  Join-Path $Root "target"
} else {
  $env:CARGO_TARGET_DIR
}
$Exe = Join-Path $CargoTargetDir "release\ESP32HardwareMonitor.exe"
$OutExe = Join-Path $DistDir "ESP32HardwareMonitor.exe"
$OutZip = Join-Path $DistDir "ESP32HardwareMonitor-windows-x64.zip"

& (Join-Path $PSScriptRoot "prepare-libre-hardware-monitor.ps1")
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}

& (Join-Path $PSScriptRoot "build-temperature-probe.ps1")
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}

Push-Location $Root
try {
  cargo build --release --locked
  if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
  }
}
finally {
  Pop-Location
}

New-Item -ItemType Directory -Force $DistDir | Out-Null
Copy-Item -Force $Exe $OutExe

$zipStream = [System.IO.MemoryStream]::new()
try {
  $archive = [System.IO.Compression.ZipArchive]::new(
    $zipStream,
    [System.IO.Compression.ZipArchiveMode]::Create,
    $true
  )
  try {
    $files = [ordered]@{
      "ESP32HardwareMonitor.exe" = $OutExe
      "README.md" = Join-Path $Root "README.md"
      "AI-MONITOR.md" = Join-Path $Root "AI-MONITOR.md"
      "scripts/enable-ai.ps1" = Join-Path $PSScriptRoot "enable-ai.ps1"
      "scripts/ai_monitor.py" = Join-Path $PSScriptRoot "ai_monitor.py"
    }
    foreach ($file in $files.GetEnumerator()) {
      [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
        $archive, $file.Value, $file.Key, [System.IO.Compression.CompressionLevel]::Optimal
      ) | Out-Null
    }
  }
  finally {
    $archive.Dispose()
  }
  $zipBytes = $zipStream.ToArray()
}
finally {
  $zipStream.Dispose()
}

[System.IO.File]::WriteAllBytes($OutZip, $zipBytes)

Write-Host "Built $OutExe"
Write-Host "Built $OutZip"
