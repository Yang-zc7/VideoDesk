<p align="center"><img src="assets/app.png" width="84" alt="VideoDesk"></p>
<h1 align="center">VideoDesk · 拾光视频下载器</h1>
<p align="center">Paste a link, choose a quality and save video or audio on Windows.</p>
<p align="center">
  <a href="https://github.com/Yang-zc7/VideoDesk/releases/tag/v1.1.0"><img src="https://img.shields.io/badge/version-1.1.0-2457ee" alt="v1.1.0"></a>
  <img src="https://img.shields.io/badge/Windows-x64-0078D4" alt="Windows x64">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-168263" alt="MIT"></a>
</p>
<p align="center"><a href="README.md">简体中文</a> · <b>English</b></p>
<h3 align="center"><a href="https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/VideoDesk-Windows-x64.zip">⬇ Download VideoDesk for Windows · ZIP · 384 MiB</a></h3>
<p align="center"><a href="#start">Tutorial</a> · <a href="#sites">Sites &amp; quality</a> · <a href="#login">Sign-in &amp; privacy</a> · <a href="https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/SHA256SUMS.txt">SHA-256</a> · <a href="https://github.com/Yang-zc7/VideoDesk/releases">Releases</a></p>

**v1.1.0** lets you pick a smaller stream or choose between frame rates at the same resolution. Batch mode handles up to 50 links. The desktop interface is in Simplified Chinese.

![Choosing 720p for one video](docs/screenshots/v110-quality.png)

*Illustrative data. The line below the selected 720p button shows dimensions, estimated file size and required disk space.*

<a id="start"></a>

## First download

1. [Download the ZIP](https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/VideoDesk-Windows-x64.zip), choose **Extract All** and run `VideoDesk.exe`. Keep the adjacent `_internal` folder. Tested on Windows 11 x64.
2. Click **选择目录** to choose a folder. Paste a single video page URL you have permission to save. If typing it, press Enter or click **解析链接**.
3. Check the title and duration. Choose **完整视频** for video with sound, then **最佳可用** for automatic quality or a specific resolution. Choose **原始音频** to keep the audio track or **转换 MP3** to convert it.
4. Click **加入下载队列** to start. Check **下载记录** for completed items. Let the queue finish before closing the app. Pending jobs do not survive a restart.

**Need a smaller file?** Select a lower tier such as 720p and check the size estimate. On Douyin, wait for the additional quality check to finish. VideoDesk only offers source streams and never generates extra tiers by downscaling.

### Save multiple links

Click **批量粘贴** and paste one URL per line. Check the valid, duplicate and invalid counts. Choose a mode and folder, then click **逐条解析并排队**. **Successful items start downloading automatically.** Batch video uses the best available quality. To select a specific resolution, add each link individually.

<details>
<summary>Batch example · three lines, one duplicate</summary>

![Batch](docs/screenshots/v110-batch.png)
</details>

<a id="sites"></a>

## Which sites worked?

**Try public links before signing in.** On December 24, 2026, signed-out tests found multiple tiers on 10 platforms, one tier on two and no formats on six. Direct media is listed separately.

We checked three Kuaishou clips and one sample per other source. Numbers indicate p tiers. A dash means no usable tier was returned. These are sample metadata results, not site limits or verified downloads at every resolution. Access, location and the individual post can change the result.

