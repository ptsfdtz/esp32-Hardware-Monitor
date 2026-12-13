param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[a-zA-Z0-9:_-]{4,80}$')]
    [string]$UsbSerial,
    [switch]$ClaudeCode
)

$ErrorActionPreference = "Stop"
$dir = Join-Path $env:LOCALAPPDATA "ESP32HardwareMonitor"
$launcher = Join-Path $env:SystemRoot "py.exe"
if (!(Test-Path -LiteralPath $launcher)) { throw "Python launcher py.exe required" }
& $launcher -3 -I -c "import sys; assert sys.version_info >= (3,9)"
if ($LASTEXITCODE -ne 0) { throw "Python 3.9+ required" }

New-Item -ItemType Directory -Force -Path $dir | Out-Null
$collector = Join-Path $dir 'ai_monitor.py'
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'ai_monitor.py') -Destination $collector
[IO.File]::WriteAllText((Join-Path $dir 'ai-device.txt'), $UsbSerial)
if (!$ClaudeCode) { return }

$configDir = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }
New-Item -ItemType Directory -Force -Path $configDir | Out-Null
$path = Join-Path $configDir 'settings.json'
$settings = [PSCustomObject]@{}
if (Test-Path -LiteralPath $path) {
    $settings = Get-Content -LiteralPath $path -Encoding utf8 -Raw | ConvertFrom-Json
    $backup = "$path.before-esp32"
    if (!(Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $path -Destination $backup }
}
$cmd = ('"{0}" -3 -I -B "{1}" --claude' -f $launcher, $collector).Replace('\','/')
if (!$settings.statusLine) {
    $settings | Add-Member -NotePropertyName statusLine -NotePropertyValue @{type='command';command=$cmd}
} elseif ($settings.statusLine.command -ne $cmd) {
    Write-Warning 'Existing status line preserved. Forward its JSON input to ai_monitor.py --claude to enable quota data.'
}
if (!$settings.hooks) {
    $settings | Add-Member -NotePropertyName hooks -NotePropertyValue ([PSCustomObject]@{})
}
foreach ($name in 'UserPromptSubmit','PermissionRequest','PostToolUse','PostToolUseFailure','Stop','StopFailure','Interrupt','SessionEnd') {
    $entries = @()
    if ($settings.hooks.$name) { $entries = @($settings.hooks.$name) }
    if ($cmd -in @($entries | ForEach-Object { $_.hooks.command })) { continue }
    $entries += @{hooks=@(@{type='command';command=$cmd;timeout=3;async=$true})}
    $settings.hooks | Add-Member -NotePropertyName $name -NotePropertyValue $entries -Force
}
$json = $settings | ConvertTo-Json -Depth 80
[IO.File]::WriteAllText($path, $json, [Text.UTF8Encoding]::new($false))
