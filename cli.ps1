# AI赛事·实时更新 — Local CLI for Humans & AI Agents
# Usage:
#   .\cli.ps1 list [-OpenOnly] [-MaxDifficulty B] [-Category "AI微短剧"] [-Format table|json]
#   .\cli.ps1 show -Id zijin-aigc-2026
#   .\cli.ps1 eval [-Id flova-aliyun-2026] -Skills "视频,分镜,剪辑" [-Days 10] [-TeamSize 1]

param(
    [Parameter(Position = 0)]
    [ValidateSet('list', 'show', 'eval', 'help')]
    [string]$Command = 'help',

    [string]$Id = '',
    [switch]$OpenOnly,
    [ValidateSet('', 'S', 'A', 'B', 'C', 'D')]
    [string]$MaxDifficulty = '',
    [ValidateSet('', 'S', 'A', 'B', 'C', 'D')]
    [string]$MinPrize = '',
    [string]$Category = '',
    [string]$Skills = '',
    [int]$Days = 10,
    [int]$TeamSize = 1,
    [ValidateSet('json', 'table')]
    [string]$Format = 'json'
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$tierOrder = @{ S = 5; A = 4; B = 3; C = 2; D = 1 }
$jsonPath = Join-Path $PSScriptRoot "contests.json"

if ($Command -eq 'help' -or -not (Test-Path $jsonPath)) {
    Write-Output @"
AI赛事·实时更新 CLI (Agent-Friendly)
Commands:
  .\cli.ps1 list [-OpenOnly] [-MaxDifficulty B] [-MinPrize B] [-Category "AI微短剧"] [-Format json|table]
  .\cli.ps1 show -Id <contest-id>
  .\cli.ps1 eval [-Id <contest-id>] -Skills "AI视频,分镜,剪辑" [-Days 10] [-TeamSize 1]
"@
    exit 0
}

$feed = Get-Content -Path $jsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
$items = @($feed.competitions)

if ($Command -eq 'list') {
    $res = $items | Where-Object {
        $ok = $true
        if ($OpenOnly -and $_.status -ne 'open') { $ok = $false }
        if ($MaxDifficulty -and $tierOrder[$_.ratings.difficulty] -gt $tierOrder[$MaxDifficulty]) { $ok = $false }
        if ($MinPrize -and $tierOrder[$_.ratings.prize] -lt $tierOrder[$MinPrize]) { $ok = $false }
        if ($Category -and $_.category -notlike "*$Category*") { $ok = $false }
        $ok
    }
    if ($Format -eq 'table') {
        $res | Select-Object id, @{N='Tier';E={$_.ratings.overall}}, @{N='Diff';E={$_.ratings.difficulty}}, @{N='Prize';E={$_.prizeSummary}}, deadline, name | Format-Table -AutoSize
    } else {
        $res | ConvertTo-Json -Depth 6
    }
    exit 0
}

if ($Command -eq 'show') {
    if (-not $Id) { throw "请指定 -Id <contest-id>" }
    $hit = $items | Where-Object { $_.id -eq $Id } | Select-Object -First 1
    if (-not $hit) { throw "未找到赛事 ID: $Id" }
    $hit | ConvertTo-Json -Depth 6
    exit 0
}

if ($Command -eq 'eval') {
    $uSkills = @($Skills -split '[,，/、\s]+' | Where-Object { $_ } | ForEach-Object { $_.ToLower() })
    $pool = if ($Id) { @($items | Where-Object { $_.id -eq $Id }) } else { @($items | Where-Object { $_.status -eq 'open' }) }
    if ($pool.Count -eq 0) { throw "未找到可评估的赛事" }

    $evals = foreach ($c in $pool) {
        $reqSkills = @($c.capabilityRequirements.skills)
        $matched = @()
        $missing = @()
        foreach ($rk in $reqSkills) {
            $rl = $rk.ToLower()
            $isHit = $false
            foreach ($u in $uSkills) {
                if ($rl.Contains($u) -or ($u.Length -ge 2 -and $rl.Contains($u.Substring(0,2))) -or $u.Contains($rl.Substring(0, [Math]::Min(2, $rl.Length)))) {
                    $isHit = $true; break
                }
            }
            if ($isHit) { $matched += $rk } else { $missing += $rk }
        }
        $skillScore = if ($uSkills.Count -eq 0) { 22 } else { [Math]::Round(($matched.Count / [Math]::Max(1, $reqSkills.Count)) * 45) }
        $minDays = [int]$c.capabilityRequirements.minDays
        $minTeam = [int]$c.capabilityRequirements.minTeam
        $timeScore = if ($Days -ge $minDays) { 30 } else { [Math]::Max(8, [Math]::Round(($Days / [double]$minDays) * 30)) }
        $teamScore = if ($TeamSize -ge $minTeam) { 25 } else { 14 }
        $score = [Math]::Min(98, [Math]::Max(25, $skillScore + $timeScore + $teamScore))
        $verdict = if ($score -ge 78) { '强烈建议冲刺' } elseif ($score -ge 58) { '具备实力可尝试' } else { '跨度较大，建议组队或换赛道' }

        [PSCustomObject]@{
            id = $c.id
            name = $c.name
            overallTier = $c.ratings.overall
            difficulty = $c.ratings.difficulty
            deadline = $c.deadline
            prizeSummary = $c.prizeSummary
            fitScore = $score
            verdict = $verdict
            matchedSkills = $matched
            missingSkills = $missing
            requiredEffort = $c.capabilityRequirements.effort
            recommendedTeam = $c.capabilityRequirements.team
            winningAdvice = $c.winningAdvice
            officialUrl = $c.officialUrl
        }
    }

    $sorted = $evals | Sort-Object fitScore -Descending | Select-Object -First 8
    $sorted | ConvertTo-Json -Depth 6
    exit 0
}
