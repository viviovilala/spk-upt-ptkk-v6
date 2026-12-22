# Deploy SPK UPT PTKK V5 secara privat — Windows CMD

**Jangan deploy folder induk.** Data peserta dan workbook bersifat privat; pastikan izin UPT. Tidak ada domain live sampai perintah deploy berhasil. Vercel Functions bersifat stateless, jadi adapter Flask menyimpan snapshot SQLite dalam satu row PostgreSQL eksternal, dengan row lock untuk POST; /tmp hanya kerja sementara. Sesuai skala tugas 150 peserta, bukan aplikasi operasional berskala besar. Pengguna berbagi satu kredensial Basic Auth; belum ada RBAC, jangan bagikan akses sembarangan. Gunakan HTTPS dan password unik minimal 16 karakter. Jangan kirim kredensial ke chat, log, atau Git.

## A. Lokal
Ekstrak ZIP. Dari CMD, cari `where /r "%USERPROFILE%\Downloads" app.py`. Masuk ke folder V5 **yang berisi engine.py, store.py, data, tests, tools dan cloud** (bukan vercel-app).

```cmd
cd /d "%USERPROFILE%\Downloads\SPK_UPT_PTKK_V5_FULL\SPK_UPT_PTKK_V5"
py -3 -m unittest discover -s tests -v
py -3 app.py --open
```

## B. Siapkan deploy
Hentikan server lokal dengan Ctrl+C; tetap di root V5.

```cmd
node --version
npm --version
npm install -g vercel
vercel login
py -3 -m pip install "psycopg[binary]>=3.2,<4"
py -3 tools\prepare_vercel.py
cd vercel-app
vercel link
```

Pilih akun/team sendiri, buat project `spk-upt-ptkk-v5` atau hubungkan hanya project V5 yang dimaksud. Pilih Flask bila ditanya framework. Root directory `.`. Jangan hubungkan proyek lama yang tidak dimaksud. Jika `npm` belum ada, instal Node.js LTS; jika wheel psycopg tidak tersedia untuk Python 3.14, gunakan Python 3.12/3.13 untuk seed.

## C. PostgreSQL
Buka https://vercel.com/dashboard → proyek V5 → Storage / Integrations → Neon (Postgres) atau provider PostgreSQL lain. Buat database khusus V5; periksa harga/kuota sebelum menyetujui. Ambil connection string SSL (DATABASE_URL), simpan secara privat. Jangan gunakan database operasional UPT. Gunakan database/role khusus. Jika integrasi sudah menginjeksikan DATABASE_URL untuk Production, jangan membuat variabel duplikat. Jika belum:

```cmd
vercel env add DATABASE_URL production
```

Masukkan URL koneksi PostgreSQL langsung saat prompt. Kemudian:

```cmd
vercel env add SPK_ACCESS_USER production
vercel env add SPK_ACCESS_PASSWORD production
```

Isi username pilihan dan password unik panjang saat masing-masing prompt. Jangan mengetik nilai ke command line. Seed dari folder induk:

```cmd
cd ..
py -3 tools\seed_cloud.py
```

Masukkan URL PostgreSQL yang sama saat prompt tersembunyi. Jika sudah terisi, seed tidak menimpa data. Seed membuat 150 peserta dari master lokal yang bersih, bukan perubahan database V4. Backup dari cloud: `py -3 tools\seed_cloud.py --backup`. Simpan backup privat. Source CSV dan workbook tersimpan privat di DB. Tidak ada data peserta di folder deploy.

## D. Stage, uji, promote
```cmd
cd vercel-app
vercel deploy --prod --skip-domain
vercel ls
```

Salin URL deployment aktual dari terminal. Buka URL di browser, masukkan username/password. Jika Vercel Auth aktif, login akun Vercel terlebih dahulu. Cek Ringkasan: 150 peserta; bobot 20/12/4/4/4/56; PLC top score 0.9761077441077443. Cek 5 kelas, workbook, seluruh menu, ubah data uji lalu kembalikan (jangan mengubah sumber asli tanpa izin). Browser incognito tanpa kredensial harus mendapat 401 atau proteksi Vercel, bukan data. Endpoint /api/state dan /api/workbook juga harus terlindungi. Pastikan data yang diubah dapat dibaca kembali dari sesi browser baru sebelum menganggap persistence lulus.

Ganti `URL_DEPLOYMENT_AKTUAL` dengan URL yang benar, tanpa tanda placeholder:

```cmd
vercel inspect URL_DEPLOYMENT_AKTUAL
vercel promote URL_DEPLOYMENT_AKTUAL
vercel logs URL_DEPLOYMENT_AKTUAL
```

Jangan promote jika build gagal, status bukan READY, data/bobot salah atau akses terbuka. Pastikan alias production tetap terlindung. Deployment Vercel Auth bisa membatasi akses dosen; jangan menonaktifkan Basic Auth aplikasi. Bagikan kredensial hanya ke orang yang disetujui. Jangan menyatakan sudah deploy sebelum hasil aktual tersedia.

Untuk update source: dari root V5 `py -3 tools\prepare_vercel.py`, kemudian `cd vercel-app`, stage ulang, uji dan promote. Jangan seed ulang untuk update biasa. Jika schema/source berubah, backup lalu rencanakan migrasi terlebih dahulu.
