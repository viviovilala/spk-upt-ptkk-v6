# Windows PowerShell 5.1. No OpenCode. Existing project only.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location -LiteralPath $root
function Check-Native([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step gagal (exit $LASTEXITCODE). Deployment dihentikan." }
}
Write-Host '=== 1. Audit lokal dan paket deploy ===' -ForegroundColor Cyan
node --check static/app.js
Check-Native 'JavaScript syntax'
py -3 tools/prepare_vercel.py
Check-Native 'Prepare Vercel'
py -3 -m unittest discover -s tests -v
Check-Native 'Unit tests'
py -3 tools/check_cloud_adapter.py
Check-Native 'Cloud adapter offline'
py -3 -m pip install 'psycopg[binary]>=3.2,<4'
Check-Native 'PostgreSQL client'
Write-Host '=== 2. Validasi project yang sudah ada ===' -ForegroundColor Cyan
$oldLink = Join-Path $env:USERPROFILE 'Downloads\SPK_UPT_PTKK_V51_FULL\SPK_UPT_PTKK_V51\vercel-app\.vercel\project.json'
$deployFolder = Join-Path $root 'vercel-app'
$linkFolder = Join-Path $deployFolder '.vercel'
$linkFile = Join-Path $linkFolder 'project.json'
$expected = 'prj_kJXmvDyNAI87m1bX8eoVGczFxJab'
if (!(Test-Path -LiteralPath $linkFile) -and (Test-Path -LiteralPath $oldLink)) {
    $old = Get-Content -LiteralPath $oldLink -Raw | ConvertFrom-Json
    if ($old.projectId -eq $expected) {
        New-Item -Path $linkFolder -ItemType Directory -Force | Out-Null
        Copy-Item -LiteralPath $oldLink -Destination $linkFile -Force
    }
}
Set-Location -LiteralPath $deployFolder
if (!(Test-Path -LiteralPath $linkFile)) {
    vercel link --project vercel-appspk-upt-ptkk --scope viviovilalas-projects --yes
    Check-Native 'Vercel link'
}
$link = Get-Content -LiteralPath $linkFile -Raw | ConvertFrom-Json
if ($link.projectId -ne $expected) { throw 'Project ID salah. Jangan lanjut deploy.' }
Write-Host 'Project benar: vercel-appspk-upt-ptkk' -ForegroundColor Green
$previousDatabaseUrl = $env:DATABASE_URL
$enteredDatabaseUrl = $false
try {
    if ([string]::IsNullOrWhiteSpace($env:DATABASE_URL)) {
        $secret = Read-Host 'Paste connection string Neon yang sudah ada (input tersembunyi)' -AsSecureString
        try {
            $env:DATABASE_URL = (New-Object System.Management.Automation.PSCredential('database', $secret)).GetNetworkCredential().Password.Trim()
            $enteredDatabaseUrl = $true
        } finally { $secret.Dispose() }
    }
    if ($env:DATABASE_URL -notmatch '^postgres(ql)?://') { throw 'URL PostgreSQL tidak valid. Gunakan connection string dari Neon Console.' }
Write-Host '=== 3. Cek database tanpa mengubahnya ===' -ForegroundColor Cyan
Set-Location -LiteralPath $root
py -3 tools/upgrade_cloud.py
Check-Native 'Dry run migrasi'
Write-Host '=== 4. Deploy production staging (domain utama belum diganti) ===' -ForegroundColor Cyan
Set-Location -LiteralPath $deployFolder
vercel deploy --prod --skip-domain --force
Check-Native 'Vercel deployment'
$url = (Read-Host 'Salin URL Production BARU dari output Vercel').Trim().TrimEnd('/')
if ($url -notmatch '^https://vercel-appspk-upt-ptkk-[a-z0-9-]+-viviovilalas-projects\.vercel\.app$') { throw 'URL staging tidak cocok dengan proyek. Deployment tidak dipromosikan.' }
vercel inspect $url
Check-Native 'Inspect deployment'
Write-Host 'Pastikan status deployment READY sebelum melanjutkan.' -ForegroundColor Yellow
$confirm = Read-Host 'Ketik READY untuk menerapkan sinkronisasi Excel ke Neon (ada backup privat)'
if ($confirm -ne 'READY') { throw 'Migrasi belum dilakukan. Domain utama tidak diubah.' }
Write-Host '=== 5. Sinkronisasi data dan workbook pada Neon ===' -ForegroundColor Cyan
Set-Location -LiteralPath $root
py -3 tools/upgrade_cloud.py --apply
Check-Native 'Migrasi Neon'
Write-Host '=== 6. Uji runtime staging ===' -ForegroundColor Cyan
Start-Process $url
Write-Host 'Login dengan kredensial SPK yang telah ada. Periksa /api/version: build 6.0-restored-drill2, 150 peserta, drill-down, what-if, dan menu Kesiapan & pembanding.'
Write-Host "Cek juga $url/api/workbook-status (source_current dan workbook_current harus true)."
Write-Host 'Jika bobot AHP narasumber aktif, baseline_match dapat false walaupun source_current dan workbook_current true.'
Write-Host 'Jika gagal, JANGAN promosikan. Database cadangan ada di private-backup.' -ForegroundColor Yellow
$confirm = Read-Host 'Ketik PROMOTE hanya setelah login dan smoke test benar-benar berhasil'
if ($confirm -ne 'PROMOTE') { throw 'Deployment belum dipromosikan. Periksa staging dan backup privat.' }
Write-Host '=== 7. Aktifkan production ===' -ForegroundColor Cyan
Set-Location -LiteralPath $deployFolder
vercel promote $url
Check-Native 'Vercel promote'
vercel inspect https://vercel-appspk-upt-ptkk.vercel.app
Check-Native 'Inspect domain production'
Start-Process 'https://vercel-appspk-upt-ptkk.vercel.app'
Write-Host 'Production dipromosikan. Uji ulang domain utama melalui browser.' -ForegroundColor Green

} finally {
    if ($enteredDatabaseUrl) {
        if ([string]::IsNullOrEmpty($previousDatabaseUrl)) { Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue }
        else { $env:DATABASE_URL = $previousDatabaseUrl }
    }
}
