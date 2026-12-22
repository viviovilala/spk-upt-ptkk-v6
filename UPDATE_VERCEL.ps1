# Windows PowerShell 5.1. Use only with an already synchronized V6 database.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Check-Native([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step gagal (exit $LASTEXITCODE)." }
}
node --check static/app.js
Check-Native 'JavaScript'
py -3 tools/prepare_vercel.py
Check-Native 'Prepare Vercel'
py -3 -m unittest discover -s tests -v
Check-Native 'Unit tests'
py -3 tools/check_cloud_adapter.py
Check-Native 'Cloud adapter offline'
Set-Location -LiteralPath (Join-Path $PSScriptRoot 'vercel-app')
$expected = 'prj_kJXmvDyNAI87m1bX8eoVGczFxJab'
if (!(Test-Path -LiteralPath '.vercel\project.json')) {
    vercel link --project vercel-appspk-upt-ptkk --scope viviovilalas-projects --yes
    Check-Native 'Vercel link'
}
$link = Get-Content -LiteralPath '.vercel\project.json' -Raw | ConvertFrom-Json
if ($link.projectId -ne $expected) { throw 'Project ID salah. Deployment dihentikan.' }
Write-Host 'Project benar: vercel-appspk-upt-ptkk. Database tidak diubah oleh script update.' -ForegroundColor Green
vercel deploy --prod --skip-domain --force
Check-Native 'Deploy staging'
$url = (Read-Host 'Salin URL deployment BARU dari output Vercel').Trim().TrimEnd('/')
if ($url -notmatch '^https://vercel-appspk-upt-ptkk-[a-z0-9-]+-viviovilalas-projects\.vercel\.app$') { throw 'URL staging tidak cocok.' }
vercel inspect $url
Check-Native 'Inspect deployment'
Start-Process "$url/api/version"
Start-Process "$url/api/workbook-status"
Start-Process $url
Write-Host 'Pastikan deployment READY; login dengan akses SPK yang sudah ada.'
Write-Host 'api/version: build harus 6.0-restored-drill2.'
Write-Host 'api/workbook-status: source_current dan workbook_current harus true. baseline_match hanya true jika input dan bobot masih sesuai snapshot awal.'
Write-Host 'Jika source_current atau workbook_current false, hentikan update dan jalankan DEPLOY_V6.ps1 untuk sinkronisasi Neon. Jangan reseed.' -ForegroundColor Yellow
Write-Host 'Uji perubahan kompetensi, pilihan peserta, detail kriteria dan what-if sebelum promosi.'
if ((Read-Host 'Ketik PROMOTE hanya jika seluruh pemeriksaan staging lulus') -ne 'PROMOTE') { throw 'Tidak dipromosikan; domain production tidak berubah.' }
vercel promote $url --scope viviovilalas-projects
Check-Native 'Promote production'
vercel inspect https://vercel-appspk-upt-ptkk.vercel.app
Check-Native 'Inspect production'
Start-Process 'https://vercel-appspk-upt-ptkk.vercel.app/api/version'
Start-Process 'https://vercel-appspk-upt-ptkk.vercel.app'