| Site | URL pattern | Tiers | Observations |
|---|---|---|---|
| **Douyin** | `video/… · jingxuan?modal_id=… · v.douyin.com` | 1080 / 720 / 576 | More options load in the background. The 540P stream measured 1024 × 576 |
| **Kuaishou** | `kuaishou.com/short-video/… · v.kuaishou.com` | 1080 / 720 | Public share page. Two of three clips offered only 720p |
| **Bilibili** | `bilibili.com/video/BV… · av… · b23.tv` | 1080 / 720 / 480 / 360 | Check pixel dimensions for widescreen clips |
| **AcFun** | `acfun.cn/v/ac…` | 1080 / 720 / 540 / 360 | Approx. 30 and 60 fps at 1080p and 720p |
| **Instagram** | `instagram.com/reel/…` | 720 / 504 / 322 / 240 | Short edge for portrait video. Some posts lack audio |
| **Niconico** | `nicovideo.jp/watch/…` | 720 / 480 / 360 / 144 | Some videos require membership |
| **Twitch** | `twitch.tv/videos/…` | 1080 / 720 / 480 / 360 / 160 | Two frame rates at 720p on the replay |
| **Dailymotion** | `dailymotion.com/video/…` | 1080 / 720 / 480 / 288 | Lowest option was 288p |
| **X** | `x.com/…/status/…` | 4K / 1080 / 720 / 480 | One public post offered 4K |
| **Weibo** | `weibo.com/…` | 480 / 360 | Use a post with one video |
| **Tencent Video** | `v.qq.com/x/page/…` | 720 | All eight URLs for the free clip were 1280 × 720 |
| **TikTok** | `tiktok.com/@…/video/…` | 576 | Listed as 576 × 1024. An earlier file measured 540 × 960 |
| **YouTube** | `youtube.com/watch?v=… · Shorts · youtu.be` | — | Verification required. Only the sign-in page was tested |
| **Facebook** | `facebook.com/…/videos/…` | — | Sign-in or access may be required |
| **Vimeo** | `vimeo.com/…` | — | Verification or access required |
| **Xigua** | `ixigua.com/…` | — | Verification required |
| **RedNote** | `xiaohongshu.com/explore/…` | — | No video formats returned for the post |
| **Youku** | `v.youku.com/v_show/…` | — | Playback restricted |
| **Direct media** | `MP4 · M4V` | Auto | No menu of formats. Keep the source dimensions |

<a id="login"></a>

## Sign-in and privacy

- If challenged, open **登录状态**, select **登录** for the site, verify the domain and sign in in the separate window. Click **确认使用** to confirm. VideoDesk does not automatically read your regular browser profile.
- Sessions are separate by site and normally end on exit. **记住登录** saves that site's cookies using Windows DPAPI for the current user. Click **清除** to remove them. Sites may still expire sessions.
- **导入文件** accepts your own single-site Netscape cookie file in UTF-8 up to 2 MB. **Never share this file.**
- With **复制后自动解析** enabled, switching back to the app can send a newly copied matching URL to its site. Turn this off under **设置与说明** if preferred.

<details>
<summary>View site-specific sign-in controls</summary>

![Login](docs/screenshots/v110-login.png)
</details>

## Troubleshooting

**Still seeing 403 or a timeout?** Check playback in your browser, network access and account permissions. Kuaishou's public share route ignores saved sessions. For Bilibili, try disabling **B 站优先直连**. Check for engine updates in **设置与说明**. Sign-in cannot guarantee a download.

**Upgrading or checking integrity?** Close the old version and extract into a fresh folder. Run this in PowerShell from the download folder and compare the result with [SHA256SUMS.txt](https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/SHA256SUMS.txt).

```powershell
Get-FileHash .\VideoDesk-Windows-x64.zip -Algorithm SHA256
```

<details>
<summary>Run from source and build</summary>

Windows x64 · Python 3.13 · PySide6

```powershell
git clone https://github.com/Yang-zc7/VideoDesk.git
cd VideoDesk
.\start-dev.ps1
.\build.ps1
```

Use line 3 for development and line 4 for packaging. Build output goes to `dist/VideoDesk/`.

</details>

[Release notes](https://github.com/Yang-zc7/VideoDesk/releases/tag/v1.1.0) · [Dependencies and licenses (Chinese)](docs/技术与依赖来源.md) · [Report an issue](https://github.com/Yang-zc7/VideoDesk/issues)

Project code is [MIT licensed](LICENSE). Bundled tools including yt-dlp, FFmpeg, FFprobe and Deno retain their own licenses. Save only content you have permission to download and follow site terms. Remove private paths, account details and signed URLs from reports.
