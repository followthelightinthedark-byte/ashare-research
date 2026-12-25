# 安全评审清单（OWASP MASVS / 后端）

## Android

- [ ] 正式包禁用明文流量，仅允许 HTTPS/WSS；
- [ ] 证书固定 + 备份 pin + 轮换方案；
- [ ] Token 存 EncryptedSharedPreferences/DataStore，不写日志；
- [ ] 不硬编码 API key/推送密钥；
- [ ] WebView 如启用：禁用 file access、JS bridge 最小化、域名白名单；
- [ ] 导出组件最小化：仅 MainActivity exported；Service/Receiver 默认不导出；
- [ ] 通知内容不含敏感个人信息；
- [ ] 根/模拟器检测仅作风险提示，不收集额外信息；
- [ ] 依赖漏洞扫描（Gradle dependencyCheck / OWASP）；
- [ ] 隐私政策与 SDK 清单一致。

## 后端

- [ ] 所有接口鉴权（MVP 演示 token 不得用于生产）；
- [ ] 用户/设备隔离，自选/提醒只能访问本人数据；
- [ ] 限流、WAF、防重放、输入校验；
- [ ] 密钥/凭据放 Secret Manager/KMS，不进仓库；
- [ ] 推送网关 Bearer token 轮换；
- [ ] 日志脱敏，不记录完整手机号/token；
- [ ] 数据备份加密、访问审计；
- [ ] 模型/数据供应链：只加载可信 artifact，校验哈希；
- [ ] 定期渗透测试与漏洞修复 SLA。
