# Audit ulang SPK UPT PTKK — V5.1

## Ruang lingkup
Paket V5 asli dibuka, master dicocokkan kembali terhadap lima workbook praktik asli dan ekstrak 150 registrasi SQL yang dibundel. Tidak ada ekstraksi ulang database operasional atau konfirmasi instruktur. Perubahan V5.1 adalah redaksi antarmuka, identitas rilis, dan pengujian tambahan; versi perhitungan tetap 5.0 agar sidik jari data tidak berubah hanya karena redaksi.

## Perubahan
- Label bobot acuan: `Bobot acuan UPT (Skenario B) — 20/12/4/4/4/56%`.
- Label setelah input matriks asli: `Bobot hasil AHP narasumber`. CR ditampilkan sesuai sumber. CR rekonstruksi tetap dibedakan dari uji konsistensi penilaian asli.
- Banner SAW menyebut sumber bobot aktif, bukan klaim pengesahan. Kontrol bukti penilaian, validasi sumber, dan checklist kesiapan tidak dihapus.
- Sidebar menampilkan versi 5.1, aset diberi query versi, endpoint `/api/version` menunjukkan release dan bobot acuan. JavaScript memeriksa versi backend.
- Salinan `vercel-app` dibuat kembali dari kode terbaru. Tidak ada data pribadi, workbook, kredensial, database atau audit sumber di folder deploy.

## Hasil pemeriksaan aktual
| Pemeriksaan | Hasil |
|---|---|
| Registrasi SQL terhadap master | 150; 1.050 kolom numerik; 0 selisih |
| Komponen dan total praktik terhadap Excel asli | 1.800 angka; 0 selisih |
| Nama/sekolah terhadap Excel | 300 pemeriksaan; 0 selisih setelah normalisasi spasi |
| Master CSV | SHA-256 identik dengan master sebelumnya |
| Workbook | SHA-256 identik dengan workbook V5 |
| AHP | Normalisasi, bobot, consistency vector, CI/RI/CR, input Saaty dan penolakan CR tidak konsisten diuji |
| SAW | 150 skor dan peringkat, X/R/Y diverifikasi independen dengan pecahan eksak; maksimum selisih skor awal 2,2204460492503131e-16 |
| Sensitivitas | 120 skenario x 30 baris = 3.600 skor, ranking, perubahan ranking diuji dengan pecahan eksak; total bobot eksak 1 |
| Workbook vs backend | 150 baris cache formula, skor, rank, bobot, CR cocok dalam toleransi 1e-9 |
| Backend | 21 tes otomatis lulus |
| Browser | 8 menu, Chromium bridge, lebar 390px, nol JavaScript error |
| Cloud | Adapter penyimpanan, autentikasi helper, POST persistensi, token invalid dan workbook lulus lokal; belum koneksi PostgreSQL/Flask live |

## Hasil awal bobot B
| Kompetensi | Peringkat pertama | Skor |
|---|---|---:|
| PLC | 028-PLC-10-2026 | 0.9761077441077443 |
| TPTU | 022-TPTU-10-2026 | 0.9916417910447761 |
| FTGR | 031-FTGR-10-2026 | 0.9555555555555556 |
| VDGR | 012-VDGR-10-2026 | 0.9925925925925927 |
| TOTO | 027-TOTO-10-2026 | 0.9866666666666667 |

## Batasan akademik
Bobot B adalah acuan berdasarkan struktur penilaian yang diberikan pengguna, bukan matriks AHP asli. Rekonstruksi rasio menghasilkan CR mendekati 0 secara matematis dan mengandung rasio 14 di luar skala Saaty 1–9, sehingga bukan bukti penilaian asli. Untuk memenuhi C pada FP, masukkan matriks narasumber, uji konsistensi dan gunakan bobot hasil AHP. Terdapat 65 peserta dengan catatan sumber (identitas atau riwayat tes); angka tersedia, namun konfirmasi tetap diperlukan. Definisi dan skala termasuk transformasi C1 dan agregasi C2 perlu dasar yang disepakati. Bukti kasus, E4, laporan PDF, foto/wawancara, media presentasi, hitung ulang MS Excel Windows dan deployment live tidak dapat digantikan dengan hasil pengujian. Tidak ditemukan kesalahan hitung pada cakupan tes, bukan jaminan seluruh kondisi input di masa depan bebas kesalahan.

Log aktual di `audit/TEST_BACKEND_V51.log`, `audit/TEST_SOURCE_V51.log`, `audit/TEST_BROWSER_V51.log`, `audit/TEST_CLOUD_ADAPTER_V51.log`. Dokumen `AUDIT_FP_V5.md` tetap sebagai pemetaan A–H historis yang berlaku untuk fitur perhitungan.
