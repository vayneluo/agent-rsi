[CmdletBinding()]
param(
    [switch]$DryRun,
    [string[]]$Agents = @("auto")
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$rsiCli = Join-Path $scriptDir "rsi.py"
$agentList = ($Agents -join ",")

$pyCmd = $null
$pyPrefix = @()
$candidates = @(
    @{ Cmd = "python"; Prefix = @() },
    @{ Cmd = "py"; Prefix = @("-3") },
    @{ Cmd = "python3"; Prefix = @() }
)
foreach ($entry in $candidates) {
    $cand = $entry.Cmd
    $candPrefix = $entry.Prefix
    if (Get-Command $cand -ErrorAction SilentlyContinue) {
        try {
            $global:LASTEXITCODE = 0
            & $cand @($candPrefix + @("--version")) *> $null
            if ($LASTEXITCODE -eq 0) {
                $pyCmd = $cand
                $pyPrefix = $candPrefix
                break
            }
        } catch {
            # Ignore non-functional stubs (e.g. WindowsApps python.exe) and try next candidate
        }
    }
}
if (-not $pyCmd) {
    throw "未找到 Python 3（python / py -3 / python3），请先安装 Python 3.10+。"
}

$bootArgs = @($rsiCli, "bootstrap", "--agents", $agentList)
if ($DryRun) { $bootArgs += "--dry-run" }

& $pyCmd @($pyPrefix + $bootArgs)
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (-not $DryRun) {
    & $pyCmd @($pyPrefix + @($rsiCli, "selftest"))
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

& $pyCmd @($pyPrefix + @($rsiCli, "status"))
exit $LASTEXITCODE
