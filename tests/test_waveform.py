"""Waveforms on the timeline and timeline zoom."""
import numpy as np
import pytest

from editai.audio.waveform import PEAK_RATE, column_peaks, load_or_compute
from tests.conftest import needs_ffmpeg


def test_column_peaks_takes_the_loudest_value_per_column():
    peaks = np.zeros(PEAK_RATE * 10, np.uint8)          # 10 s
    peaks[PEAK_RATE * 3] = 200                          # a click at 3 s
    peaks[PEAK_RATE * 9 + 5] = 90
    # zoomed out: 1 column = 1 s
    col = column_peaks(peaks, 0.0, 1.0, 10)
    assert col[3] == 200 and col[9] == 90 and col[[0, 1, 2, 4, 8]].max() == 0
    # last column must not swallow everything after it (only up to its own end)
    assert column_peaks(peaks, 0.0, 1.0, 3).max() == 0
    # zoomed in: several columns per value
    col = column_peaks(peaks, 3.0, 0.005, 8)
    assert (col[:4] == 200).all()
    # starting inside the clip, past the end of the file
    assert column_peaks(peaks, 20.0, 1.0, 5).max() == 0
    assert len(column_peaks(peaks, 0.0, 1.0, 0)) == 0


@needs_ffmpeg
def test_peaks_from_a_real_file_are_cached(tmp_path, media_dir):
    src = media_dir / "player_a.mp4"
    p = load_or_compute(tmp_path, src, 0)              # 440 Hz tone, 2 s
    assert len(p) == pytest.approx(2 * PEAK_RATE, abs=3)
    assert p[5:-5].min() > 150                          # a steady loud tone
    cached = list((tmp_path / "waveforms").glob("*.npy"))
    assert len(cached) == 1
    assert np.array_equal(load_or_compute(tmp_path, src, 0), p)
    assert not np.array_equal(load_or_compute(tmp_path, src, 2), p)   # noise track differs
