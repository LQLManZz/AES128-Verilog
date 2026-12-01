"""The image window draws the files a run wrote, pixel for pixel, and opens only for a person."""

import sys

import numpy as np
import pytest
from PIL import Image

from host import cli, image_view
from host.cli import main

KEY = "00" * 16
IV = "cafebabefacedbaddecaf888"


def run_folder(tmp_path, size, decrypted=True):
    folder = tmp_path / "photo.png"
    folder.mkdir()
    picture = Image.linear_gradient("L").resize(size)
    picture.save(folder / "preview.png")
    Image.effect_noise(size, 64).save(folder / "cipher.png")
    if decrypted:
        picture.save(folder / "decrypted.png")
    return folder, np.asarray(picture)


def shown(folder, passed=True):
    return image_view.Shown("photo.png", folder, "300x200 gray8 | AES-128-GCM, 17 chunk", "PASS", passed)


def panels(canvas, size):
    width, height = size
    top = image_view._HEADER_HEIGHT + image_view._CAPTION_HEIGHT
    return [canvas[top:top + height, 8 + i * (width + 8):8 + i * (width + 8) + width] for i in range(3)]


def test_three_panels_hold_the_files_pixel_for_pixel(tmp_path):
    folder, original = run_folder(tmp_path, (300, 200))
    preview, _, decrypted = panels(image_view.compose(shown(folder)), (300, 200))
    assert (preview[:, :, 0] == original).all() and (decrypted[:, :, 1] == original).all()


@pytest.mark.parametrize("size, expected", [((512, 512), (512, 512)), ((64, 32), (256, 128)), ((1024, 512), (512, 256))])
def test_panels_keep_the_shape_and_only_scale_extreme_sizes(size, expected):
    assert image_view.panel_size(size)[0] == expected


def test_a_failed_image_shows_no_plaintext(tmp_path):
    folder, original = run_folder(tmp_path, (300, 200), decrypted=False)
    _, _, decrypted = panels(image_view.compose(shown(folder, passed=False)), (300, 200))
    assert not (decrypted[:, :, 0] == original).all()


@pytest.mark.parametrize("tty, options, opened", [(False, [], False), (True, [], True), (True, ["--no-window"], False)])
def test_the_window_opens_only_in_a_terminal(tmp_path, monkeypatch, tty, options, opened):
    Image.linear_gradient("L").resize((40, 40)).save(tmp_path / "photo.png")
    seen = []
    monkeypatch.setattr(cli, "show_images", seen.append)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: tty, raising=False)
    assert main(["--advanced", "image", str(tmp_path / "photo.png"), "--sim", "model", "--output-dir",
                 str(tmp_path / "output"), "--key", KEY, "--iv", IV, *options]) == 0
    assert bool(seen) == opened
    if opened:
        name, folder, detail, verdict, passed = seen[0][0]
        assert (name, detail, passed) == ("photo.png", "40x40 gray8 | AES-128-GCM, 7 chunk", True)
        assert verdict.startswith("PASS, 7/7 tag")
