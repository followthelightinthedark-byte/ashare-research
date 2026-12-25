# 个人使用：在电脑上启动可供手机访问的本地后端，并打印手机应填写的地址。
$ErrorActionPreference = 'Stop'

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "未找到 python。请安装 Python 3.10+ 并加入 PATH。"
    exit 1
}

$ip = $null
try {
    $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction Stop | Sort-Object RouteMetric | Select-Object -First 1
    $ip = (Get-NetIPAddress -InterfaceIndex $route.ifIndex -AddressFamily IPv4 -ErrorAction Stop |
        Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1).IPAddress
} catch { }
if (-not $ip) {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        Select-Object -First 1).IPAddress
}
if (-not $ip) { $ip = '<电脑局域网IP>' }

Write-Host "=============================================="
Write-Host "手机与电脑需连接同一个 Wi-Fi / 局域网"
Write-Host "手机端服务器地址请填写: http://${ip}:8000"
Write-Host "App 内路径: 我的 -> 后端服务器地址 -> 保存并返回首页"
Write-Host "如果 Windows 防火墙弹窗，请允许“专用网络”访问"
Write-Host "=============================================="

$script = Join-Path $PSScriptRoot 'backend\server.py'
python $script --host 0.0.0.0 --port 8000 --state-db (Join-Path $PSScriptRoot 'backend\artifacts\state.sqlite3')
