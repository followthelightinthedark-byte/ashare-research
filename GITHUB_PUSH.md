# 推送到 GitHub 并运行 android-build

仓库已推送至 GitHub：

```text
repo:   https://github.com/followthelightinthedark-byte/ashare-research
branch: main
commit: c4a4a09 Add GitHub push helper and CI trigger guide
CI:     AlphaLens CI #51823255658 — 成功
APK:    android-app/android/artifacts/app-debug.apk
```

## 构建结果

GitHub Actions 已成功运行：

- `backend-tests`：通过
- `android-build`：通过（约 4 分 13 秒）
- artifact `alphalens-debug-apk` 已下载为本地 `android-app/android/artifacts/app-debug.apk`
- APK 大小：18,667,809 bytes
- SHA-256：`C5B7B9138CB25A8F2DC7712458A6B030336EB82F1EA175B9A5420E95E9C8A73B`

## 后续推送

在已登录 GitHub 的环境执行：

```powershell
cd ashare-research
git push origin main
```

推送后自动触发 `AlphaLens CI`；在 Actions 页面查看 `android-build`，或下载 artifact：

```powershell
gh run download --name alphalens-debug-apk -D android-app/android/artifacts
```
