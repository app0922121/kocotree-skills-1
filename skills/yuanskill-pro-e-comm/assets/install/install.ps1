# 把一个 Skill 文件夹装到 Codex（%USERPROFILE%\.agents\skills）和 Claude Code（%USERPROFILE%\.claude\skills）的个人目录。
# 用法：powershell -ExecutionPolicy Bypass -File install.ps1 <Skill 文件夹路径>
# 已有同名旧版时，先备份到 skills-backup\<名字>-backup-yyyyMMdd-HHmm，再复制新版。
# 注意：Windows 上两个工具的个人目录位置是按 %USERPROFILE% 推断的，第一次使用请按说明验证。
param([Parameter(Mandatory = $true)][string]$Src)
$ErrorActionPreference = "Stop"
$Src = (Resolve-Path $Src).Path
$Name = Split-Path $Src -Leaf
if (-not (Test-Path (Join-Path $Src "SKILL.md"))) { Write-Host "❌ $Src 里没有 SKILL.md，不是 Skill 文件夹"; exit 1 }
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
foreach ($Base in @("$env:USERPROFILE\.agents", "$env:USERPROFILE\.claude")) {
  $Root = Join-Path $Base "skills"
  New-Item -ItemType Directory -Force -Path $Root | Out-Null
  $Dst = Join-Path $Root $Name
  if (Test-Path $Dst) {
    $Bak = Join-Path $Base "skills-backup"
    New-Item -ItemType Directory -Force -Path $Bak | Out-Null
    $Target = Join-Path $Bak "$Name-backup-$Stamp"
    $N = 1
    while (Test-Path $Target) { $Target = Join-Path $Bak "$Name-backup-$Stamp-$N"; $N++ }
    Move-Item $Dst $Target
    Write-Host "旧版已备份到 $Target"
  }
  Copy-Item -Recurse $Src $Dst
  Get-ChildItem -Path $Dst -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
  Write-Host "✅ 已装到 $Dst"
}
Write-Host "装完请重启 Codex / Claude Code。Codex 里用 `$$Name 调用，Claude Code 里用 /$Name 调用。"
