# 安装包与发布

本仓库不再把 APK 提交进 git（历史上 `release/yixian-timetable-v1.0.7.apk` 有 17.8MB，
会把整个单仓撑大）。发布方式：

- **历史版本**：见 <https://github.com/lisy365/yixian-timetable/releases>
- **后续版本**：由合并后的 monorepo 构建，产物挂到本仓库的 GitHub Release 资产上。

本地构建：

```powershell
# 需要 JDK 17 + Android SDK 35，见 ../README.md 的「构建」一节
cd android
.\gradlew.bat :app:assembleRelease
# 产物：app/build/outputs/apk/release/app-release.apk
```

签名使用仓库内的 `keystore/yixian.jks`（alias `yixian`，口令公开，仅用于开源分发，
**不要用于应用商店上架**）。需要正式发布时请替换为自己的签名文件，并把口令放进 CI Secret。
