"""Pruebas del generador estático HTML SEO-first y despliegue Cloudflare Pages vía GitHub."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from automation.config_loader import load_config
from automation.publishers import (
    CloudflarePagesPublisher,
    LiveGuardError,
    PublishContext,
    verify_pages_live_guard,
)
from automation.site_builder import load_site_manifest


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(args: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "automation.cli", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def test_build_site_generates_valid_html_jsonld_sitemap_robots_and_headers(tmp_path: Path) -> None:
    site_dir = tmp_path / "site"
    proc = _run_cli(
        [
            "build-site",
            "--site-dir",
            str(site_dir),
            "--topics",
            "3",
            "--date",
            "2026-12-03",
        ]
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout

    blog_index = site_dir / "blog" / "index.html"
    sitemap = site_dir / "sitemap.xml"
    robots = site_dir / "robots.txt"
    headers = site_dir / "_headers"
    assert blog_index.exists()
    assert sitemap.exists()
    assert robots.exists()
    assert headers.exists()

    # Verificar robots.txt
    robots_text = robots.read_text(encoding="utf-8")
    assert "Sitemap: https://clubspinning.online/sitemap.xml" in robots_text

    # Verificar _headers de Cloudflare Pages
    headers_text = headers.read_text(encoding="utf-8")
    assert "Strict-Transport-Security" in headers_text
    assert "Cache-Control: public, max-age=31536000, immutable" in headers_text

    # Verificar sitemap.xml parseable y con 3 artículos
    root = ET.fromstring(sitemap.read_text(encoding="utf-8"))
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root.findall("s:url/s:loc", ns) if el.text]
    assert "https://clubspinning.online/" in locs
    assert "https://clubspinning.online/blog/" in locs
    article_locs = [u for u in locs if "/blog/" in u and not u.endswith("/blog/")]
    assert len(article_locs) == 3

    # Verificar JSON-LD, Open Graph, canonical y tamaño ligero en cada artículo generado
    posts = load_site_manifest(site_dir)
    assert len(posts) == 3
    for post in posts:
        art_file = site_dir / "blog" / post.slug / "index.html"
        assert art_file.exists()
        html_text = art_file.read_text(encoding="utf-8")
        assert f'<link rel="canonical" href="https://clubspinning.online/blog/{post.slug}/">' in html_text
        assert 'property="og:type" content="article"' in html_text
        assert 'property="og:image" content="https://clubspinning.online/' in html_text
        assert "wa.me/" in html_text
        ld_match = re.search(
            r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            html_text,
            flags=re.DOTALL,
        )
        assert ld_match is not None
        ld_data = json.loads(ld_match.group(1))
        types = {node.get("@type") for node in ld_data["@graph"]}
        assert {"ExerciseGym", "BlogPosting", "BreadcrumbList", "FAQPage"}.issubset(types)


def test_simulate_with_web_target_pages_builds_static_articles(tmp_path: Path) -> None:
    sim_dir = tmp_path / "sim_pages"
    proc = _run_cli(
        [
            "simulate",
            "--start-date",
            "2026-12-03",
            "--days",
            "7",
            "--web-target",
            "pages",
            "--out-dir",
            str(sim_dir),
        ]
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    summary = json.loads((sim_dir / "simulation_summary.json").read_text(encoding="utf-8"))
    assert summary["web_target"] == "pages"
    assert 2 <= summary["wp_articles_count"] <= 3

    sim_site = sim_dir / "site"
    posts = load_site_manifest(sim_site)
    assert len(posts) == summary["wp_articles_count"]
    assert (sim_site / "sitemap.xml").exists()
    assert (sim_site / "blog" / "index.html").exists()


def test_publish_pages_dry_run_and_live_guard(tmp_path: Path) -> None:
    site_dir = tmp_path / "site"
    out_dir = tmp_path / "outbox"
    state_file = tmp_path / "state" / "cadence_state.json"

    # Dry-run exitoso + idempotencia en segunda ejecución
    proc1 = _run_cli(
        [
            "publish-pages",
            "--date",
            "2026-12-03",
            "--dry-run",
            "--site-dir",
            str(site_dir),
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ]
    )
    assert proc1.returncode == 0, proc1.stderr + proc1.stdout
    assert "1 ejecutadas" in proc1.stdout
    assert len(load_site_manifest(site_dir)) == 1

    proc2 = _run_cli(
        [
            "publish-pages",
            "--date",
            "2026-12-03",
            "--dry-run",
            "--site-dir",
            str(site_dir),
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ]
    )
    assert proc2.returncode == 0, proc2.stderr + proc2.stdout
    assert "1 omitidas por idempotencia" in proc2.stdout

    # --live bloqueado sin ALLOW_LIVE_PUBLISH=true
    env_blocked = os.environ.copy()
    env_blocked["ALLOW_LIVE_PUBLISH"] = "false"
    proc_live = _run_cli(
        [
            "publish-pages",
            "--date",
            "2026-12-07",
            "--live",
            "--site-dir",
            str(site_dir),
            "--out-dir",
            str(out_dir),
            "--state-file",
            str(state_file),
        ],
        env=env_blocked,
    )
    assert proc_live.returncode == 1
    assert "ALLOW_LIVE_PUBLISH" in (proc_live.stderr + proc_live.stdout)


def test_pages_live_guard_rejects_unsafe_git_ref(tmp_path: Path) -> None:
    cfg = load_config(
        PROJECT_ROOT / "config",
        environ={
            "ALLOW_LIVE_PUBLISH": "true",
            "CF_PAGES_GIT_REMOTE": "--upload-pack=evil",
            "CF_PAGES_GIT_BRANCH": "main",
        },
    )
    ctx = PublishContext(config=cfg, out_dir=tmp_path, run_date="2026-12-03", live=True)
    with pytest.raises(LiveGuardError, match="git_remote"):
        verify_pages_live_guard(ctx)
    pub = CloudflarePagesPublisher(tmp_path / "site")
    assert pub.site_dir == tmp_path / "site"


def test_real_cumbres_site_directory_integrity() -> None:
    site_dir = PROJECT_ROOT / "site"
    index_html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert "Club Spinning Cumbres" in index_html
    assert 'rel="canonical" href="https://clubspinning.online/"' in index_html
    assert 'property="og:image"' in index_html
    assert '"@type": "ExerciseGym"' in index_html
    assert 'href="/blog/"' in index_html
    assert "data:image/jpeg;base64," not in index_html
    assert (site_dir / "logo-club-spinning.jpg").exists()
    assert (site_dir / "robots.txt").exists()
    assert (site_dir / "sitemap.xml").exists()
    assert (site_dir / "_headers").exists()
    assert (site_dir / "blog" / "index.html").exists()
