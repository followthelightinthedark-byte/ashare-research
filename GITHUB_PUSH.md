# 推送到 GitHub 并运行 android-build

本地仓库已初始化并提交：

```text
branch: main
commit: bf40581 Initial AlphaLens MVP: research toolkit, Android app, backend and CI
remote: 尚未配置
```

## 为什么还没有推送

当前执行环境：

1. 没有配置 GitHub 远程仓库地址；
2. Git Credential Manager 没有 `github.com` 凭据，且没有 `gh` CLI / SSH key / token；
3. 本机 shell 访问 `github.com` 超时（`git ls-remote` 15 秒内无有效传输）。

因此无法在无远程地址、无登录凭据、无外网连接的情况下完成 push 或触发 Actions。

## 在你的网络环境执行

1. 在 GitHub 创建一个空仓库（不要勾选 README/license）。
2. 在 `ashare-research` 目录执行：

```powershell
cd ashare-research
powershell -ExecutionPolicy Bypass -File .\push_to_github.ps1 `
  -RepoUrl https://github.com/<your-account>/<repo>.git
```

或手动：

```powershell
git remote add origin https://github.com/<your-account>/<repo>.git
git push -u origin main
```

3. 打开 GitHub 仓库的 **Actions → AlphaLens CI → android-build**。
4. 构建完成后下载 artifact：`alphalens-debug-apk`，其中包含 `app-debug.apk`。
5. 如果 `android-build` 失败，把 Build Output 中的第一条 Kotlin/Compose/Gradle 错误发回，按错误修复后重新 push 即可。

## 如果暂时无法使用 GitHub

可先用本地仓库/补丁包迁移：

- 本地 git 仓库：`ashare-research/.git`
- 也可以把整个 `ashare-research` 目录复制到有 Android Studio/Gradle/网络的机器，按 `android-app/android/BUILD.md` 构建。
