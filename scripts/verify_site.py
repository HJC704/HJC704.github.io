#!/usr/bin/env python3
"""Verify that the academic homepage is complete, offline, and accessible.

This verifier intentionally uses only Python's standard library.  It checks the
static files directly and then exercises the real page in a local headless
Chrome session through tests/browser-smoke.html.
"""

from __future__ import annotations

import contextlib
import html
from html.parser import HTMLParser
import http.server
from pathlib import Path, PurePosixPath
import re
import shutil
import socketserver
import subprocess
import sys
import threading
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
CV_PATH = ROOT / "assets/pdf/Jiacheng_CV.pdf"
CV_SHA256 = "1b1c88c76902a8683992d09f81983436817cf69514e890aebf2654c9809d52a1"
BIO = (
    "I am a 3rd-year undergraduate student in Computer Science at Boston "
    "University, advised by Prof. Wei-Lun (Harry) Chao."
)

PUBLICATIONS = {
    "AVA-Bench: Atomic Visual Ability Benchmark for Vision Foundation Models": {
        "venue": "CVPR 2026",
        "links": {
            "https://zheda-mai.github.io/AVA-Bench/",
            "https://arxiv.org/abs/2506.09082",
        },
        "authors": (
            "Zheda Mai|Arpita Chowdhury|Zihe Wang|Sooyoung Jeon|Lemeng Wang|"
            "Jiacheng Hou|Jihyung Kil|Wei-Lun Chao"
        ),
    },
    "BeetleFlow: An Integrative Deep Learning Pipeline for Beetle Image Processing": {
        "venue": "NeurIPS 2025 Workshop for Imageomics",
        "links": {"https://arxiv.org/abs/2511.00255"},
        "authors": (
            "Fangxun Liu|S M Rayeed|Samuel Stevens|Alyson East|Cheng Hsuan Chiang|"
            "Colin Lee|Daniel Yi|Junke Yang|Tejas Naik|Ziyi Wang|Connor Kilrain|"
            "Elijah H Buckwalter|Jiacheng Hou|Saul Ibaven Bueno|Shuheng Wang|"
            "Xinyue Ma|Yifan Liu|Zhiyuan Tao|Ziheng Zhang|Eric Sokol|Michael Belitz|"
            "Sydne Record|Charles V. Stewart|Wei-Lun Chao"
        ),
    },
    "Lessons and Open Questions from a Unified Study of Camera-Trap Species Recognition Over Time": {
        "venue": "ECCV 2026",
        "links": {"https://arxiv.org/abs/2603.20509"},
        "authors": (
            "Sooyoung Jeon|Hongjie Tian|Lemeng Wang|Zheda Mai|Vidhi Bakshi|"
            "Jiacheng Hou|Ping Zhang|Arpita Chowdhury|Jianyang Gu|Wei-Lun Chao"
        ),
    },
    "DiagHOI: A Diagnostic Benchmark for Human-Object Interaction Detection": {
        "venue": "CVPR 2026 Workshop",
        "links": {
            "https://openaccess.thecvf.com/content/CVPR2026W/SAUAFG/papers/"
            "Wang_DiagHOI_A_Diagnostic_Benchmark_for_Human-Object_Interaction_"
            "Detection_CVPRW_2026_paper.pdf",
            "https://florawlm.github.io/DiagHOI/",
        },
        "authors": (
            "Lemeng Wang|Qinqian Lei|Vidhi Bakshi|Daniel Yi|Yifan Liu|Jiacheng Hou|"
            "Asher Seng Hao|Zheda Mai|Wei-Lun Chao|Robby T. Tan|Bo Wang"
        ),
    },
}

REQUIRED_LINKS = {
    "assets/pdf/Jiacheng_CV.pdf",
    "https://scholar.google.com/citations?user=tnatYhQAAAAJ",
    "https://www.linkedin.com/in/jiacheng-hou-0416b2332",
    "https://github.com/HJC704",
    "mailto:houjc@bu.edu",
}

REQUIRED_RESEARCH = (
    "3D computer vision",
    "robust perception for autonomous driving",
    "vision and language",
    "AI for science (biology and ecology)",
)

FORBIDDEN_PATHS = (
    "_bibliography",
    "_books",
    "_config.yml",
    "_data",
    "_includes",
    "_layouts",
    "_news",
    "_pages",
    "_plugins",
    "_posts",
    "_projects",
    "_sass",
    "_scripts",
    ".devcontainer",
    "bin",
    "docker-compose.yml",
    "docker-compose-slim.yml",
    "Dockerfile",
    "Gemfile",
    "Gemfile.lock",
    "lighthouse_results",
    "node_modules",
    "package.json",
    "package-lock.json",
    "purgecss.config.js",
    "readme_preview",
    "requirements.txt",
)


