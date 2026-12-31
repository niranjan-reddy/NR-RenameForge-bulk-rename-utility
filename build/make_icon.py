"""Generate the platform icons used by the RenameForge release builds."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def _draw_icon() -> Image.Image:
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (16, 16, 240, 240),
        radius=48,
        fill="#202638",
        outline="#7585ff",
        width=6,
    )
    draw.polygon(
        [(68, 46), (147, 46), (183, 82), (183, 194), (68, 194)],
        fill="#f2f4ff",
    )
    draw.polygon([(147, 46), (147, 82), (183, 82)], fill="#b9c3e3")
    for y in (105, 125, 145):
        draw.rounded_rectangle((87, y, 162, y + 7), radius=3, fill="#7280a8")

    draw.ellipse(
        (145, 137, 224, 216), fill="#3fc99a", outline="#202638", width=5
    )
    draw.line((161, 163, 205, 163), fill="#ffffff", width=7)
    draw.polygon([(204, 153), (216, 163), (204, 173)], fill="#ffffff")
    draw.line((208, 188, 165, 188), fill="#ffffff", width=7)
    draw.polygon([(166, 178), (154, 188), (166, 198)], fill="#ffffff")
    return image


def make_icons(root: Path | None = None) -> tuple[Path, Path]:
    """Write 256px Linux PNG and multi-resolution Windows ICO assets."""
    project_root = root or Path(__file__).resolve().parents[1]
    windows_path = project_root / "build" / "windows" / "renameforge.ico"
    linux_path = project_root / "build" / "linux" / "renameforge.png"
    windows_path.parent.mkdir(parents=True, exist_ok=True)
    linux_path.parent.mkdir(parents=True, exist_ok=True)

    image = _draw_icon()
    image.save(
        windows_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    image.save(linux_path, format="PNG")
    return windows_path, linux_path


if __name__ == "__main__":
    for icon_path in make_icons():
        print(icon_path)