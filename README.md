# SPK UPT PTKK — V6.0 (Excel-aligned, drill-down & what-if)

Paket upgrade mandiri dari V5.1.1 stabil + hotfix satu bobot; tidak memerlukan OpenCode. Formula X mengikuti `data/referensi/Penentuan Peserta Terbaik.xlsx` secara langsung. AHP–SAW tetap metode utama, dengan satu bobot acuan 20/12/4/4/4/56%. Bobot aktif hasil AHP dapat berbeda bila narasumber valid tersedia. Rekonstruksi acuan bukan penilaian asli narasumber.

## Lokal (PowerShell 5.1)
```powershell
Set-Location "$env:USERPROFILE\Downloads\SPK_UPT_PTKK_V6_FULL\SPK_UPT_PTKK_V6"
py -3 -m unittest discover -s tests -v
$env:SPK_PORT = '8060'
py -3 app.py --open
```
Database lokal baru otomatis dibuat. Jangan menyalin database SQLite versi lama langsung ke folder baru; jika ingin melestarikan perubahan lokal, gunakan proses migrasi terpisah dengan backup. Folder lama tetap tersedia.

## Vercel
Gunakan `DEPLOY_V6.ps1` dari folder proyek. Skrip menjalankan tes, membuat paket deployment allowlist, mengaitkan proyek lama, dry-run migrasi, deploy staged production, migrasi database dengan backup lokal, dan promosi setelah pemeriksaan login/runtime oleh pengguna. Tidak memerlukan proyek Neon baru atau environment variables baru. Simpan connection string Neon hanya melalui prompt tersembunyi. Migrasi harus berhasil sebelum domain production dipromosikan. Ada kemungkinan versi lama mengalami gangguan singkat selama pergantian sumber cloud; jalankan ketika sistem tidak sedang digunakan.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\DEPLOY_V6.ps1
```

Migrasi menolak perubahan nilai operator yang bertentangan dengan Excel, registrasi tambahan/hilang, atau source CSV tidak dikenal. **Jangan memaksa overwrite**. Data aktif dan workbook cloud diperbarui dalam transaksi, backup `private-backup/` berisi CSV, workbook, SQLite state dan revision sebelum perubahan. Narasumber, bukti dan log dipertahankan; evaluasi lama diarsipkan. Jika data atau bobot aktif berbeda dari snapshot, workbook tetap berlabel acuan dan UI memberi catatan. Gunakan ekspor input/matriks aktif untuk memperbarui Excel. Jangan melakukan rollback state tanpa pemeriksaan revision dan backup, karena dapat menghapus perubahan baru.

## Audit
Lihat `audit/AUDIT_V6.md` dan log tes. `data/master_v511_original.csv` merupakan sumber historis, bukan data aktif. Kolom `C*_0_100` pada master aktif adalah kolom legacy; X baru menggunakan `X_C1` sampai `X_C6`. Sumber Excel asli disimpan untuk audit lokal. File perhitungan terpisah berformula tersedia di `data/Perhitungan_AHP_SAW_150.xlsx`.

## Privasi
Folder induk berisi data peserta asli. Jangan upload folder induk, backup, workbook atau CSV ke GitHub/hosting publik. `tools/prepare_vercel.py` hanya mengemas kode aplikasi dan aset UI. Autentikasi, CSRF dan pengaturan Deployment Protection tetap dipertahankan. Gunakan password unik pribadi, bukan password yang pernah ditulis dalam percakapan.
