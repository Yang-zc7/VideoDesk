<p align="center"><img src="assets/app.png" width="72" alt=""></p>

<h1 align="center">VideoDesk · 拾光视频下载器</h1>

<p align="center"><a href="README.md">简体中文</a>　·　<strong>English</strong></p>

<p align="center">Save video, original audio or MP3 files on Windows from Bilibili, Weibo, AcFun and other video links.</p>

<p align="center">
  <strong><a href="https://github.com/Yang-zc7/VideoDesk/releases/latest/download/VideoDesk-Windows-x64.zip">Download for Windows x64</a></strong>
  · <a href="https://github.com/Yang-zc7/VideoDesk/releases/latest">Release &amp; checksums</a>
  · <a href="docs/使用说明.md">Chinese user guide</a>
  · <a href="https://github.com/Yang-zc7/VideoDesk/issues">Report an issue</a>
</p>



## Which sites can I use?

**v1.0.8 · December 21, 2026** · Windows 11, signed out, no browser cookies. We tested [44 public links](docs/测试与平台状态.md) across 18 platforms and a direct media source. Paste a shared message or a single video URL.

**Top option** is the highest selectable tier across the samples. **Verified size** is the width × height measured by FFprobe. The two values may come from different videos. These are sample results, not site-wide limits.

### ✅ Full downloads with verified video and audio

| Platform (samples) | Link to paste | Top option | Verified size | Results and limits |
| --- | --- | --- | --- | --- |
| **Bilibili** (3) | BV or av page, or `b23.tv` | **1080p** | 1920 × 1080 | Two full files. A third, widescreen sample offered 1920 × 900 at the 1080p tier. |
| **Tencent Video** (2) | A free `v.qq.com/x/page/…` video | **720p** | 1280 × 720 | Both offered 720p. One full file verified. VIP titles untested. |
| **AcFun** (2) | `acfun.cn/v/ac…` video | **1080p** | 1080 × 1920 | One full portrait video. The other page returned 404. |
| **Instagram** (3) | Public Reel or video post | **720p** | 720 × 1280 | One full Reel. The other two returned video without audio. |
| **Niconico** (6) | `nicovideo.jp/watch/…` | **720p** | 1080 × 720 | Four offered formats. The top sample downloaded. Two required membership. |
| **TikTok** (2) | Public `/@user/video/…` page | **576p** | 540 × 960 | The source advertised 576 × 1024. The saved video was 540p. One post was blocked. |
| **Weibo** (3) | One public post with a single video | **1080p** | 480 × 480 | 1080p failed the stream check. A different post saved at 480p. One page contained multiple videos. |
| **Direct file** (1) | Direct media URL such as MP4 or M4V | — | 480 × 270 | The Blender trailer listed no quality choices. The original file was saved. |

### 🟡 Only the first three seconds of video and audio were verified

| Platform (samples) | Link to paste | Top option | Verified size | Results and limits |
| --- | --- | --- | --- | --- |
| **X (Twitter)** (2) | A post with video or a recorded broadcast | **4K** | 3840 × 2160 | 4K verified on a recorded broadcast. A legacy post returned HTTP 500. |
| **Dailymotion** (2) | `dailymotion.com/video/…` | **1080p** | 1920 × 1080 | Both offered 1080p. One excerpt was checked. |
| **Twitch** (2) | `twitch.tv/videos/…` recording | **1080p** | 1920 × 1080 | Both recordings offered 1080p. One excerpt was checked. Live streams are unsupported. |

### ⚠️ No usable formats in this run

| Platform (samples) | Link to paste | What happened |
| --- | --- | --- |
| **YouTube** (3) | A single `youtube.com/watch?v=…` page | All three required sign-in. An earlier 360p download could not be reproduced. |
| **Douyin** (2) | `douyin.com/video/…` post | Both required a fresh visitor cookie. |
| **Xiaohongshu (RedNote)** (1) | A public video note under `/explore/…` | No video formats were returned for this post. |
| **Xigua Video** (1) | Individual `ixigua.com/…` video | The extractor required cookies. |
| **Kuaishou** (2) | A `/short-video/…` post | One timeout and one unsupported URL. No dedicated extractor is bundled. |
| **Youku** (3) | A `v.youku.com/v_show/…` page | One request timed out. Two returned playback restriction error −6004. |
| **Vimeo** (2) | `vimeo.com/VIDEO_ID` | Both samples required sign-in. |
| **Facebook** (2) | A public `/videos/…` or `video.php` link | One video was unavailable. The other required an account. |

A dash indicates that no tier was advertised. Respect sign-in, payment, regional and DRM restrictions.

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
| Save video with sound | Select **完整视频** (Video). **最佳可用** (Best available) shows the expected size and reports the measured size after download. A manual resolution must match the output. 2K and 4K appear only when the source offers them. |
| Save audio only | Select **原始音频** (Original audio) to keep the source codec, or **转换 MP3** (Convert to MP3) for wider player compatibility. |
| Check disk space | Compare estimated file size, space needed for merging or conversion, and free disk space. **暂时未知** means an estimate is unavailable. |
| Queue several videos | Add links one at a time. VideoDesk processes them in order and checks the output tracks. It does not verify every frame. |

<details>
<summary>Preview quality selection and disk estimates with sample data</summary>

![Best available selected with estimated 4K dimensions, estimated file size and required disk space](docs/screenshots/quality.png)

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

[v1.0.8 release notes in Chinese](docs/1.0.8更新记录.md) · [Build environment](requirements-lock.txt)
