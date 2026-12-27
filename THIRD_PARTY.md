# 第三方组件与发行准备

本项目的源代码按根目录 MIT 许可证提供。字体位于 `renderer/fonts`，其 OFL 许可证与字体一同提供。

目前尚未公开 Windows 二进制安装包。现有本机测试包中包含如下组件，其分发材料仍需逐项核对后才能作为正式发布文件。

- FFmpeg/ffprobe 是 Gyan 的 `2025-09-22-git-c9168717bf-full_build` 静态构建，启用 GPL 和多个外部库。其 [构建发布记录](https://github.com/GyanD/codexffmpeg/releases/tag/2025-09-22-git-c9168717bf) 标注了 [FFmpeg 上游源码提交](https://github.com/FFmpeg/FFmpeg/commit/c9168717bf)。仅列出这个提交并不代表静态外部库的对应源码和构建材料已经齐备。
- PyAV 17.1.0 的 Windows 包另外包含 FFmpeg 动态库及外部依赖，需要核对与实际二进制对应的源码和许可证。
- Qt、PySide6、Shiboken 及其他运行库，需要按实际发布包确认许可证文本、源码获取方式和用户替换库的能力。

这些内容尚在核对。打包脚本描述的是本机试用构建，公开发行材料尚未完成。
