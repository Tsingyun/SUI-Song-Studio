# SUI Song Studio 0.10.0 本机试用版

仅供本机评估，未签名。请勿公开分发安装包。未完成各平台源代码提供、插件、运行库与媒体权利的对外发布核查。

- 渲染器基于 Tsingyun/vtuber-song-cutter 的 af1050f，保留 MIT 许可及作者信息，见 _internal/renderer/LICENSE。修改包括时序、预览帧桥、编码回退、分辨率适配和内存控制。
- 字体为 Noto Sans/Serif SC 与 JP。对应 OFL 文本见 _internal/renderer/fonts。
- 桌面运行库含 Qt、PySide6、Shiboken、Python、NumPy、Pillow、ModernGL、glcontext、PyAV 等。Qt 动态库位于 _internal/PySide6，未限制用户调试与替换。版本及本机可获取的许可证见 licenses。
- bin 中的 FFmpeg 与 ffprobe 取自本机现有 GPL 构建。版本、构建选项见 licenses/versions.json。Qt 和 PyAV 另有各自的媒体动态库。当前材料不代表完整可再分发源码包。
- 可选识别模型、推理库、岁己歌单、外部歌词及真实录播未打包。仅应处理有权使用的素材。联网查词只在主动勾选并搜索时调用 LRCLIB。


- 自动取景基于同一 MIT 仓库的 tools/face_track.py，使用 OpenCV 本地运行库。未打包任何实录或单次模型测试结果。
