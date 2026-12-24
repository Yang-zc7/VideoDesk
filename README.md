<p align="center"><img src="assets/app.png" width="84" alt="VideoDesk"></p>
<h1 align="center">拾光视频下载器 · VideoDesk</h1>
<p align="center">粘贴链接，选好画质，把视频或音频保存到自己的电脑。</p>
<p align="center">
  <a href="https://github.com/Yang-zc7/VideoDesk/releases/tag/v1.1.0"><img src="https://img.shields.io/badge/version-1.1.0-2457ee" alt="v1.1.0"></a>
  <img src="https://img.shields.io/badge/Windows-x64-0078D4" alt="Windows x64">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-168263" alt="MIT"></a>
</p>
<p align="center"><b>简体中文</b> · <a href="README.en.md">English</a></p>
<h3 align="center"><a href="https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/VideoDesk-Windows-x64.zip">⬇ 直接下载 Windows 免安装版 · ZIP · 384 MiB</a></h3>
<p align="center"><a href="#start">图文教程</a> · <a href="#sites">平台与画质</a> · <a href="#login">登录与隐私</a> · <a href="https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/SHA256SUMS.txt">SHA-256</a> · <a href="https://github.com/Yang-zc7/VideoDesk/releases">所有版本</a></p>

**v1.1.0** 支持从平台提供的画质里选低一档，也能区分同一分辨率下的不同帧率。批量模式一次最多处理 50 条链接。

![单条视频选择 720p](docs/screenshots/v110-quality.png)

*界面演示使用示例数据。图中选中 720p，按钮下方可核对实际尺寸、预计大小和所需空间。*

<a id="start"></a>

## 第一次下载

1. [下载 ZIP](https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/VideoDesk-Windows-x64.zip)，右键选择「全部解压」，打开解压后的文件夹。双击 `VideoDesk.exe`，请保留旁边的 `_internal` 文件夹。已在 Windows 11 x64 测试。
2. 在底部点「选择目录」。复制一条有权保存的视频详情页链接，粘贴到首页。手动输入网址后按回车或点「解析链接」。
3. 核对标题和时长。选「完整视频」后，保留「最佳可用」或点选具体画质。只想听声音可选「原始音频」保留音轨，或选「转换 MP3」。
4. 点「加入下载队列」。完成后在「下载记录」查看结果。退出前请等队列完成，重新启动不会恢复未完成的队列。

**想下载小一点的文件？** 例如图中选 720p，先看下方的预计大小。抖音有时先显示一档，请等「正在检查更多画质」结束。只有一档时，拾光不会额外转码生成低清版本。

### 一次保存多条链接

点「批量粘贴」，每行一条，检查有效、重复和无效数量。选好视频或音频模式与目录，再点「逐条解析并排队」。**成功的项目会自动开始下载**。批量视频使用最佳可用画质，需要固定 720p 时请单条添加。

<details>
<summary>查看批量示例 · 3 行链接中有 1 条重复</summary>

![Batch](docs/screenshots/v110-batch.png)
</details>

<a id="sites"></a>

## 哪些网站可以解析？

**先用公开链接试，不必逐站登录。** 2026 年 12 月 24 日未登录测试中，10 个平台返回多档画质，2 个只返回一档，6 个未取得画质。媒体直链单列。

下表记录样例解析结果，快手测了三条，其他来源各一条。数字单位为 p，横线表示未取得可用档位。实际可选项随作品、地区和权限变化。本轮没有逐档下载验证，表中最高档也不代表平台上限。

