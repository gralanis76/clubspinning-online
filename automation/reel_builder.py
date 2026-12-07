"""Generador automático de Instagram Reels verticales 9:16 (1080x1920 MP4) con FFmpeg (stdlib-only).

Convierte las fotos reales del estudio en Plaza Kune + el guion de 4 escenas del tema
en un video MP4 H.264/AAC compatible 100% con Instagram Reels Graph API, listo para
servirse desde ``site/media-preview/<slug>-reel.mp4`` en Cloudflare.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
from typing import Any, Mapping, Sequence

from automation import AutomationError
from automation.config_loader import AppConfig, is_safe_identifier


class ReelBuildError(AutomationError, RuntimeError):
    """Error durante la generación del video MP4 vertical para Instagram Reels."""


DEFAULT_STUDIO_PHOTOS: tuple[str, ...] = (
    "ClubSpinning_Foto1.jpg",
    "Clase_Spinning.jpeg",
    "Entrada.jpeg",
    "PlazaKune.jpeg",
    "Spinning_Mensajes.jpeg",
)


@dataclass(frozen=True)
class ReelBuildResult:
    slug: str
    output_path: Path
    public_url: str
    duration_seconds: float
    size_bytes: int
    used_custom_audio: bool


def find_ffmpeg_executable() -> Path:
    """Localiza ffmpeg.exe en PATH o en rutas estándar de WinGet en Windows."""
    from_path = shutil.which("ffmpeg")
    if from_path:
        return Path(from_path)

    candidates: list[Path] = []
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        winget_link = Path(local_app) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
        candidates.append(winget_link)
        pkg_root = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if pkg_root.exists():
            candidates.extend(sorted(pkg_root.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe")))
            candidates.extend(sorted(pkg_root.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe")))

    candidates.extend(
        [
            Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
            Path(r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"),
        ]
    )
    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand
    raise ReelBuildError(
        "No se encontró 'ffmpeg'. Instálalo con: winget install --id Gyan.FFmpeg -e"
    )


def find_bold_font() -> Path:
    """Localiza una fuente TTF en negrita instalada en Windows/Linux para drawtext."""
    candidates = [
        Path(r"C:\Windows\Fonts\segoeuib.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
        Path(r"C:\Windows\Fonts\calibrib.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    raise ReelBuildError("No se encontró una fuente TTF válida para superponer texto en el Reel.")


def _ffmpeg_escape_path(path: Path) -> str:
    """Escapa rutas Windows (C:/...) para argumentos fontfile/textfile dentro de filtros FFmpeg."""
    posix = path.resolve().as_posix()
    return posix.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def _wrap_caption(text: str, width: int = 24, max_lines: int = 4) -> str:
    cleaned = " ".join(str(text or "").strip().split())
    if not cleaned:
        return ""
    lines = textwrap.wrap(cleaned, width=width, break_long_words=False, break_on_hyphens=False)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        if len(lines[-1]) > 3:
            lines[-1] = lines[-1].rstrip(" .,:;") + "..."
    return "\n".join(lines)


def _resolve_photo_files(site_dir: Path, slug: str) -> list[Path]:
    existing = [site_dir / name for name in DEFAULT_STUDIO_PHOTOS if (site_dir / name).exists()]
    if not existing:
        existing = sorted(
            p
            for p in site_dir.glob("*")
            if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg"} and "logo" not in p.name.lower()
        )
    if not existing:
        raise ReelBuildError(f"No se encontraron fotos reales del estudio (.jpg/.jpeg) en '{site_dir}'.")
    seed = sum(ord(ch) for ch in slug) % len(existing)
    rotated = existing[seed:] + existing[:seed]
    # Garantizar al menos 4 imágenes (ciclando si hubiera menos)
    return [rotated[i % len(rotated)] for i in range(4)]


def _extract_four_scene_texts(topic: Mapping[str, Any], config: AppConfig) -> list[tuple[str, str]]:
    """Devuelve 4 pares (etiqueta_superior, texto_central) para las 4 escenas del Reel."""
    video = topic.get("video") if isinstance(topic.get("video"), Mapping) else {}
    hook = str(video.get("hook_3s") or topic.get("titulo") or "Transforma tu día en 40 min").strip()
    escenas = video.get("guion_escenas") if isinstance(video.get("guion_escenas"), list) else []
    dm_kw = str(topic.get("dm_keyword") or "PRUEBA").strip().upper()
    studio = config.studio

    s2 = str(escenas[1].get("audio_texto") or "") if len(escenas) > 1 and isinstance(escenas[1], Mapping) else ""
    s3 = str(escenas[2].get("audio_texto") or "") if len(escenas) > 2 and isinstance(escenas[2], Mapping) else ""
    if not s2:
        secciones = topic.get("secciones") if isinstance(topic.get("secciones"), list) else []
        s2 = str(secciones[0].get("subtitulo") or studio.oferta_primera_clase) if secciones else studio.oferta_primera_clase
    if not s3:
        secciones = topic.get("secciones") if isinstance(topic.get("secciones"), list) else []
        s3 = str(secciones[1].get("subtitulo") or studio.horario) if len(secciones) > 1 else studio.horario

    return [
        ("CLUB SPINNING CUMBRES · PLAZA KUNE", _wrap_caption(hook, width=23, max_lines=4)),
        ("TIP DE TU COACH EN SALA", _wrap_caption(s2, width=24, max_lines=4)),
        (f"SOLO {studio.capacidad_bicis} BICIS · {studio.duracion_clase_min} MIN", _wrap_caption(s3, width=24, max_lines=4)),
        (
            "1RA CLASE MUESTRA GRATIS · $0 INSCRIPCIÓN",
            _wrap_caption(
                f"Envía {dm_kw} por DM o agenda por WhatsApp · Mañanas 6–9 AM y Tardes 6–8 PM",
                width=24,
                max_lines=4,
            ),
        ),
    ]


def prune_old_reels(media_dir: Path, *, keep_latest: int = 8) -> list[Path]:
    """Elimina Reels antiguos en site/media-preview/ para mantener ligero el repo GitHub."""
    if keep_latest < 1 or not media_dir.exists():
        return []
    reels = sorted(media_dir.glob("*-reel.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed: list[Path] = []
    for old in reels[keep_latest:]:
        try:
            old.unlink()
            removed.append(old)
        except OSError:
            pass
    return removed


def build_reel_mp4(
    topic: Mapping[str, Any],
    config: AppConfig,
    site_dir: Path,
    *,
    audio_dir: Path | None = None,
    scene_seconds: float = 4.5,
    keep_latest_reels: int = 8,
) -> ReelBuildResult:
    """Genera un Reel vertical 1080x1920 MP4 (H.264/AAC) en ``site_dir/media-preview/<slug>-reel.mp4``."""
    slug = str(topic.get("slug") or "").strip()
    if not is_safe_identifier(slug):
        raise ReelBuildError(f"Slug inválido para Reel: {slug!r}")

    ffmpeg_bin = find_ffmpeg_executable()
    font_path = find_bold_font()
    site_path = Path(site_dir)
    photos = _resolve_photo_files(site_path, slug)
    scenes = _extract_four_scene_texts(topic, config)

    media_dir = site_path / "media-preview"
    media_dir.mkdir(parents=True, exist_ok=True)
    output_path = media_dir / f"{slug}-reel.mp4"
    fps = 30
    frames_per_scene = max(60, int(round(scene_seconds * fps)))
    total_duration = round(scene_seconds * len(scenes), 2)

    # Buscar pista de audio opcional provista por el usuario (assets/audio/reel_bg.mp3)
    custom_audio: Path | None = None
    search_audio_dir = audio_dir or (site_path.parent / "assets" / "audio")
    if search_audio_dir.exists():
        for ext in ("*.mp3", "*.m4a", "*.wav"):
            found = sorted(search_audio_dir.glob(ext))
            if found:
                custom_audio = found[0]
                break

    font_esc = _ffmpeg_escape_path(font_path)
    dm_kw = str(topic.get("dm_keyword") or "PRUEBA").strip().upper()
    bottom_cta = f"PLAZA KUNE, CUMBRES · ENVÍA {dm_kw} POR DM"

    with tempfile.TemporaryDirectory(prefix="clubspinning_reel_") as tmp_str:
        tmp_dir = Path(tmp_str)
        clip_paths: list[Path] = []

        cta_txt_file = tmp_dir / "cta_bar.txt"
        cta_txt_file.write_text(bottom_cta, encoding="utf-8")
        cta_esc = _ffmpeg_escape_path(cta_txt_file)

        for idx, ((badge_text, main_text), photo) in enumerate(zip(scenes, photos)):
            badge_file = tmp_dir / f"badge_{idx}.txt"
            main_file = tmp_dir / f"main_{idx}.txt"
            badge_file.write_text(badge_text, encoding="utf-8")
            main_file.write_text(main_text, encoding="utf-8")

            badge_esc = _ffmpeg_escape_path(badge_file)
            main_esc = _ffmpeg_escape_path(main_file)
            clip_out = tmp_dir / f"scene_{idx}.mp4"

            # Escala a 1080x1920 vertical (cover), zoom Ken Burns suave, overlay oscuro legible + textos
            vf = (
                f"scale=1080:1920:force_original_aspect_ratio=increase,"
                f"crop=1080:1920,"
                f"zoompan=z='min(zoom+0.0008,1.10)':d={frames_per_scene}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps},"
                f"drawbox=x=0:y=0:w=1080:h=1920:color=black@0.38:t=fill,"
                f"drawbox=x=60:y=210:w=960:h=86:color=0x10b981@0.92:t=fill,"
                f"drawtext=fontfile='{font_esc}':textfile='{badge_esc}':fontcolor=0x04130b:"
                f"fontsize=32:x=(w-text_w)/2:y=236,"
                f"drawbox=x=60:y=780:w=960:h=460:color=0x07090e@0.76:t=fill,"
                f"drawtext=fontfile='{font_esc}':textfile='{main_esc}':fontcolor=white:"
                f"fontsize=56:line_spacing=18:x=(w-text_w)/2:y=835,"
                f"drawbox=x=60:y=1540:w=960:h=96:color=0x25d366@0.95:t=fill,"
                f"drawtext=fontfile='{font_esc}':textfile='{cta_esc}':fontcolor=0x03150b:"
                f"fontsize=34:x=(w-text_w)/2:y=1572,"
                f"format=yuv420p"
            )

            cmd_scene = [
                str(ffmpeg_bin),
                "-y",
                "-loop",
                "1",
                "-i",
                str(photo),
                "-vf",
                vf,
                "-t",
                f"{scene_seconds:.2f}",
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-color_range",
                "tv",
                "-an",
                str(clip_out),
            ]
            proc = subprocess.run(cmd_scene, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc.returncode != 0:
                raise ReelBuildError(f"FFmpeg falló en escena {idx + 1}: {proc.stderr[-500:]}")
            clip_paths.append(clip_out)

        concat_list = tmp_dir / "concat.txt"
        concat_lines = [f"file '{p.resolve().as_posix()}'" for p in clip_paths]
        concat_list.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

        tmp_final = tmp_dir / f"{slug}-reel.mp4"
        if custom_audio is not None:
            cmd_final = [
                str(ffmpeg_bin),
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-stream_loop",
                "-1",
                "-i",
                str(custom_audio),
                "-t",
                f"{total_duration:.2f}",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "libx264",
                "-profile:v",
                "high",
                "-level",
                "4.0",
                "-pix_fmt",
                "yuv420p",
                "-color_range",
                "tv",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-shortest",
                "-movflags",
                "+faststart",
                str(tmp_final),
            ]
        else:
            # Pulso electrónico rítmico suave a ~120 BPM (cumple requisito AAC estéreo de IG Reels)
            audio_expr = (
                "0.16*sin(2*PI*110*t)*exp(-5*mod(t,0.5))"
                "+0.06*sin(2*PI*220*t)"
                "+0.04*sin(2*PI*330*t)*(0.5+0.5*sin(2*PI*2*t))"
            )
            cmd_final = [
                str(ffmpeg_bin),
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-f",
                "lavfi",
                "-i",
                f"aevalsrc='{audio_expr}|{audio_expr}':s=44100:d={total_duration:.2f}",
                "-t",
                f"{total_duration:.2f}",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "libx264",
                "-profile:v",
                "high",
                "-level",
                "4.0",
                "-pix_fmt",
                "yuv420p",
                "-color_range",
                "tv",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-shortest",
                "-movflags",
                "+faststart",
                str(tmp_final),
            ]

        proc_final = subprocess.run(cmd_final, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc_final.returncode != 0:
            raise ReelBuildError(f"FFmpeg falló al ensamblar el Reel final: {proc_final.stderr[-500:]}")

        shutil.copy2(tmp_final, output_path)

    prune_old_reels(media_dir, keep_latest=keep_latest_reels)
    base_url = config.studio.sitio_web.rstrip("/")
    public_url = f"{base_url}/media-preview/{slug}-reel.mp4"
    return ReelBuildResult(
        slug=slug,
        output_path=output_path,
        public_url=public_url,
        duration_seconds=total_duration,
        size_bytes=output_path.stat().st_size,
        used_custom_audio=custom_audio is not None,
    )


__all__ = [
    "ReelBuildError",
    "ReelBuildResult",
    "build_reel_mp4",
    "find_bold_font",
    "find_ffmpeg_executable",
    "prune_old_reels",
]
