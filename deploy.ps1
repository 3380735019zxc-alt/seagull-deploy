# deploy.ps1 — 海鸥自动部署到 Cloudflare Pages
# 用法: powershell -File deploy.ps1 -HtmlFile "xxx.html" -ProjectName "my-site"
# 结果: https://my-site-xxx.pages.dev
param(
    [Parameter(Mandatory=$true)]
    [string]$HtmlFile,

    [Parameter(Mandatory=$true)]
    [string]$ProjectName,

    [string[]]$ExtraFiles = @()   # 可选: 额外资源文件列表
)

$ErrorActionPreference = "Stop"
$SitesRoot = "C:\Users\Administrator\Desktop\sites"
$ProjectDir = Join-Path $SitesRoot $ProjectName

# 1. 清理重建目录
if (Test-Path $ProjectDir) { Remove-Item -Recurse -Force $ProjectDir }
New-Item -ItemType Directory -Path $ProjectDir -Force | Out-Null

# 2. 复制入口 HTML -> index.html
Copy-Item -Path $HtmlFile -Destination (Join-Path $ProjectDir "index.html") -Force

# 3. 复制额外文件（严谨: 只复制指定文件）
foreach ($f in $ExtraFiles) {
    if (Test-Path $f) {
        Copy-Item -Path $f -Destination $ProjectDir -Force
    } else {
        Write-Warning "文件不存在: $f"
    }
}

Write-Host ">>> 项目: $ProjectName" -ForegroundColor Cyan
Write-Host ">>> 文件列表:" -ForegroundColor Cyan
Get-ChildItem $ProjectDir | ForEach-Object {
    $size = '{0,10:N0}' -f $_.Length
    Write-Host "    $size  $($_.Name)"
}

# 4. 检查/创建 Cloudflare Pages 项目
$check = npx wrangler pages project list 2>&1 | Select-String $ProjectName
if (-not $check) {
    Write-Host ">>> 创建新项目..." -ForegroundColor Yellow
    npx wrangler pages project create $ProjectName --production-branch main 2>&1 | Out-Null
}

# 5. 部署
Write-Host ">>> 部署中..." -ForegroundColor Yellow
$result = npx wrangler pages deploy $ProjectDir --project-name=$ProjectName --commit-dirty=true 2>&1
$result | ForEach-Object { Write-Host $_ }

# 6. 提取 URL
$urlMatch = [regex]::Match($result, '(https://[a-f0-9]+\.' + [regex]::Escape($ProjectName) + '-\w+\.pages\.dev)')
if ($urlMatch.Success) {
    Write-Host "`n=== 上线: $($urlMatch.Value) ===" -ForegroundColor Green
} else {
    Write-Host "`n=== 上线: https://$ProjectName.pages.dev (等几秒生效) ===" -ForegroundColor Green
}
