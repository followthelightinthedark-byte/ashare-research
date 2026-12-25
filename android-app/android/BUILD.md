# AlphaLens Android 构建指南

本机环境未安装 Android SDK/Gradle，无法在本机命令行直接生成 APK；但 GitHub Actions 已成功构建 `artifacts/app-debug.apk`。以下提供三条可复现路径。

## 方式 A：Android Studio（推荐）

1. 安装 Android Studio（Ladybug/Meerkat 或更新）与 JDK 17；
2. 打开 `ashare-research/android-app/android/`，等待 Gradle Sync；
3. 连接 API 26+ 模拟器/真机，运行 `app`；
4. 模拟器访问宿主机 Mock 后端：`http://10.0.2.2:8000/`；真机改 `app/build.gradle.kts` 的 `API_BASE_URL` 为局域网 IP；
5. 菜单 Build → Build APK(s)。

## 方式 B：命令行

```powershell
cd ashare-research/android-app/android
$env:ANDROID_HOME = "C:\Users\<you>\AppData\Local\Android\Sdk"
$env:JAVA_HOME = "C:\Program Files\Eclipse Adoptium\jdk-17..."
gradle assembleDebug --stacktrace --no-daemon
```

或运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

输出：`app/build/outputs/apk/debug/app-debug.apk`。

## 方式 C：GitHub Actions

仓库已提供 [CI workflow](../../.github/workflows/ci.yml)：

- `backend-tests`：Python 后端 + 量化工具包测试；
- `android-build`：JDK 17 + Gradle 8.9，自动 `assembleDebug` 并上传 `alphalens-debug-apk` 产物。
- 同时上传 `alphalens-apk-info`（`aapt dump badging` + `apksigner verify` 输出，用于核对包名/版本/权限/签名）。
- `AlphaLens Android Emulator UI Test`（手动触发 `workflow_dispatch`）：在 API 34 模拟器上运行 `connectedDebugAndroidTest`，执行首启合规页 UI 流程并上传测试报告；主 CI 不依赖模拟器启动。

把 `ashare-research` 作为 GitHub 仓库推送后，在 Actions 页面下载 artifact 即可。

## 首次构建重点检查

- Kotlin 2.0.21 + Compose BOM 2024.10.01 + AGP 8.7.2 版本兼容；
- KSP 2.0.21-1.0.28 与 Room 2.6.1 生成代码；
- Firebase Messaging 依赖是否引入不需要的 google-services 插件（当前未加，未配置时自动降级）；
- `minSdk 26 / compileSdk 35 / targetSdk 35`；
- debug 使用 `src/debug/res/xml/network_security_config.xml` 放行 10.0.2.2；release 禁止明文。

如构建报错，优先检查 Android Studio 的 Build Output 与 Gradle Sync 提示，并保持依赖版本一致。
