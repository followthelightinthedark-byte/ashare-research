# 本地构建检查脚本：需要 JDK 17、Android SDK 与 Gradle 8.9+。
# 本脚本不会自动安装工具；缺少时给出明确提示。
$ErrorActionPreference = 'Stop'

if (-not $env:ANDROID_HOME -and -not $env:ANDROID_SDK_ROOT) {
    Write-Host "缺少 ANDROID_HOME / ANDROID_SDK_ROOT。请安装 Android Studio 并配置 Android SDK。"
    exit 1
}
if (-not (Get-Command gradle -ErrorAction SilentlyContinue)) {
    Write-Host "未找到 gradle 命令。请安装 Gradle 8.9+，或使用 Android Studio 打开本目录同步构建。"
    exit 1
}
if (-not (Get-Command java -ErrorAction SilentlyContinue)) {
    Write-Host "未找到 java 命令。请安装 JDK 17 并配置 JAVA_HOME/PATH。"
    exit 1
}

Push-Location $PSScriptRoot
try {
    gradle assembleDebug --stacktrace --no-daemon
    Write-Host "APK 输出：app/build/outputs/apk/debug/"
} finally {
    Pop-Location
}
