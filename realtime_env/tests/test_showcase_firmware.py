from host import links, run_log
from host.showcase import frame, metrics, scene_firmware


def make():
    counters = metrics.Counters()
    return scene_firmware.FirmwareScene(links.ModelChannel(), counters, image_bytes=2400), counters


def test_genuine_update_installs():
    scene, _ = make()
    assert scene.on_key("u") == "Đã cài 1.2.0" and scene.installed == scene_firmware.NEW


def test_a_modified_byte_is_refused_at_its_chunk():
    scene, counters = make()
    assert scene.on_key("f") == "IP từ chối chunk 5: giữ 1.1.0"
    assert scene.installed == scene_firmware.OLD and counters.blocked == {"fw_modified": 1}


def test_a_downgrade_is_refused_although_every_tag_passes():
    scene, counters = make()
    scene.on_key("u")
    assert scene.on_key("r") == "Tag hợp lệ nhưng phiên bản cũ hơn: từ chối hạ cấp"
    assert scene.installed == scene_firmware.NEW and counters.blocked == {"fw_downgrade": 1}


def test_fake_firmware_is_refused_by_the_ip():
    scene, counters = make()
    assert scene.on_key("i") == "IP từ chối firmware giả ở chunk 0"
    assert counters.blocked == {"fw_fake": 1}


def test_the_package_aad_carries_version_and_index():
    scene, _ = make()
    package = scene.package(scene_firmware.NEW)
    infos = [frame.FirmwareInfo.unpack(sealed.aad[16:]) for sealed in package]
    assert [info.index for info in infos] == list(range(10))
    assert {info.version for info in infos} == {scene_firmware.NEW}


def test_the_ip_opens_every_chunk_and_the_vendor_ivs_are_not_the_ips():
    scene, counters = make()
    scene.on_key("u")
    assert counters.ip_messages == 10 and counters.duplicate_ivs == 0 and not counters._ivs


def test_the_default_image_is_256_kb_in_240_byte_chunks():
    scene = scene_firmware.FirmwareScene(links.ModelChannel(), metrics.Counters())
    assert len(scene.package(scene_firmware.NEW)) == 1093


def test_version_text():
    assert scene_firmware.version_text(0x010200) == "1.2.0" and scene_firmware.version_text(0x010100) == "1.1.0"


def test_compose_redraws_only_after_a_change_and_start_stop_are_safe():
    scene, _ = make()
    scene.stop()
    scene.start()
    first = scene.compose()
    assert first.shape == (504, 1472, 3) and scene.compose() is first
    scene.on_key("f")
    assert scene.compose() is not first
    scene.stop()
    scene.stop()


def test_every_vendor_chunk_the_ip_verifies_is_a_match_and_attacked_chunks_are_not_checked():
    scene, counters = make()
    scene.on_key("f")  # 10 chunks, 1 modified
    scene.on_key("u")  # 10 genuine
    scene.on_key("r")  # 10 genuine, old version
    scene.on_key("i")  # 1 made up
    assert counters.ip_messages == 31
    assert (counters.checked, counters.matched) == (29, 29)


def test_each_result_goes_to_the_run_log(tmp_path):
    scene, _ = make()
    run_log.start(tmp_path, "showcase", "uart12m")
    try:
        for key in "furi":
            scene.on_key(key)
    finally:
        run_log.finish()
    text = next(tmp_path.glob("*.log")).read_text(encoding="utf-8")
    assert "tấn công fw_modified (10 chunk, bộ đếm" in text and "IP từ chối chunk 5: giữ 1.1.0" in text
    assert "cài bản thật (10 chunk" in text and "Đã cài 1.2.0" in text
    assert "tấn công fw_downgrade" in text and "tấn công fw_fake (1 chunk" in text
