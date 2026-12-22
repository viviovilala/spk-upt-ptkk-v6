# Audit FP SPK — V5

Dasar: panduan FP SPK 2026 A–H; dokumen rancangan penilaian UPT bagian 5.1–5.4, Skenario B. Dokumen rancangan SAW–WP bukan pengganti ketentuan FP AHP + satu metode ranking. Data dan rumus konversi V4 dipertahankan.

| Ketentuan | Implementasi / status |
|---|---|
| A, C | AHP → SAW, 15 pasangan per narasumber, agregasi geometric mean, uji CR individu & gabungan ≤0,10. Bobot acuan tidak dianggap hasil AHP. |
| B1–B3 | Kasus UPT PTKK; keunikan dan kebutuhan nyata wajib dibuktikan kelompok. |
| B4–B6 | 150 alternatif, 30 per kelas, enam kriteria benefit, skala dan rubrik; 65 catatan sumber perlu konfirmasi. |
| D1–D3 | CRUD, perhitungan otomatis, matriks AHP dan SAW lengkap, ekspor CSV dan pembanding Excel. Platform bebas. |
| E1–E4 | Analisis terbaik/terendah, kontribusi, sensitivitas, form kesesuaian instruktur. Analisis dan bukti nyata tetap perlu dikerjakan. |
| F | Workbook awal tersedia; laporan, screenshot aktual, kesimpulan, referensi, foto dan hasil wawancara wajib dilengkapi. |
| G–H | Demo, presentasi dan penilaian individual tetap harus dilaksanakan. |

Bobot acuan B: .20,.12,.04,.04,.04,.56; total 1. Dasar: 80% praktik × 30% sikap =24%; 6 indikator setara @4%; C2 terdiri dari 3 indikator. 80%×70%=56% keterampilan. Ini asumsi sumber rancangan yang masih memerlukan pengesahan. AHP lama tidak digunakan sebagai acuan. Matriks rasio B adalah demonstrasi matematis, bukan skala Saaty sah (56/4=14>9). CR rekonstruksi bukan bukti penilaian. Input narasumber sebenarnya menentukan bobot aktif; jika tidak konsisten, SAW diblokir. Tanpa matriks asli hasil masih sementara.

Hasil baseline:
| Kelas | Registrasi top 1 | Skor B | Perubahan rank A→B | Stabilitas top set (24 skenario) |
|---|---|---:|---:|---:|
| PLC | 028-PLC-10-2026 | 0.9761077441077443 | 7 | 24 |
| TPTU | 022-TPTU-10-2026 | 0.9916417910447761 | 7 | 24 |
| FTGR | 031-FTGR-10-2026 | 0.9555555555555556 | 0 | 24 |
| VDGR | 012-VDGR-10-2026 | 0.9925925925925927 | 0 | 24 |
| TOTO | 027-TOTO-10-2026 | 0.9866666666666667 | 4 | 24 |

Pengujian aktual: 18 tes backend termasuk hasil cache workbook 150 baris, uji sumber lima Excel + ekstrak SQL, sintaks JS, serta uji adapter cloud tanpa DB eksternal (autentikasi helper, CRUD dan persistence round-trip, token salah ditolak). Log di audit/. Pengujian browser V4 adalah historis, bukan bukti V5. Tidak ada pengujian Vercel production atau koneksi PostgreSQL live. Tidak ada URL live yang diklaim. Workbook perlu hitung ulang di Microsoft Excel bila input berubah. Jangan mengubah data sumber atau merekayasa matriks AHP.

Vercel: aplikasi Flask serverless, database PostgreSQL privat menyimpan snapshot SQLite serializable melalui row lock, bukan SQLite yang hidup di /tmp. Hanya kode dalam vercel-app diunggah; dataset dan workbook diinisialisasi secara privat dengan tools/seed_cloud.py. Basic authentication melalui HTTPS + token untuk POST; belum RBAC/multiuser, tidak untuk skala operasional besar. Gunakan hanya akses terbatas dengan izin pemilik data. Rujuk DEPLOY_VERCEL.md.