def normalized_text(value: str) -> str:
    collapsed = " ".join(html.unescape(value).split())
    return re.sub(r"\s+([.,;:!?])", r"\1", collapsed)


class DocumentParser(HTMLParser):
    """Collect just enough structure for deterministic static verification."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.links: list[tuple[str, str, dict[str, str]]] = []
        self.meta_refreshes: list[str] = []
        self.publications: list[dict[str, str]] = []
        self.controls: dict[str, dict[str, str]] = {}
        self.elements: dict[str, tuple[str, dict[str, str]]] = {}
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {key: value or "" for key, value in attrs}
        element_id = attr.get("id")
        if element_id:
            self.ids.append(element_id)
            self.elements[element_id] = (tag, attr)
        if tag in {"a", "img", "script", "link", "source", "iframe"}:
            for name in ("href", "src", "srcset"):
                if attr.get(name):
                    self.links.append((tag, attr[name], attr))
        if tag == "meta" and attr.get("http-equiv", "").lower() == "refresh":
            self.meta_refreshes.append(attr.get("content", ""))
        if tag == "article" and "publication" in attr.get("class", "").split():
            self.publications.append(attr)
        if tag in {"button", "div"} and element_id:
            if tag == "button" or attr.get("role") == "button":
                self.controls[element_id] = attr

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)

    @property
    def text(self) -> str:
        return normalized_text(" ".join(self.text_parts))


class Checker:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.passes = 0

    def check(self, condition: bool, message: str) -> None:
        if condition:
            self.passes += 1
        else:
            self.failures.append(message)

    def equal(self, actual: object, expected: object, message: str) -> None:
        self.check(actual == expected, f"{message}: expected {expected!r}, got {actual!r}")


def parse_document(path: Path, checker: Checker) -> DocumentParser | None:
    if not path.is_file():
        checker.check(False, f"missing required HTML file: {path.relative_to(ROOT)}")
        return None
    parser = DocumentParser()
    try:
        parser.feed(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as error:
        checker.check(False, f"cannot parse {path.relative_to(ROOT)}: {error}")
        return None
    checker.equal(len(parser.ids), len(set(parser.ids)), f"IDs must be unique in {path.relative_to(ROOT)}")
    return parser


def local_target(source: Path, url: str) -> tuple[Path | None, str]:
    parsed = urlsplit(url)
    if parsed.scheme or parsed.netloc or url.startswith("//"):
        return None, parsed.fragment
    decoded = unquote(parsed.path)
    if not decoded:
        return source, parsed.fragment
    if decoded.startswith("/"):
        relative = PurePosixPath(decoded.lstrip("/"))
        target = ROOT.joinpath(*relative.parts)
    else:
        relative = PurePosixPath(decoded)
        target = source.parent.joinpath(*relative.parts)
    if decoded.endswith("/"):
        target = target / "index.html"
    return target.resolve(), parsed.fragment


def check_link_targets(path: Path, parser: DocumentParser, checker: Checker) -> None:
    for tag, url, attrs in parser.links:
        if url.startswith(("mailto:", "tel:", "data:")):
            continue
        parsed = urlsplit(url)
        runtime_resource = tag in {"img", "script", "source", "iframe"} or (
            tag == "link" and "stylesheet" in attrs.get("rel", "").split()
        )
        if parsed.scheme in {"http", "https"} or url.startswith("//"):
            checker.check(not runtime_resource, f"external runtime resource in {path.relative_to(ROOT)}: {url}")
            continue
        target, fragment = local_target(path, url)
        if target is None:
            continue
        checker.check(target.is_file(), f"broken local {tag} target in {path.relative_to(ROOT)}: {url}")
        if fragment and target.is_file() and target.suffix.lower() == ".html":
            target_parser = parse_document(target, checker)
            if target_parser:
                checker.check(fragment in target_parser.ids, f"missing fragment #{fragment} for {url}")


def check_homepage(checker: Checker) -> None:
    index = ROOT / "index.html"
    parser = parse_document(index, checker)
    if parser is None:
        return
    raw = index.read_text(encoding="utf-8")
    text = parser.text
    checker.check(
        any(
            tag == "link"
            and url == "data:,"
            and "icon" in attrs.get("rel", "").split()
            for tag, url, attrs in parser.links
        ),
        "homepage must suppress fallback favicon requests without another asset",
    )
    checker.check(
        '<meta name="description" content="Academic homepage of Jiacheng Hou.">' in raw,
        "meta description must remain neutral and avoid unsupported personal claims",
    )
    checker.check(BIO in text, "homepage bio must contain the approved sentence verbatim")
    checker.check("houjc@bu.edu" in text, "homepage must visibly show houjc@bu.edu")
    for phrase in REQUIRED_RESEARCH:
        checker.check(phrase in text, f"missing research direction: {phrase}")

    hrefs = [url for tag, url, _attrs in parser.links if tag == "a"]
    for required in REQUIRED_LINKS:
        checker.check(required in hrefs, f"missing primary link: {required}")
    primary_labels = re.findall(r'<a\b[^>]*class="[^"]*primary-link[^"]*"[^>]*>(.*?)</a>', raw, re.I | re.S)
    primary_labels = [normalized_text(re.sub(r"<[^>]+>", "", label)) for label in primary_labels]
    checker.equal(primary_labels, ["CV", "Scholar", "LinkedIn", "GitHub", "Email"], "primary link order")

    checker.equal(len(parser.publications), 4, "canonical publication count")
    found_titles = [item.get("data-title", "") for item in parser.publications]
    checker.equal(set(found_titles), set(PUBLICATIONS), "canonical publication titles")
    checker.equal(len(found_titles), len(set(found_titles)), "publication titles must not repeat")
    for item in parser.publications:
        title = item.get("data-title", "")
        if title not in PUBLICATIONS:
            continue
        expected = PUBLICATIONS[title]
        checker.equal(item.get("data-venue"), expected["venue"], f"venue for {title}")
        checker.equal(item.get("data-authors"), expected["authors"], f"full authors for {title}")
        article_id = item.get("id", "")
        match = re.search(
            rf'<article\b[^>]*\bid="{re.escape(article_id)}"[^>]*>(.*?)</article>',
            raw,
            re.I | re.S,
        )
        article_html = match.group(1) if match else ""
        for url in expected["links"]:
            checker.check(f'href="{url}"' in article_html, f"missing source link for {title}: {url}")
        checker.check(
            re.search(r'<strong\b[^>]*class="[^"]*author-highlight[^"]*"[^>]*>Jiacheng Hou</strong>', article_html) is not None,
            f"Jiacheng Hou must be highlighted for {title}",
        )

    for forbidden in (
        "Selected Publications",
        "Continually Adapt or Not (CAN)?",
        "A Study of Failure Modes",
    ):
        checker.check(forbidden not in raw, f"obsolete publication content remains: {forbidden}")

    for control_id, panel_id in (
        ("full-publications-toggle", "full-publications-panel"),
        ("miscellaneous-toggle", "miscellaneous-panel"),
    ):
        attrs = parser.controls.get(control_id, {})
        checker.equal(attrs.get("aria-expanded"), "false", f"{control_id} default aria-expanded")
        checker.equal(attrs.get("aria-controls"), panel_id, f"{control_id} aria-controls")
        panel = parser.elements.get(panel_id, ("", {}))[1]
        checker.check("hidden" in panel, f"{panel_id} must be hidden by default")

    author_toggles = [attrs for key, attrs in parser.controls.items() if key.startswith("authors-toggle-")]
    checker.equal(len(author_toggles), 4, "long author-list toggle count")
    for attrs in author_toggles:
        checker.equal(attrs.get("aria-expanded"), "false", "author toggle default aria-expanded")
        controlled = attrs.get("aria-controls", "")
        checker.check(controlled in parser.elements, f"author toggle has missing aria-controls target: {controlled}")
        if controlled in parser.elements:
            checker.check("hidden" in parser.elements[controlled][1], f"author list {controlled} must start hidden")

    check_link_targets(index, parser, checker)


def check_css(checker: Checker) -> None:
    stylesheet = ROOT / "assets/css/site.css"
    fonts = ROOT / "assets/fonts/lato.css"
    license_path = ROOT / "assets/fonts/OFL.txt"
    for path in (stylesheet, fonts, license_path):
        checker.check(path.is_file(), f"missing local style/font resource: {path.relative_to(ROOT)}")
    if not stylesheet.is_file() or not fonts.is_file():
        return
    css = stylesheet.read_text(encoding="utf-8")
    font_css = fonts.read_text(encoding="utf-8")
    compact = re.sub(r"\s+", " ", css)
    checks = {
        "760px content width": r"max-width:\s*760px",
        "60px page top whitespace": r"body\s*\{[^}]*padding:\s*60px\s+0\s+0",
        "16px body size": r"body\s*\{[^}]*font-size:\s*16px",
        "1.45 body line height": r"body\s*\{[^}]*line-height:\s*1\.45",
        "30px name": r"\.name\s*\{[^}]*font-size:\s*30px",
        "22px h2": r"h2\s*\{[^}]*font-size:\s*22px",
        "green links": r"a\s*\{[^}]*color:\s*rgb\(28,\s*145,\s*110\)",
        "20px spacing token": r"--spacing-unit:\s*20px",
        "30px section token": r"--section-gap:\s*30px",
        "75 percent bio": r"\.bio-content\s*\{[^}]*width:\s*75%",
        "25 percent portrait": r"\.bio-image\s*\{[^}]*width:\s*25%",
        "5px portrait radius": r"\.profile-photo\s*\{[^}]*border-radius:\s*5px",
        "580px breakpoint": r"@media\s*\([^)]*max-width:\s*580px",
        "30 percent mobile portrait": r"@media[\s\S]*?\.profile-photo\s*\{[^}]*width:\s*30%",
        "180px mobile portrait cap": r"@media[\s\S]*?\.profile-photo\s*\{[^}]*max-width:\s*180px",
        "26px mobile name": r"@media[\s\S]*?\.name\s*\{[^}]*font-size:\s*26px",
        "paper separators": r"\.publication\s*\+\s*\.publication\s*\{[^}]*border-top",
    }
    for label, pattern in checks.items():
        checker.check(re.search(pattern, compact, re.I) is not None, f"CSS contract missing: {label}")
    mobile_css = css[css.find("@media (max-width: 580px)") :]
    checker.check(
        re.search(r"body\s*\{[^}]*padding\s*:", mobile_css, re.I) is None,
        "mobile CSS must preserve the common 60px top whitespace",
    )
    checker.check("font-family: 'Lato'" in css or 'font-family: "Lato"' in css, "site CSS must use Lato")
    checker.check("http://" not in font_css and "https://" not in font_css, "font CSS must be fully local")
    for weight in (100, 300, 400, 700):
        checker.check(re.search(rf"font-weight:\s*{weight}\s*;", font_css) is not None, f"missing local Lato {weight}")
    checker.equal(font_css.count("data:font/woff2;base64,"), 4, "embedded local Lato font count")
    for css_path in (stylesheet, fonts):
        for raw_url in re.findall(r"url\(([^)]+)\)", css_path.read_text(encoding="utf-8"), re.I):
            url = raw_url.strip(" \t\r\n\"'")
            if url.startswith("data:"):
                continue
            checker.check(not url.startswith(("http:", "https:", "//")), f"external CSS resource in {css_path.relative_to(ROOT)}: {url}")
            target, _fragment = local_target(css_path, url)
            checker.check(bool(target and target.is_file()), f"broken CSS resource in {css_path.relative_to(ROOT)}: {url}")


def check_routes(checker: Checker) -> None:
    route_expectations = {
        ROOT / "publications/index.html": "/#full-publications",
        ROOT / "recipes/index.html": "/#miscellaneous",
        ROOT / "cv/index.html": "../assets/pdf/Jiacheng_CV.pdf",
    }
    for path, destination in route_expectations.items():
        parser = parse_document(path, checker)
        if parser is None:
            continue
        checker.check(
            any(
                tag == "link"
                and url == "data:,"
                and "icon" in attrs.get("rel", "").split()
                for tag, url, attrs in parser.links
            ),
            f"compatibility route {path.relative_to(ROOT)} must suppress fallback favicon requests",
        )
        checker.check(
            any(destination in refresh for refresh in parser.meta_refreshes),
            f"compatibility route {path.relative_to(ROOT)} must redirect to {destination}",
        )
        check_link_targets(path, parser, checker)


def check_content_and_docs(checker: Checker) -> None:
    index = ROOT / "index.html"
    if index.is_file():
        text = index.read_text(encoding="utf-8")
        for required in (
            "Perception System in SAE AutoDrive Competition II",
            "Undergraduate student majors in Computer Science Engineering",
            "Research Intern at",
            "Garlic Lobster",
            "Spicy Snow Crab",
            "Garlic Shrimp",
            "Pan-Seared Scallops",
            "Braised Chicken Rice",
            "https://www.instagram.com/jc15353/",
            "https://x.com/HouH51155",
        ):
            checker.check(required in text, f"missing migrated personal content: {required}")
        recipe_images = sorted((ROOT / "assets/img/recipes").glob("*")) if (ROOT / "assets/img/recipes").is_dir() else []
        checker.equal([item.name for item in recipe_images], [
            "chicken-rice.jpg",
            "lobster.jpg",
            "scallops.jpg",
            "shrimp.jpg",
            "snow_crab.jpg",
        ], "active recipe image set")

    readme = ROOT / "README.md"
    checker.check(readme.is_file(), "README.md is required")
    if readme.is_file():
        content = readme.read_text(encoding="utf-8")
        for required in (
            "python3 -m http.server 8000",
            "py -m http.server 8000",
            "http://localhost:8000",
            "offline",
            "index.html",
            "Jon Barron",
            "https://github.com/jonbarron/jonbarron.github.io",
            "personal use",
            "Link7808",
            "Lato",
            "OFL",
        ):
            checker.check(required.lower() in content.lower(), f"README missing: {required}")

    workflows = sorted((ROOT / ".github/workflows").glob("*")) if (ROOT / ".github/workflows").is_dir() else []
    workflow_files = [path for path in workflows if path.is_file()]
    checker.equal(len(workflow_files), 1, "GitHub workflow count")
    if len(workflow_files) == 1:
        content = workflow_files[0].read_text(encoding="utf-8")
        for required in ("actions/upload-pages-artifact", "actions/deploy-pages", "path: _site"):
            checker.check(required in content, f"Pages workflow missing: {required}")
        workflow_runtime = content.lower().replace(".nojekyll", "")
        checker.check("jekyll" not in workflow_runtime, "Pages workflow must not build with Jekyll")
        checker.check("npm" not in content.lower(), "Pages workflow must not use Node")
        checker.check("bundle" not in content.lower(), "Pages workflow must not use Ruby Bundler")
        checker.check("cp --parents" in content, "Pages workflow must stage an explicit deployable allowlist")

    for forbidden in FORBIDDEN_PATHS:
        checker.check(not (ROOT / forbidden).exists(), f"obsolete build/demo path remains: {forbidden}")

    if CV_PATH.is_file():
        import hashlib

        digest = hashlib.sha256(CV_PATH.read_bytes()).hexdigest()
        checker.equal(digest, CV_SHA256, "CV sha256 must remain byte-identical")
    else:
        checker.check(False, "missing original CV PDF")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *_args: object) -> None:
        pass


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


@contextlib.contextmanager
def local_server():
    handler = lambda *args, **kwargs: QuietHandler(*args, directory=str(ROOT), **kwargs)
    with ReusableTCPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join(timeout=2)


def check_browser(checker: Checker) -> None:
    smoke = ROOT / "tests/browser-smoke.html"
    if not smoke.is_file() or not (ROOT / "index.html").is_file():
        checker.check(False, "browser smoke prerequisites are missing")
        return
    chrome = next((shutil.which(name) for name in ("google-chrome", "chromium", "chromium-browser") if shutil.which(name)), None)
    checker.check(chrome is not None, "headless Chrome is required for interaction checks")
    if chrome is None:
        return
    with local_server() as port:
        result = subprocess.run(
            [
                chrome,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--hide-scrollbars",
                "--virtual-time-budget=5000",
                "--dump-dom",
                f"http://127.0.0.1:{port}/tests/browser-smoke.html",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    checker.equal(result.returncode, 0, "headless Chrome exit status")
    checker.check('data-status="pass"' in result.stdout, f"browser smoke failed: {normalized_text(result.stdout[-1500:])}")
    checker.check("SMOKE PASS" in result.stdout, "browser smoke did not report its completion marker")


def main() -> int:
    checker = Checker()
    check_homepage(checker)
    check_css(checker)
    check_routes(checker)
    check_content_and_docs(checker)
    for article in (ROOT / "blog").glob("*/index.html"):
        parser = parse_document(article, checker)
        if parser:
            check_link_targets(article, parser, checker)
    smoke_parser = parse_document(ROOT / "tests/browser-smoke.html", checker)
    if smoke_parser:
        check_link_targets(ROOT / "tests/browser-smoke.html", smoke_parser, checker)
    check_browser(checker)

    if checker.failures:
        print(f"VERIFY FAIL ({len(checker.failures)} failures, {checker.passes} checks passed)")
        for failure in checker.failures:
            print(f"- {failure}")
        return 1
    print(f"VERIFY PASS ({checker.passes} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
