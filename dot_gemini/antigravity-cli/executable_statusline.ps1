#!/usr/bin/env pwsh
# Antigravity CLI (agy) statusline for Windows
# Format: user@host dir [git_branch ***] [ctx:N%] [Model] [q:5h N% wk N%]
# Compatible with Windows PowerShell 5.1 (no ??, ASCII-only) so it works on
# portable machines where pwsh 7 isn't installed.

function Coalesce($a, $b) { if ($null -ne $a -and $a -ne '') { $a } else { $b } }

function Format-Duration($seconds) {
    if ($null -eq $seconds -or $seconds -le 0) { return "" }
    $s = [int][math]::Floor([double]$seconds)
    if ($s -ge 86400) {
        $d = [math]::Floor($s / 86400)
        $h = [math]::Floor(($s % 86400) / 3600)
        return "${d}d${h}h"
    }
    if ($s -ge 3600) {
        $h = [math]::Floor($s / 3600)
        $m = [math]::Floor(($s % 3600) / 60)
        return "${h}h${m}m"
    }
    $m = [math]::Floor(($s + 59) / 60)
    return "${m}m"
}

function Get-ShortQuotaKey($key) {
    $lk = $key.ToLowerInvariant()
    if ($lk.Contains("5h") -or $lk.Contains("five")) { return "5h" }
    if ($lk.Contains("week") -or $lk.Contains("7d")) { return "wk" }
    if ($lk.Contains("day") -or $lk.Contains("24h"))  { return "1d" }
    return ($key -replace '^(?i)(gemini|3p|claude|anthropic)-', '')
}

function Get-BucketRank($key) {
    $lk = $key.ToLowerInvariant()
    if ($lk.Contains("5h") -or $lk.Contains("five")) { return 0 }
    if ($lk.Contains("day") -or $lk.Contains("24h"))  { return 1 }
    if ($lk.Contains("week") -or $lk.Contains("7d")) { return 2 }
    return 3
}

function Get-PctColor($pct, $green, $yellow, $red) {
    if ($pct -lt 50) { return $green }
    if ($pct -lt 80) { return $yellow }
    return $red
}

try {
    $data = [Console]::In.ReadToEnd() | ConvertFrom-Json
} catch {
    Write-Host -NoNewline "$env:USERNAME@$env:COMPUTERNAME"
    exit 0
}

$ESC    = [char]27
$Green  = "$ESC[32m"
$Yellow = "$ESC[33m"
$Red    = "$ESC[31m"
$Blue   = "$ESC[34m"
$Cyan   = "$ESC[36m"
$White  = "$ESC[37m"
$Reset  = "$ESC[0m"

$cwd = if ($null -ne $data.workspace) { Coalesce $data.workspace.current_dir $data.cwd } else { $data.cwd }
if ([string]::IsNullOrEmpty($cwd)) {
    Write-Host -NoNewline "$env:USERNAME@$env:COMPUTERNAME"
    exit 0
}

# --- Context usage ---
$contextInfo = ""
if ($null -ne $data.context_window) {
    $pct = $null
    if ($null -ne $data.context_window.used_percentage) {
        $pct = [int][math]::Round([double]$data.context_window.used_percentage)
    } elseif ($null -ne $data.context_window.current_usage -and $null -ne $data.context_window.context_window_size -and $data.context_window.context_window_size -gt 0) {
        $usage = $data.context_window.current_usage
        $current = (Coalesce $usage.input_tokens 0) + (Coalesce $usage.cache_creation_input_tokens 0) + (Coalesce $usage.cache_read_input_tokens 0)
        $pct = [int][math]::Floor($current * 100 / $data.context_window.context_window_size)
    }
    if ($null -ne $pct) {
        $ctxColor = Get-PctColor $pct $Green $Yellow $Red
        $contextInfo = " $ctxColor[ctx:$pct%]"
    }
}

