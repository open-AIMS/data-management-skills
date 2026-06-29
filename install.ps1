<#
  Install a Data Management skill into the current VS Code workspace.
  Usage:   ./install.ps1 <skill-name>
  Example: ./install.ps1 datacite-author-xml
#>
param([Parameter(Mandatory = $true)][string]$Skill)
$ErrorActionPreference = "Stop"

$RepoUrl = "https://github.com/open-AIMS/data-management-skills.git"
$Dest = ".github\skills\$Skill"
New-Item -ItemType Directory -Force -Path ".github\skills" | Out-Null

$Tmp = Join-Path $env:TEMP ("dms-" + [System.Guid]::NewGuid())
try {
  git clone --depth 1 --filter=blob:none --sparse $RepoUrl $Tmp
  git -C $Tmp sparse-checkout set ".github/skills/$Skill"

  $Src = Join-Path $Tmp ".github\skills\$Skill"
  if (-not (Test-Path $Src)) {
    Write-Error "Skill '$Skill' not found in $RepoUrl"
  }
  Copy-Item -Recurse $Src $Dest
  Write-Host "Installed '$Skill' into $Dest"
  Write-Host "Reload the VS Code window to make it available to Copilot."
}
finally {
  if (Test-Path $Tmp) { Remove-Item -Recurse -Force $Tmp }
}
