param([string]$DistPath = 'dist')

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $root
try {
    $python = '.\.venv\Scripts\python.exe'
    $hooks = & $python -c "from pathlib import Path; import playwright; print(Path(playwright.__file__).parent / '_impl' / '__pyinstaller')"
    if ($LASTEXITCODE) { throw 'Playwright not installed' }
    & $python -m PyInstaller --noconfirm --onefile --windowed --noupx --name ThongBaoZalo-Webhook `
        --paths $root --add-data "$root\zalo_bot\ui\main_window.qss:zalo_bot/ui" `
        --add-data "$root\apps-script\Code.gs:apps-script" `
        --add-data "$root\apps-script\ZaloSidebar.gs:apps-script" `
        --hidden-import uvicorn.loops.asyncio --hidden-import uvicorn.protocols.http.h11_impl `
        --hidden-import uvicorn.lifespan.off --additional-hooks-dir $hooks `
        --specpath build --workpath build/webhook --distpath $DistPath zalo_bot\__main__.py
    if ($LASTEXITCODE) { throw 'Build failed' }

    $cloudflared = '.\.zalo-bot\bin\cloudflared-2026.12.0.exe'
    $destination = Join-Path $DistPath 'cloudflared.exe'
    if ((Test-Path -LiteralPath $cloudflared) -and !(Test-Path -LiteralPath $destination)) {
        Copy-Item -LiteralPath $cloudflared -Destination $destination
    }
} finally {
    Pop-Location
}
