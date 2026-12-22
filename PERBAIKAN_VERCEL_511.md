# Patch Cloud 5.1.1 — SPK UPT PTKK

## Temuan
Deployment production READY, tetapi HTTP GET / menghasilkan 503. Nama DATABASE_URL, SPK_ACCESS_USER dan SPK_ACCESS_PASSWORD tersedia di project. Nilai rahasia dan environment runtime aktual tidak dibaca. V5.1 menyatukan kondisi kosong/username invalid/password pendek/database kosong sehingga penyebab pasti tidak diketahui. Daftar file deployment Vercel tidak menampilkan tiga aset antarmuka; belum membuktikan aset tidak ada di bundle akhir. Aset sekarang juga dikemas sebagai modul Python untuk mengurangi risiko tersebut.

## Perbaikan
- Diagnostik konfigurasi aman `SPK_CONFIG`, hanya kode kondisi; tidak mencetak nilai, panjang rahasia, URL atau data siswa.
- Autentikasi tetap fail-closed, password minimal 16 karakter; Basic Auth, CSRF, security headers dan kontrol akses API/unduhan dipertahankan.
- HTML, JS, CSS asli dikemas di web_assets.py (aset dikompresi, tidak ada CSV/database/workbook di deploy).
- Kode kegagalan database terpisah; `seed_cloud.py --check` memeriksa koneksi, integritas SQLite dan jumlah peserta tanpa mengubah data.
- Algoritma AHP–SAW, bobot acuan, master dan workbook tidak berubah. Backend lokal tetap berlabel 5.1; diagnostik cloud berlabel 5.1.1.

## Terapkan patch pada Windows PowerShell 5.1
Unduh ZIP PATCH_CLOUD_SPK_V511.zip ke Downloads. Hentikan proses server lokal bila perlu. Jalankan:

```powershell
$root = "$env:USERPROFILE\Downloads\SPK_UPT_PTKK_V51_FULL\SPK_UPT_PTKK_V51"
Set-Location -LiteralPath $root
Expand-Archive -LiteralPath "$env:USERPROFILE\Downloads\PATCH_CLOUD_SPK_V511.zip" -DestinationPath $root -Force
py -3 tools\prepare_vercel.py
if ($LASTEXITCODE -eq 0) { py -3 -m unittest discover -s tests -v }
```
Patch tidak membawa .vercel, .env atau database sehingga link dan konfigurasi proyek lama dipertahankan. Jangan deploy folder induk. Jika folder/ZIP berbeda, sesuaikan path. Verifikasi 28 tes OK.

## Periksa penyimpanan (opsional seed bila belum ada)
```powershell
py -3 -m pip install "psycopg[binary]>=3.2,<4"
py -3 tools\seed_cloud.py --check
```
Masukkan URL Neon asli dari Quickstart (hanya nilai postgresql://..., bukan DATABASE_URL=). Jangan bagikan URL. Jika tabel/row belum ada, dan izin penyimpanan cloud telah diperoleh, jalankan `py -3 tools\seed_cloud.py`, lalu ulangi --check. Seed tidak menimpa row yang ada. Jumlah awal 150. Jangan seed ke database operasional UPT. Periksa semua kelas masing-masing 30 pada data awal.

## Deploy ulang
```powershell
Set-Location "$root\vercel-app"
vercel env ls
vercel deploy --prod --skip-domain --force
```
Pakai URL baru. Jika `SPK_CONFIG`, ikuti `issues`: CFG_USER_MISSING/INVALID (isi username admin_spk, tanpa titik dua/spasi tepi); CFG_PASSWORD_MISSING/SHORT/INVALID (password unik 24+ karakter tanpa newline); CFG_DATABASE_MISSING/FORMAT (pastikan DATABASE_URL Neon Production benar, dimulai postgresql://). Gunakan Dashboard Environment Variables untuk edit atau `vercel env add NAMA --environment production --force --type secret` sesuai bantuan CLI. Jangan masukkan nilai rahasia di command line/chat. Setiap perubahan environment membutuhkan deployment baru. Jangan matikan Vercel Authentication atau Basic Auth.

Jika login berhasil tapi API 503: DB_NOT_INITIALIZED berarti seed belum ada atau database yang dipilih berbeda; DB_PERMISSION berarti role tidak memiliki hak yang dibutuhkan; DB_AUTH berarti kredensial database tidak sesuai; DB_UNAVAILABLE berarti perlu menelusuri koneksi/driver melalui runtime logs. Pastikan username/password aplikasi sama dengan konfigurasi. Uji 150 peserta, 5 kompetensi dan bobot 20/12/4/4/4/56. Promosikan hanya setelah uji online dan akses tanpa kredensial ditolak.

## Bukti dan batasan
28 unittest lulus (21 sebelumnya + 7 regresi cloud config, auth, asset, error mapping). py_compile lulus. Perhitungan independen 150 skor, 120 skenario (3600 skor) lulus; master, workbook, engine, store, review dan app lokal identik dengan V5.1. Flask/psycopg belum terpasang di lingkungan audit ini sehingga HTTP adapter Flask dan koneksi Neon produksi patch belum diuji langsung. Tidak ada perubahan env/deployment di akun Vercel yang dilakukan oleh patch sampai pengguna menjalankan CLI. Penyebab runtime tepat akan terlihat setelah menjalankan patch. Tidak ada pengesahan bobot baru atau perubahan data asli.
