# 第三方组件与发行准备

本项目的源代码按根目录 MIT 许可证提供。字体位于 `renderer/fonts`，其 OFL 许可证与字体一同提供。

目前尚未公开 Windows 二进制安装包。现有本机测试包中包含如下组件，其分发材料仍需逐项核对后才能作为正式发布文件。

- FFmpeg/ffprobe 是 Gyan 的 `2025-09-22-git-c9168717bf-full_build` 静态构建，启用 GPL 和多个外部库。其 [构建发布记录](https://github.com/GyanD/codexffmpeg/releases/tag/2025-09-22-git-c9168717bf) 标注了 [FFmpeg 上游源码提交](https://github.com/FFmpeg/FFmpeg/commit/c9168717bf)。仅列出这个提交并不代表静态外部库的对应源码和构建材料已经齐备。
- PyAV 17.1.0 的 Windows 包另外包含 FFmpeg 动态库及外部依赖，需要核对与实际二进制对应的源码和许可证。
- Qt、PySide6、Shiboken 及其他运行库，需要按实际发布包确认许可证文本、源码获取方式和用户替换库的能力。

这些内容尚在核对。打包脚本描述的是本机试用构建，公开发行材料尚未完成。

## 0.10.0 二进制核对记录

以下信息来自本机 0.10.0 目录版的实际文件，并非对完整分发合规性的结论。该版本所收集的许可证文件与依赖版本输出位于 [third_party/0.10.0](third_party/0.10.0)。

| 组件 | 本机文件与已核实信息 | 待核对 |
| --- | --- | --- |
| 命令行 FFmpeg | `bin/ffmpeg.exe` 的 SHA-256 为 `6E36AA9E1E9B2708964EF28A3CB85425B5BF891964E08066234576281EE3F7C7`，版本为 Gyan `2025-09-22-git-c9168717bf-full_build`，启用 GPL、version3 和静态链接。[对应 FFmpeg 上游提交](https://github.com/FFmpeg/FFmpeg/commit/c9168717bf)及[二进制构建发布页](https://github.com/GyanD/codexffmpeg/releases/tag/2025-09-22-git-c9168717bf)。完整配置见 `licenses/versions.json`。 | 静态外部库的确切版本、对应源码、补丁及构建脚本尚未确定。 |
| PyAV | 包含 17.1.0、CPython 3.10 Windows wheel。其[官方发布说明](https://github.com/PyAV-Org/PyAV/releases/tag/v17.1.0)声明 wheel 使用 FFmpeg 8.1.1。[PyAV 源码和发布文件](https://github.com/PyAV-Org/PyAV/releases/tag/v17.1.0)，[媒体库构建仓库](https://github.com/PyAV-Org/pyav-ffmpeg)。本机 `av.libs/avcodec-62*.dll` 返回的配置启用 shared、libx264 和 libx265。 | 需核对实际 wheel 的构建记录、补丁、外部库精确版本及其许可。PyAV 自身 BSD 许可证不自动覆盖这些媒体库。 |
| Qt Multimedia | PySide6 6.8.3 安装包另含 `avcodec-61.dll`，文件版本 61.19.100，其配置启用 shared、禁用 static。 | 尚未确定这组 DLL 精确源码及补丁，也未验证全部外部库许可。 |
| Qt / PySide6 | 版本 6.8.3。[Qt 6.8.3 模块源码](https://download.qt.io/official_releases/qt/6.8/6.8.3/submodules/)和 [PySide6 6.8.3 源码](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/)可公开获取。 | 仍需将包内 Qt 模块、插件和 `opengl32sw.dll` 逐一对应到源码、许可证和构建配置，并验证终端用户替换动态库的可行性。 |

现有测试包的许可证收集结果不一定包含每个嵌入库的完整版权声明。上述源码入口是定位材料，不代表已获得该二进制的全部对应源码，也不代表已完成法律审查。在确认这些差距并验证重新打包前，不把测试包作为公开 Release 上传。

通用 GPL 和 LGPL 许可证原文保存在 [third_party/licenses](third_party/licenses)。它们补充现有清单，不能替代对每个组件适用许可证及对应源码的确认。
