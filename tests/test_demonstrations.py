import numpy as np
import pytest

from rainbow_gradient.datasets.demonstrations import DemonstrationStore, SessionMeta

META = SessionMeta(
    rom_sha1="x" * 40,
    core="Mupen64Plus",
    game="mk64",
    track="luigi-raceway",
    mode="time-trial",
    character="mario",
    player=1,
    viewport=(0, 0, 1, 1),
    frame_shape=(8, 8, 3),
)


def _record(store, n, outcome="complete"):
    w = store.start(META, chunk_frames=4)
    for i in range(n):
        w.add(np.full((8, 8, 3), i % 256, np.uint8), mask=1, x=-10, y=0, emu_frame=i, lagged=False)
    w.close(outcome)
    return w.id


def test_roundtrip_in_chunks_keeps_alignment(tmp_path):
    store = DemonstrationStore(tmp_path)
    sid = _record(store, 10)
    chunks = list(store.load(sid))
    assert [len(c["frames"]) for c in chunks] == [4, 4, 2]
    frames = np.concatenate([c["frames"] for c in chunks])
    emu = np.concatenate([c["emu_frame"] for c in chunks])
    assert (frames[:, 0, 0, 0] == emu).all()
    assert store.sessions()[0]["frames"] == 10


def test_rejects_wrong_shape_and_out_of_order_frames(tmp_path):
    w = DemonstrationStore(tmp_path).start(META)
    with pytest.raises(ValueError):
        w.add(np.zeros((4, 4, 3), np.uint8), 0, 0, 0, 1, False)
    w.add(np.zeros((8, 8, 3), np.uint8), 0, 0, 0, 5, False)
    with pytest.raises(ValueError, match="ordem"):
        w.add(np.zeros((8, 8, 3), np.uint8), 0, 0, 0, 5, False)


def test_split_is_by_session_without_overlap(tmp_path):
    store = DemonstrationStore(tmp_path)
    ids = [_record(store, 3) for _ in range(5)]
    _record(store, 3, outcome="aborted")
    train, val = store.split(0.2, seed=3)
    assert not set(train) & set(val)
    assert sorted(train + val) == sorted(ids)


def test_delete_removes_files_and_catalog_row(tmp_path):
    store = DemonstrationStore(tmp_path)
    sid = _record(store, 5)
    store.delete(sid)
    assert not (tmp_path / sid).exists() and store.sessions() == []
