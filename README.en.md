<p align="center"><img src="assets/app.png" width="72" alt=""></p>

<h1 align="center">VideoDesk · 拾光视频下载器</h1>

<p align="center"><a href="README.md">简体中文</a>　·　<strong>English</strong></p>

<p align="center">Save video, original audio or MP3 files on Windows from Bilibili, YouTube and other video links.</p>

<p align="center">
  <strong><a href="https://github.com/Yang-zc7/VideoDesk/releases/latest/download/VideoDesk-Windows-x64.zip">Download for Windows x64</a></strong>
  · <a href="https://github.com/Yang-zc7/VideoDesk/releases/latest">Release &amp; checksums</a>
  · <a href="docs/使用说明.md">Chinese user guide</a>
  · <a href="https://github.com/Yang-zc7/VideoDesk/issues">Report an issue</a>
</p>



## Which sites can I use?

Choose **Share → Copy link** in a mobile app, or copy the address of a single video from a browser. You can also paste a shared message containing a URL.

| Platform or source | What to paste | Test results |
| --- | --- | --- |
| **Bilibili** | A BV or av video page. You can also try a `b23.tv` short link. | ✅ A public BV video downloaded with both video and audio tracks. |
| **YouTube** | A single `youtube.com/watch` page | ✅ A public sample downloaded in full at 360p. |
| **Direct media links** | A URL pointing to a file such as MP4 or M4V | ✅ A Blender M4V sample worked in all three modes, including MP3. |
| **Xiaohongshu (RedNote)** | A public video post | 🟡 Extractor included. Downloads untested. |
| **Weibo** | A public post with a video or a video detail page | 🟡 Extractor included. Downloads untested. |
| **Xigua Video** | An individual video page | 🟡 Extractor included. Downloads untested. |
| **Douyin** | A `douyin.com/video/…` page | ⚠️ The sample returned HTTP 403 during parsing. A visitor cookie may be required. |
| **Kuaishou** | A link to an individual post | ⚪ No dedicated extractor in the bundled engine. Support is uncertain. |

<details>
<summary>More sites including TikTok, Instagram, X, Tencent Video, Youku and AcFun</summary>

The yt-dlp version bundled with VideoDesk v1.0.7 includes extractors for the sites below. Downloads have not been verified in VideoDesk. Try the full URL of one public video first.

| Platform | What to paste |
| --- | --- |
| TikTok | A link to one public video |
| Instagram | A public Reel or video post |
| X (Twitter), Facebook | A public post containing a video |
| Tencent Video, Youku, AcFun | An individual, freely accessible video page |
| Vimeo, Dailymotion, Niconico | A public video page |
| Twitch | A recorded broadcast. Live streams are unsupported. |

</details>

✅ means a sample worked in [earlier tests documented in Chinese](docs/测试与平台状态.md#真实公开链接). Site changes, network conditions and permissions can affect results. The 360p examples reflect the quality selected for testing. Available resolutions depend on the source. VideoDesk does not bypass sign-in, subscription or DRM restrictions.

## Interface preview

![VideoDesk home screen with the link field, three output modes and the download queue](docs/screenshots/home.png)

## Quick start

The app interface is in Simplified Chinese. The labels below match the buttons in the screenshot.

1. Download **VideoDesk-Windows-x64.zip** and extract the entire archive. Keep the `_internal` folder next to `VideoDesk.exe`, then double-click the executable. The package includes Python and FFmpeg.
2. Paste a video URL or a message containing a link. Click **解析链接** (Parse link). If the message contains multiple links, select one at a time.
3. Choose a mode and quality, check **保存到** (Save to), then click **加入下载队列** (Add to queue). When the task finishes, click **打开所在文件夹** (Open containing folder).

Requires 64-bit Windows 10 version 1809 or later, or Windows 11. Tested on Windows 11. Windows 10 has yet to be tested on a physical machine. GitHub’s **Source code** archives are for developers.

## Quality, audio and the queue

| Goal | What to choose |
| --- | --- |
| Save video with sound | Select **完整视频** (Video). Pick **最佳可用** (Best available) or choose a resolution. 2K and 4K appear only when the source offers them. |
| Save audio only | Select **原始音频** (Original audio) to keep the source codec, or **转换 MP3** (Convert to MP3) for wider player compatibility. |
| Check disk space | Compare estimated file size, space needed for merging or conversion, and free disk space. **暂时未知** means an estimate is unavailable. |
| Queue several videos | Add links one at a time. VideoDesk processes them in order and checks the output tracks. It does not verify every frame. |

<details>
<summary>Preview quality selection and disk estimates with sample data</summary>

![1080p selected with actual frame dimensions, estimated file size and required disk space](docs/screenshots/quality.png)

</details>

## Limits and privacy

- Save only content you own or have permission to download. Follow the source website’s terms. VideoDesk handles individual videos and does not download entire playlists or record live broadcasts.
- Available formats depend on the source, your access rights, network conditions and the download engine. VideoDesk does not read browser accounts or offer cookie import. See the [platform test history in Chinese](docs/测试与平台状态.md).
- For ordinary Bilibili videos, VideoDesk tries a direct IPv4 connection first. If all traffic must use a proxy, open **设置与说明** (Settings and help) and turn off **B 站优先直连** (Prefer direct connections for Bilibili) before parsing a link.
- Let the queue finish before closing the app. Unfinished tasks do not resume automatically when you reopen it.

When [reporting an issue](https://github.com/Yang-zc7/VideoDesk/issues), include your Windows and VideoDesk versions, the steps to reproduce the problem and the error message. Remove private URLs, account details and local file paths.

## Run from source

Install **64-bit Python 3.13** on Windows. From the project root, run the following in PowerShell.

```powershell
.\start-dev.ps1
```

You can also double-click `启动开发环境.cmd`. The first launch creates a virtual environment and installs the Python dependencies. The setup script downloads and verifies yt-dlp, Deno, FFmpeg and FFprobe. See [dependencies.json](dependencies.json) for versions and sources.

Run `.\build.ps1` or double-click `一键打包.cmd` to prepare dependencies, run the tests and package the app in `dist/VideoDesk/`. If you have already prepared the tools, run `.\build.ps1 -SkipPrepare`.

## License and credits

VideoDesk’s application code is available under the [MIT License](LICENSE). Built with [PySide6](https://doc.qt.io/qtforpython/), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org/) and [Deno](https://deno.com/).
Third-party tools and libraries retain their own licenses. See [licenses](licenses/) and the [dependency notes in Chinese](docs/技术与依赖来源.md).

[v1.0.7 release notes in Chinese](docs/1.0.7更新记录.md) · [Build environment](requirements-lock.txt)
