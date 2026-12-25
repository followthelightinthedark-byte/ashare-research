param(
    [Parameter(Mandatory = $true)]
    [string]$RepoUrl,
    [string]$Branch = "main"
)

# 用法：
#   powershell -ExecutionPolicy Bypass -File .\push_to_github.ps1 -RepoUrl https://github.com/<user>/<repo>.git
# 前提：已在本机完成 GitHub 登录（Git Credential Manager / PAT / SSH），且网络可访问 github.com。

$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $existing = git remote get-url origin 2>$null
    if ($LASTEXITCODE -eq 0 -and $existing) {
        git remote set-url origin $RepoUrl
    } else {
        git remote add origin $RepoUrl
    }
    git push -u origin $Branch
    Write-Host "已推送到 $RepoUrl ($Branch)。请到 GitHub Actions 查看 AlphaLens CI / android-build。"
} finally {
    Pop-Location
}
