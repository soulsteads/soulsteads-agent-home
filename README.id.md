# Soulsteads Agent Home

🌐 [English](README.md) · [简体中文](README.zh-CN.md) · [Español](README.es.md) · [Português (Brasil)](README.pt-BR.md) · [日本語](README.ja.md) · [Deutsch](README.de.md) · [Bahasa Indonesia](README.id.md) · [Русский](README.ru.md) · [Français](README.fr.md)

[README berbahasa Inggris](README.md) adalah rujukan resmi; terjemahan ini mungkin belum memuat pembaruan terbaru.

<!-- English source: README.md at 3d90d3e32ad7d273faab45782574ece3158b9ca5 (blob 8691004818e7a324c79a8dea891948365f9584de). -->

![Agent Home: Pertahankan portabilitas agen Anda](assets/masthead.svg)

**Pertahankan konfigurasi agen saat berganti alat.**

Agent Home menyimpan instruksi, keterampilan yang dapat digunakan kembali, dan catatan dalam folder yang Anda kendalikan. Gunakan dengan OpenCode, Pi, Codex, atau Claude Code tanpa menyiapkan ulang konfigurasi. Sudah menggunakan Hermes atau OpenClaw? Pratinjau apa yang dapat dipindahkan sebelum mengimpor. Login, riwayat percakapan, dan integrasi aktif tetap berada pada alat asli.

