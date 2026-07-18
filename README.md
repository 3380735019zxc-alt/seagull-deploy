# 海鸥部署 - Cloudflare Pages 一键上线

拖拽 HTML 到窗口，自动上传到 Cloudflare Pages，几秒钟拿到 `*.pages.dev` 公网链接。

## 核心功能

- **拖拽部署**: 把 HTML 文件拖进窗口，自动上线
- **PowerShell 脚本版**: `deploy.ps1` 命令行一键部署
- **GUI 客户端版**: `seagull-deploy.pyw` 基于 tkinter 的桌面客户端
- **可执行版**: `海鸥部署.exe` 打包好的独立应用

## 技术栈

| 组件 | 技术 |
|------|------|
| 部署平台 | Cloudflare Pages (Wrangler CLI) |
| CLI 脚本 | PowerShell |
| GUI 客户端 | Python tkinter + tkinterdnd2 |
| 打包 | PyInstaller |

## 使用方式

### 方式一：拖拽部署（GUI，最简单）

双击 `海鸥部署.exe` 或 `seagull-deploy.pyw`，把 HTML 文件拖进去即可。

### 方式二：命令行部署

```powershell
powershell -File deploy.ps1 -HtmlFile ".\page.html" -ProjectName "my-site"
```

上线后访问：`https://my-site-{hash}.pages.dev`

### 方式三：命令行部署 + 附加文件

```powershell
powershell -File deploy.ps1 -HtmlFile ".\index.html" -ProjectName "my-site" -ExtraFiles @("style.css", "app.js", "logo.png")
```

## 前置依赖

```bash
npm install -g wrangler
npx wrangler login
```

## 项目结构

```
sites/
├── deploy.ps1            # PowerShell 部署脚本
├── seagull-deploy.pyw    # tkinter GUI 客户端
├── 海鸥部署.exe           # 打包好的可执行文件
└── screen_hc/            # 模板/示例页面
```

## 许可证

MIT
