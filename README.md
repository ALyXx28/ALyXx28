<h1 align="center">Welcome Creator, I'm ALyXx28 👋</h1>

Mahasiswa **Sistem Informasi** yang sedang belajar membangun aplikasi nyata dengan **Java**. Saya lebih suka memahami *kenapa* dan *bagaimana* sesuatu bekerja daripada sekadar menghafal sintaks.

---

## 👨‍💻 Tentang Saya

- 🎓 Mahasiswa S1 Sistem Informasi
- 💻 Fokus belajar: pemrograman, algoritma, struktur data, basis data, dan pengembangan perangkat lunak
- 🎯 Tujuan: menjadi software developer yang kompeten, jujur, dan terus belajar
- 🌱 Sedang mendalami Java, JavaFX, dan MySQL lewat praktikum dan proyek kuliah

---

## 📚 Yang Sedang Saya Pelajari

| Bidang | Topik |
| --- | --- |
| Bahasa utama | Java 25, OOP |
| Desktop UI | JavaFX 27 |
| Build tool | Maven |
| Basis data | MySQL, SQL, JDBC |
| Tools | Git dan GitHub, Linux |
| Berikutnya | Struktur data, algoritma, JavaScript, API |

---

## 🛠️ Tech Stack

<p align="center">
  <img src="https://skillicons.dev/icons?i=php,laravel,html,css,tailwind,java,maven,mysql,git,github&perline=10" alt="Tech Stack" />
</p>

---

## 📊 GitHub Stats

<p align="center">
  <img src="https://streak-stats.demolab.com?user=ALyXx28&theme=dark&hide_border=true" alt="GitHub Streak" />
</p>

<p align="center">
 name: Generate Stats Cards

on:
  schedule:
    - cron: "0 0 * * *"
  workflow_dispatch:

permissions:
  contents: write

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Generate stats card
        uses: soulteary/github-readme-stats-action@v1.0.0
        with:
          card: stats
          options: 'username=${{ github.repository_owner }}&show_icons=true&theme=radical&hide_border=true'
          path: profile/stats.svg
          token: ${{ secrets.GITHUB_TOKEN }}

      - name: Generate top languages card
        uses: soulteary/github-readme-stats-action@v1.0.0
        with:
          card: top-langs
          options: 'username=${{ github.repository_owner }}&layout=compact&theme=radical&hide_border=true'
          path: profile/top-langs.svg
          token: ${{ secrets.GITHUB_TOKEN }}

      - name: Commit cards
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add profile/*.svg
          git diff --cached --quiet || git commit -m "Update stats cards"
          git push

</p>

---

## 📫 Hubungi Saya

- GitHub: [@ALyXx28](https://github.com/ALyXx28)

---

⭐ Masih dalam perjalanan belajar, dan akan terus bertambah.