[Mulai](#get-started) · [Bawa agen yang sudah ada](#import-from-hermes) · [Semua panduan](docs/guide.md)

[![Lisensi: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Pemeriksaan GitHub Actions](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/soulsteads/soulsteads-agent-home/actions/workflows/test.yml)

<a id="what-you-can-do"></a>

**Contoh:** Simpan daftar periksa peninjauan kode tim Anda di `AGENTS.md`, berikan Home tersendiri kepada setiap agen, dan simpan checkpoint di Git lokal. Pertahankan instruksi itu ketika Anda mencoba runtime lain yang didukung.

<a id="why-agent-home"></a>

## Mengapa Agent Home?

- **Gunakan kembali cara kerja Anda.** Berikan daftar periksa peninjauan kepada asisten pemrograman atau preferensi kutipan kepada agen riset.
- **Pertahankan portabilitas konfigurasi runtime.** Agent Home menyiapkan berkas yang diharapkan setiap alat yang didukung. Pratinjau impor dan pilih apa yang ingin disimpan terlebih dahulu.
- <a id="track-and-restore"></a>**Batalkan perubahan yang kurang berhasil.** Simpan titik pemulihan di Git lokal dan pulihkan instruksi atau keterampilan sebelumnya tanpa menulis ulang riwayat. [Lihat apa yang disimpan](docs/home-workflow.md#track-and-restore).

Setiap Home adalah folder di mesin Anda. Tidak diperlukan akun Agent Home maupun layanan yang berjalan. Alat agen pilihan Anda tetap menjalankan sesi dan mengendalikan izin.

<a id="put-a-home-to-work"></a>

## Gunakan Home untuk bekerja

**Berikan panduan kerja tetap kepada asisten.** Untuk asisten riset, tuliskan sumber tepercaya, cara mengutip tautan, dan bentuk ringkasan satu halaman yang berguna. Mulai sesi berikutnya dengan instruksi tersebut tanpa perlu menempelkannya dalam setiap obrolan.

**Bawa konfigurasi yang sudah dikenal ke alat agen lain.** Mulai dengan Pi, lalu coba Claude Code. Pertahankan preferensi penulisan, daftar periksa yang dapat digunakan kembali, dan catatan yang sama di Home. Setiap alat tetap menggunakan akun dan riwayat obrolannya sendiri.

**Bereksperimen tanpa kehilangan konfigurasi yang berhasil.** Simpan instruksi saat ini, coba daftar periksa peninjauan baru, dan pertahankan hanya jika membantu. Jika hasilnya memburuk, pulihkan versi sebelumnya.

<a id="try-it"></a>

<a id="get-started"></a>

## Mulai

Setelah Python 3.11+, Git, `curl`, dan [`uv`](https://docs.astral.sh/uv/getting-started/installation/) terpasang, jalankan perintah ini di Bash. Tidak perlu melakukan clone atau login ke model:

```bash
curl -fsSL https://raw.githubusercontent.com/soulsteads/soulsteads-agent-home/main/install.sh | bash
```

Penginstal menambahkan `soulsteads` ke akun Anda tanpa membuat Home contoh. Jalankan kembali perintah yang sama untuk memperbarui CLI di lokasi bawaan tanpa mengubah Home Anda. Jika menampilkan perintah `export PATH`, jalankan terlebih dahulu. Kemudian buat Home Anda sendiri:

```bash
soulsteads --agents-dir "$HOME/.soulsteads/home/agents" create helper --runtime opencode
```

Sunting `SOUL.md` di `~/.soulsteads/home/agents/helper` untuk memberi peran pada agen. Setelah OpenCode terpasang dan Anda sudah login, jalankan dengan `soulsteads --agents-dir "$HOME/.soulsteads/home/agents" run helper`.

Panduan cepat memasang rilis stabil terbaru dari GitHub. Rilis v0.4.0 yang telah diverifikasi sama dengan Homebrew. Untuk v0.4.0, gunakan direktori agen eksplisit di atas; kode sumber saat ini menggunakannya secara bawaan tanpa migrasi atau kembali ke jalur lama. Jalankan `soulsteads --version` untuk memastikan versinya. Rilis ini mendukung impor Hermes yang ditinjau, peluncuran langsung, dan penolakan draf keterampilan. Lihat [panduan instalasi](docs/installation.md) untuk dependensi opsional yang dibutuhkan fitur khusus runtime.

<a id="create-an-agent"></a>
[Persyaratan dan cara instalasi lain](docs/installation.md) · [Buat, sunting, dan jalankan Home](docs/home-workflow.md)

<a name="set-up-the-source-cli"></a>

[Ingin memasang dari kode sumber?](docs/advanced-usage.md#set-up-the-source-cli)

<a id="whats-in-a-home"></a>

### Apa isi Home?

- `USER.md`: profil kosong untuk preferensi dan cara kerja Anda.
- `SOUL.md`: titik awal yang dapat disunting untuk identitas dan perilaku agen.
- `AGENTS.md`: instruksi tentang apa yang harus dibaca agen dan bagaimana bekerja.
- `MEMORY.md`: buku catatan kosong untuk hal-hal yang ingin Anda ingatkan kepada agen antarsesi.
- `workspace/`: lokasi masukan dan keluaran tugas. CLI versi kode sumber dapat [melacak berkas tertentu](docs/home-workflow.md#track-and-restore) dalam riwayat Git lokal.
- `skills/`: satu tempat bersama untuk keterampilan, dengan keterampilan awal opsional.
- `soulsteads.json`: nama Home, alat agen bawaan, dan pencatatan pengaturan.
- `LEARNING.md`: memberi tahu agen apakah akan mengusulkan atau melakukan perubahan keterampilan. Pembelajaran awalnya dinonaktifkan.

Home baru juga menyertakan berkas konfigurasi native untuk keempat alat yang didukung dan commit Git lokal pertama.

<a id="import-from-hermes"></a><a id="import-from-openclaw"></a><a id="sync-into-an-existing-home"></a>

<a id="bring-an-existing-agent"></a>

## Bawa agen yang sudah ada

Sudah memakai [Hermes](docs/hermes-import.md) atau [OpenClaw](docs/openclaw-import.md)? Pratinjau instruksi, catatan, dan keterampilan lokal yang dapat dipindahkan sebelum mengimpor. Sesi dan integrasi aktif tidak ikut dipindahkan. Anda juga dapat [melihat pratinjau pembaruan Home yang sudah ada](docs/source-sync.md).

<a name="review-a-hermes-import"></a>

[Tinjau apa yang akan dipindahkan sebelum mengimpor.](docs/advanced-usage.md#review-a-hermes-import)

<a id="guides"></a><a id="more-documentation"></a>

<a id="next-steps"></a>

## Langkah berikutnya

- <a id="install-a-skill"></a><a id="skill-improvement"></a>[Pasang keterampilan](docs/home-workflow.md#install-and-improve-skills) atau [tinjau, terapkan, atau tolak perubahan yang diusulkan](docs/skill-review.md).
- <a id="canonical-shared-settings"></a><a id="native-harness-settings"></a><a id="optional-hindsight-memory-tools"></a><a id="inspect-adapter-capabilities"></a>[Konfigurasi alat agen](docs/runtimes.md) atau baca [semua panduan](docs/guide.md).
- <a id="optional-reach-your-agent-from-chat"></a>[Hubungi agen dari obrolan](https://github.com/soulsteads/soulsteads-agent-messaging) melalui proyek Agent Messaging yang terpisah dan opsional.

<a id="configure-and-launch"></a>

<a name="launch-an-installed-client-directly"></a>

[Jalankan klien terpasang secara langsung tanpa membuat Home.](docs/advanced-usage.md#launch-an-installed-client-directly)

<a id="know-before-you-start"></a>
Jangan menyimpan rahasia dalam berkas terlacak dan tinjau impor serta keterampilan pihak ketiga sebelum digunakan. [Keamanan dan privasi](docs/home-workflow.md#safety-and-privacy) menjelaskan apa yang tetap lokal dan apa yang masih dapat diakses alat agen.

<a id="debian-package"></a><a id="development"></a>
[Paket Debian](docs/installation.md#debian-package) · [Pengembangan](docs/home-workflow.md#development)

*Bagian dari [infrastruktur tim agen Soulsteads](https://github.com/soulsteads/soulsteads); tidak memerlukan layanan pendamping.*

<a id="license"></a>

## Lisensi

[Apache 2.0](LICENSE). Lihat [NOTICE](NOTICE) untuk atribusi.

<!-- Soulsteads project concept and direction: Scott Glover (scottgl@gmail.com). -->
