import pytest

from data import generate as g


def make_batch(path, names=g.CSV_FILES):
    (path / "csv").mkdir(parents=True)
    for name in names:
        (path / "csv" / name).write_text("header\n")


def test_batch_sizes_cover_total():
    assert g.batch_sizes(50, 20) == [20, 20, 10]
    assert g.batch_sizes(40, 20) == [20, 20]


def test_batch_sizes_reject_zero():
    with pytest.raises(ValueError):
        g.batch_sizes(0, 10)


def test_is_complete_needs_every_file(tmp_path):
    make_batch(tmp_path / "ok")
    make_batch(tmp_path / "missing", g.CSV_FILES[:-1])
    assert g.is_complete(tmp_path / "ok")
    assert not g.is_complete(tmp_path / "missing")


def test_low_disk_space_stops_the_run(tmp_path):
    with pytest.raises(RuntimeError, match="GB free"):
        g.check_free_space(tmp_path, min_free_gb=1e9)


def test_finished_batches_are_skipped_and_seeds_differ(tmp_path, monkeypatch):
    seeds = []
    monkeypatch.setattr(g, "ensure_jar", lambda: None)
    monkeypatch.setattr(g, "find_java", lambda: "java")
    monkeypatch.setattr(g, "check_free_space", lambda path: 100.0)
    monkeypatch.setattr(g, "run_batch", lambda java, out, n, seed, threads: seeds.append(seed))
    make_batch(tmp_path / "batch_000_n10")
    g.generate(tmp_path, patients=30, batch_size=10, threads=1)
    assert seeds == [g.BASE_SEED + 1, g.BASE_SEED + 2]