# --- Model ---
$modelInfo = ""
$model = if ($null -ne $data.model) { Coalesce $data.model.display_name $data.model.id } else { "" }
if (-not [string]::IsNullOrEmpty($model)) {
    $modelInfo = " $Cyan[$model]"
}

# --- Quota usage (active model family, e.g. 5h + weekly) ---
$quotaInfo = ""
if ($null -ne $data.quota) {
    $allBuckets = @()
    foreach ($prop in $data.quota.PSObject.Properties) {
        $val = $prop.Value
        if ($null -ne $val -and $val.disabled -ne $true -and $null -ne $val.remaining_fraction) {
            $allBuckets += [PSCustomObject]@{
                Key   = $prop.Name
                Value = $val
                Rank  = Get-BucketRank $prop.Name
            }
        }
    }

    $ml = if ($null -ne $model) { $model.ToLowerInvariant() } else { "" }
    $matched = @()
    if ($ml.Contains("gemini")) {
        $matched = @($allBuckets | Where-Object { $_.Key.ToLowerInvariant().Contains("gemini") })
        if ($matched.Count -eq 0) {
            $matched = @($allBuckets | Where-Object { $_.Key -notmatch '(?i)(3p|claude|anthropic|gpt|partner)' })
        }
    } elseif ($ml.Length -gt 0) {
        $matched = @($allBuckets | Where-Object { $_.Key -match '(?i)(3p|claude|anthropic|gpt|partner)' })
        if ($matched.Count -eq 0) {
            $matched = @($allBuckets | Where-Object { -not $_.Key.ToLowerInvariant().Contains("gemini") })
        }
    } else {
        $matched = $allBuckets
    }

    $sorted = @($matched | Sort-Object Rank, Key)
    if ($sorted.Count -gt 0) {
        $maxUsed = 0
        $items = @()
        foreach ($b in $sorted) {
            $rem = [double]$b.Value.remaining_fraction
            if ($rem -lt 0) { $rem = 0 } elseif ($rem -gt 1) { $rem = 1 }
            $used = [int][math]::Round((1.0 - $rem) * 100)
            if ($used -gt $maxUsed) { $maxUsed = $used }
            $qColor = Get-PctColor $used $Green $Yellow $Red
            $qLabel = Get-ShortQuotaKey $b.Key
            $rst = Format-Duration $b.Value.reset_in_seconds
            if ($used -ge 50 -and $rst.Length -gt 0) {
                $items += "$qColor$qLabel $used%($rst)"
            } else {
                $items += "$qColor$qLabel $used%"
            }
        }
        $bracketColor = Get-PctColor $maxUsed $Green $Yellow $Red
        $joined = $items -join " "
        $quotaInfo = " $bracketColor[q:$joined$bracketColor]"
    }
}

# --- User / host / dir ---
$username   = $env:USERNAME
$hostname   = $env:COMPUTERNAME
$dirDisplay = Split-Path -Leaf $cwd

# --- Git info ---
$gitInfo = ""
Push-Location $cwd -ErrorAction SilentlyContinue
try {
    git rev-parse --git-dir 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $branch = git branch --show-current 2>$null
        if ([string]::IsNullOrEmpty($branch)) { $branch = "detached" }

        $gitStatus = git --no-optional-locks status --porcelain 2>$null
        $staged = ""; $unstaged = ""; $untracked = ""
        foreach ($line in ($gitStatus -split "`n")) {
            if ($line -match '^[MADRCU]') { $staged    = "$Green*" }
            if ($line -match '^.[MD]')    { $unstaged  = "$Yellow*" }
            if ($line -match '^\?\?')     { $untracked = "$Red*" }
        }
        $gitInfo = " [$Green$branch$staged$unstaged$untracked$Blue]"
    }
} finally {
    Pop-Location -ErrorAction SilentlyContinue
}

Write-Host -NoNewline "$White$username@$hostname $dirDisplay$gitInfo$contextInfo$modelInfo$quotaInfo$Reset"
