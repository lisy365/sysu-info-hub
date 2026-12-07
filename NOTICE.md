# NOTICE

本仓库包含两个来源的代码，均以 MIT 协议授权：

## android/ — 逸仙课表（Yixian Timetable）

- 上游项目：**HITA_X / HITA课表**，作者 **Stupid Tree**
  <https://github.com/StupidTrees/HITA_X>（MIT License，Copyright (c) 2021）
- 本仓库中的版本：**逸仙课表**，作者 **lisy365**
  <https://github.com/lisy365/yixian-timetable>（SYSU 适配版，MIT License）
- 该目录保留完整的上游版权声明，见 `android/LICENSE` 与 `android/README.md`。
  UI 设计、交互流程、主题系统、课表渲染、日程与小组件等大量代码与素材来自 HITA_X，
  仅将教务数据源替换为中山大学教务系统并做了必要调整。**分发时请保留上述署名。**
- 第三方开源库清单见 `android/README.md` 的「用到的开源库」一节。

## cloud/ 与 agent/ — sysu-info-hub

- 作者 lisy365，MIT License。

## 数据与内容

仓库不含任何中山大学教务数据、学生个人信息或会话凭据。`agent/fixtures/` 中的 HTML/XML
为脱敏的测试夹具，仅用于离线单测。
