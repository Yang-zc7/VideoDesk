<p align="center"><img src="assets/app.png" width="72" alt=""></p>

<h1 align="center">拾光视频下载器 · VideoDesk</h1>

<p align="center"><strong>简体中文</strong>　·　<a href="README.en.md">English</a></p>

<p align="center">在 Windows 上粘贴 B 站、YouTube 等平台的视频链接，保存视频、原始音频或 MP3。</p>

<p align="center">
  <strong><a href="https://github.com/Yang-zc7/VideoDesk/releases/latest/download/VideoDesk-Windows-x64.zip">下载 Windows 64 位版</a></strong>
  · <a href="https://github.com/Yang-zc7/VideoDesk/releases/latest">版本与校验值</a>
  · <a href="docs/使用说明.md">使用说明</a>
  · <a href="https://github.com/Yang-zc7/VideoDesk/issues">反馈问题</a>
</p>


## 哪些平台的链接可以用？

在手机 App 里点「分享 → 复制链接」，或复制浏览器里单个视频的网址。分享文案里带有网址也可以直接粘贴。

| 平台或来源 | 建议粘贴的链接 | 实测情况 |
| --- | --- | --- |
| **哔哩哔哩（B 站）** | BV、av 视频页，也可尝试 `b23.tv` 短链 | ✅ 公开 BV 视频下载成功，已核对画面和声音 |
| **YouTube** | 单个视频的 `youtube.com/watch` 页面 | ✅ 公开样例已完整下载 360p 视频 |
| **视频文件直链** | 直接指向媒体文件的网址，如 MP4、M4V | ✅ Blender 官方 M4V 样例已保存为视频、原始音频和 MP3 |
| **小红书** | 公开的视频笔记页 | 🟡 引擎有解析器，尚未实测 |
| **微博** | 含视频的公开微博或视频详情页 | 🟡 引擎有解析器，尚未实测 |
| **西瓜视频** | 单个视频的播放页 | 🟡 引擎有解析器，尚未实测 |
| **抖音** | `douyin.com/video/…` 作品页 | ⚠️ 测试样例返回 403，未能解析，可能需要访客 Cookie |
| **快手** | 单个作品的分享页 | ⚪ 随附引擎没有快手专用解析器，暂不保证可用 |

<details>
<summary>更多平台：TikTok、Instagram、X、腾讯视频、优酷、AcFun 等</summary>

以下平台在 v1.0.7 随附的 yt-dlp 引擎中有对应解析器，拾光尚未逐站验证下载。建议先用单个公开作品的完整网页地址试解析。

| 平台 | 建议粘贴的链接 |
| --- | --- |
| TikTok | 单个公开视频的分享链接 |
| Instagram | 公开 Reel 或视频帖的链接 |
| X（Twitter）、Facebook | 含视频的公开帖子链接 |
| 腾讯视频、优酷、AcFun | 单个免费视频的播放页 |
| Vimeo、Dailymotion、Niconico | 公开的视频详情页 |
| Twitch | 已结束的录像页面，不支持正在进行的直播 |

</details>

✅ 表示[历史测试中有样例成功](docs/测试与平台状态.md#真实公开链接)。网站改版、网络和访问权限会影响结果。360p 是测试所选画质，实际可选画质以解析结果为准。拾光不提供登录、会员或 DRM 限制的绕过功能。

## 界面预览

![拾光视频下载器主界面，包含链接输入框、三种保存模式和下载队列](docs/screenshots/home.png)

## 第一次使用

1. 下载 **VideoDesk-Windows-x64.zip**，将整个压缩包解压到一个文件夹。保留 `_internal`，双击旁边的 `VideoDesk.exe`。无需另装 Python 或 FFmpeg。
2. 粘贴单个视频的网址或分享文案，点击「解析链接」。文案里有多个链接时，每次选一个。
3. 选择「完整视频」「原始音频」或「转换 MP3」，检查底部的保存目录，点击「加入下载队列」。完成后点击「打开所在文件夹」。

适用于 Windows 10 1809 及以上或 Windows 11，均为 64 位。已在 Windows 11 上测试，Windows 10 尚未实机验证。GitHub 自动生成的 **Source code** 压缩包供开发者使用。

## 画质、音频与下载队列

| 想做的事 | 在拾光里怎么选 |
| --- | --- |
| 保留画面和声音 | 选择「完整视频」。用「最佳可用」自动选择，或按实际分辨率手动选画质。只有视频源提供时才会出现 2K、4K。 |
| 只听声音 | 选「原始音频」保留音轨，或选「转换 MP3」方便在其他设备上播放。 |
| 确认剩余空间 | 对比预计文件大小、合并或转码所需空间和磁盘可用空间。信息不足时显示「暂时未知」。 |
| 连续保存多个视频 | 逐条加入队列，程序会按顺序处理。完成后会检查音视频轨道，但不逐帧验证。 |

<details>
<summary>查看画质和空间预估界面（示例数据）</summary>

![示例中选择了 1080p，显示实际画面尺寸、文件大小和所需空间](docs/screenshots/quality.png)

</details>

## 使用范围与隐私

- 请只保存自己拥有或获准下载的内容，并遵守来源网站的使用条款。当前按单个视频处理，不批量下载合集，也不录制正在进行的直播。
- 可用画质和解析结果取决于视频源、访问权限、网络及下载引擎。软件不读取浏览器账号，也不提供 Cookie 导入。可参考[历次平台测试](docs/测试与平台状态.md)。
- B 站普通视频默认优先尝试 IPv4 直连。网络要求所有请求都经过代理时，请在解析前到「设置与说明」关闭「B 站优先直连」。
- 退出前请等待队列完成。重新打开程序后，未完成的任务不会自动恢复。

遇到问题时，请先看[常见问题](docs/使用说明.md)。提交反馈时请附上 Windows 版本、软件版本、复现步骤和错误提示，删去私人链接、账号信息和本机路径。

## 从源码运行

在 Windows 上安装 **64 位 Python 3.13**，然后在项目根目录运行以下命令。

```powershell
.\start-dev.ps1
```

也可以双击 `启动开发环境.cmd`。首次启动会创建虚拟环境并安装依赖。仓库不含工具二进制文件，准备脚本会联网下载并校验 yt-dlp、Deno、FFmpeg 和 FFprobe。版本与来源见 [dependencies.json](dependencies.json)。

双击 `一键打包.cmd` 或运行 `.\build.ps1` 可准备依赖、执行测试并打包。输出目录为 `dist/VideoDesk/`。已准备好工具时可使用 `.\build.ps1 -SkipPrepare`。

## 许可与致谢

拾光的应用代码采用 [MIT 许可](LICENSE)。感谢 [PySide6](https://doc.qt.io/qtforpython/)、[yt-dlp](https://github.com/yt-dlp/yt-dlp)、[FFmpeg](https://ffmpeg.org/) 和 [Deno](https://deno.com/)。
第三方工具及库分别遵循各自的许可，详见[依赖和源码说明](docs/技术与依赖来源.md)与 [licenses](licenses/)。

[v1.0.7 更新记录](docs/1.0.7更新记录.md) · [构建环境](requirements-lock.txt)

