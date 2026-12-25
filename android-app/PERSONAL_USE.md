# AlphaLens 个人手机学习使用指南

> 适用范围：个人手机、同一局域网、学习/研究用途；**不上架应用商店、不接实盘交易**。

## 你需要的东西

1. 一台 Windows 电脑（Python 3.10+）；
2. 一台 Android 手机（Android 8.0+）；
3. 手机与电脑连接同一个 Wi-Fi / 局域网；
4. 最新 debug APK：
   - 本地：`android-app/android/artifacts/app-debug.apk`
   - 或 GitHub Actions artifact：`alphalens-debug-apk`

## 第一步：安装 APK

把 APK 发到手机（微信/QQ/数据线均可），点击安装并允许“安装未知来源应用”。

或 USB 连接电脑后：

```powershell
adb install -r "C:\Users\dark\Documents\deepseek-harness\default-workspace\ashare-research\android-app\android\artifacts\app-debug.apk"
```

> 如果之前装过不同 CI 构建、提示签名不一致，先卸载旧版再安装：
> `adb uninstall com.alphalens.app`（会清空 App 本地缓存/自选）。

## 第二步：电脑启动后端

```powershell
cd C:\Users\dark\Documents\deepseek-harness\default-workspace\ashare-research\android-app
powershell -ExecutionPolicy Bypass -File .\start_personal.ps1
```

脚本会打印类似：

```text
手机端服务器地址请填写: http://192.168.1.100:8000
```

Windows 防火墙第一次弹窗时，勾选“专用网络”并允许访问。

## 第三步：手机 App 配置地址

1. 打开 AlphaLens，阅读并勾选同意首启风险揭示/隐私摘要；
2. 底部进入 **我的**；
3. 在“后端服务器地址（个人使用）”填写 `http://<电脑局域网IP>:8000`；
4. 点击“保存并返回首页”。

首页显示“WS 已连接”即成功。若显示“WS 重连中”，检查：

- 手机和电脑是否在同一 Wi-Fi；
- 电脑防火墙是否允许 8000 端口；
- 电脑端脚本是否仍在运行；
- 浏览器打开 `http://<电脑IP>:8000/v1/health` 是否有 JSON。

## 后端模式

`start_personal.ps1` 默认使用 `mock` 演示数据。可在脚本中给 `python` 追加参数：

- `--provider mock`：纯演示，离线可用；
- `--provider eastmoney`：公开实时快照（需电脑能访问东方财富，仅内部学习）；
- `--provider quant`：历史日线 + 真实特征 + Ridge/动量推理（网络可用时）。

## 个人使用边界

- 只在家庭/个人可信局域网使用，不要把 `--host 0.0.0.0` 的后端暴露到公网；
- 公开行情接口无 SLA、无转售授权，仅作个人学习；
- 预测是统计模型输出，不构成投资建议；
- 不接实盘交易、不代客理财、不上架应用商店；
- 如需继续开发，可在“我的”中切换服务器地址，无需重新打包。
