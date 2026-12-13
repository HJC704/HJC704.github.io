# Jiacheng Hou — academic homepage

This repository is a hand-written academic website. It has no build step and no Ruby, Jekyll, Node, Docker, package-manager, CDN, analytics, or network dependency at runtime. After the repository has been downloaded, the site and its fonts work fully offline.

## Preview locally

From the repository root on macOS or Linux, run:

```sh
python3 -m http.server 8000
```

On Windows, run:

```powershell
py -m http.server 8000
```

Then open [http://localhost:8000](http://localhost:8000). The compatibility URLs `/publications/`, `/cv/`, and `/recipes/` work through the same local server.

## Edit content

- Edit biography, publications, news, the project, recipes, and social links in `index.html`.
- The interactive article lives in `blog/sae/`. Its images and CSV tables are local. Include any new assets in the Pages workflow allowlist.
- Edit presentation in `assets/css/site.css` and behavior in `assets/js/site.js`.
- Replace active images under `assets/img/` while keeping their file paths, or update the matching paths in `index.html`.
- The original CV lives at `assets/pdf/Jiacheng_CV.pdf`.
- The local Lato font definitions are in `assets/fonts/lato.css`; their SIL Open Font License is retained at `assets/fonts/OFL.txt`.

Run the standard-library verifier after changes:

```sh
python3 scripts/verify_site.py
```

## Design and source attribution

The compact academic-homepage layout is based on [Jon Barron's academic website source](https://github.com/jonbarron/jonbarron.github.io), whose README permits cloning for personal use, and follows the single-page template used by [Link7808](https://link7808.github.io/). Lato is distributed under the SIL OFL; see `assets/fonts/OFL.txt`. The repository's existing MIT notice remains in `LICENSE`.