| 平台 | 建议粘贴的链接 | 样例画质 | 实测说明 |
|---|---|---|---|
| **抖音** | `video/… · jingxuan?modal_id=… · v.douyin.com` | 1080 / 720 / 576 | 首档先显示，其他档位随后补充。样例的 540P 实为 1024 × 576 |
| **快手** | `kuaishou.com/short-video/… · v.kuaishou.com` | 1080 / 720 | 走公开分享页。三条中有两条仅返回 720p |
| **哔哩哔哩** | `bilibili.com/video/BV… · av… · b23.tv` | 1080 / 720 / 480 / 360 | 保留平台档名，宽银幕请看实际尺寸 |
| **AcFun** | `acfun.cn/v/ac…` | 1080 / 720 / 540 / 360 | 1080p、720p 可选约 30 或 60 帧 |
| **Instagram** | `instagram.com/reel/…` | 720 / 504 / 322 / 240 | 竖屏按短边标注，部分作品缺音轨 |
| **Niconico** | `nicovideo.jp/watch/…` | 720 / 480 / 360 / 144 | 部分作品需会员权限 |
| **Twitch** | `twitch.tv/videos/…` | 1080 / 720 / 480 / 360 / 160 | 回放样例的 720p 有两档帧率 |
| **Dailymotion** | `dailymotion.com/video/…` | 1080 / 720 / 480 / 288 | 最低一档为 288p |
| **X** | `x.com/…/status/…` | 4K / 1080 / 720 / 480 | 公开视频帖，4K 仅代表该样例 |
| **微博** | `weibo.com/…` | 480 / 360 | 请用只含一个视频的正文页 |
| **腾讯视频** | `v.qq.com/x/page/…` | 720 | 免费样例的 8 个地址均为 1280 × 720 |
| **TikTok** | `tiktok.com/@…/video/…` | 576 | 来源标注 576 × 1024，曾保存为 540 × 960 |
| **YouTube** | `youtube.com/watch?v=… · Shorts · youtu.be` | — | 要求验证，仅确认登录页能打开，未实测账号登录 |
| **Facebook** | `facebook.com/…/videos/…` | — | 可能需要登录或访问权限 |
| **Vimeo** | `vimeo.com/…` | — | 样例要求验证或授权 |
| **西瓜视频** | `ixigua.com/…` | — | 样例需要验证 |
| **小红书** | `xiaohongshu.com/explore/…` | — | 视频笔记未返回可用格式 |
| **优酷** | `v.youku.com/v_show/…` | — | 样例播放受限 |
| **媒体直链** | `MP4 · M4V` | 自动 | 样例未列档位，按原尺寸保存 |

<a id="login"></a>

## 登录与隐私

- 遇到验证提示，打开「登录状态」，在相应网站点「登录」。核对域名，在独立窗口完成验证，再点「确认使用」。拾光不会自动读取日常浏览器的登录数据。
- 各站独立。默认退出即清除本次登录。勾选「记住登录」后，拾光使用 Windows DPAPI 加密保存该站 Cookie。可随时点「清除」。网站仍可能让登录过期。
- 已有自己的 Cookie 文件可点「导入文件」，选择单站 Netscape 格式的 UTF-8 文本，最大 2 MB。**不要向任何人发送 Cookie 文件。**
- 启用「复制后自动解析」时，切回软件可能会将新复制的匹配链接发给对应网站。可在「设置与说明」关闭。

<details>
<summary>查看各网站的登录入口</summary>

![Login](docs/screenshots/v110-login.png)
</details>

## 常见问题

**登录后还报 403 或超时？** 先确认浏览器能播放同一作品，再检查网络和账号权限。快手公开分享页不使用已保存的登录信息。B 站连接异常可尝试关闭「B 站优先直连」。在「设置与说明」检查引擎更新。登录无法保证下载成功。

**如何升级和校验？** 关闭旧版，将新版完整解压到新目录。用 PowerShell 运行下方命令，将结果与 [SHA256SUMS.txt](https://github.com/Yang-zc7/VideoDesk/releases/download/v1.1.0/SHA256SUMS.txt) 对照。

```powershell
Get-FileHash .\VideoDesk-Windows-x64.zip -Algorithm SHA256
```

<details>
<summary>从源码运行与打包</summary>

Windows x64 · Python 3.13 · PySide6

```powershell
git clone https://github.com/Yang-zc7/VideoDesk.git
cd VideoDesk
.\start-dev.ps1
.\build.ps1
```

开发启动用第 3 行，制作发行包用第 4 行。输出目录为 `dist/VideoDesk/`.

</details>

[版本记录](docs/1.1.0更新记录.md) · [详细说明](docs/使用说明.md) · [依赖与许可](docs/技术与依赖来源.md) · [反馈问题](https://github.com/Yang-zc7/VideoDesk/issues)

项目代码采用 [MIT](LICENSE) 许可。yt-dlp、FFmpeg、FFprobe、Deno 等组件遵循各自许可。请只保存有权下载的内容，遵守网站条款。反馈时请移除个人路径、账号信息和带令牌的链接。
