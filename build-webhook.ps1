$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = '.\.venv\Scripts\python.exe'
$hooks = & $python -c "from pathlib import Path; import playwright; print(Path(playwright.__file__).parent / '_impl' / '__pyinstaller')"
if ($LASTEXITCODE) { throw 'Playwright not installed' }
& $python -m PyInstaller --noconfirm --onefile --windowed --noupx --name ThongBaoZalo-Webhook `
    --add-data "$PSScriptRoot\daily_notice_gui.qss:." --add-data "$PSScriptRoot\Code.gs:." `
    --hidden-import uvicorn.loops.asyncio --hidden-import uvicorn.protocols.http.h11_impl `
    --hidden-import uvicorn.lifespan.off --additional-hooks-dir $hooks `
    --specpath build --workpath build/webhook --distpath dist daily_notice_gui.py
if ($LASTEXITCODE) { throw 'Build failed' }
$cloudflared = '.\.zalo-bot\bin\cloudflared-2026.12.0.exe'
if ((Test-Path -LiteralPath $cloudflared) -and !(Test-Path -LiteralPath '.\dist\cloudflared.exe')) {
    Copy-Item -LiteralPath $cloudflared -Destination '.\dist\cloudflared.exe'
}
