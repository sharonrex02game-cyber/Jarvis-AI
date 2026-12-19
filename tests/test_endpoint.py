from voice.speech_recognition import EndpointDetector

# Loudness per 0.4 s measured on your microphone (python -m scripts.vad_debug), and the quietest start frame.
TRACES = {
    1: (213, "450 1672 1423 2205 1512 1124 442 493 636 384 435 635 429 851 711 539 335 898 2183 1669 2016 1895 2398 1855 284 709 647 438 649 779 463 555 506 728 298 475 477 260"),
    2: (626, "2037 2202 2553 1079 1176 2710 1925 2393 1179 230 509 584"),
    3: (186, "331 386 2023 2680 1720 2338 2321 1971 1930 794 1961 1167 651 665 601 509 474 389 405 450 640 315 598 289 419 501 995 377 1002 921 681 411 342 382 398 547 708 534"),
    4: (20, "215 270 3294 1330 2013 2272 1677 1522 1902 2235 2226 1261 575 179 172 166 22 348 615 495 208 504 673 442 460 722 539 1098 512 804 334 342 646 509 667 406 495 577"),
    5: (250, "590 761 844 3437 2516 1802 2053 1518 1356 3005 1114 395 673 387 390 512 506 542 565 222 225 135"),
    6: (159, "508 1813 3040 447 1739 1831 2194 230 378 372 103 150 429 156 902 757 766 480 748 340 129 445 238 353 432 356 285 1254 404 565 396 129 239 519 146 903 513 673"),
}


def states(levels, lead=(100, 100, 100, 100)):
    detector = EndpointDetector(lead)
    return [detector.feed(level) for level in levels]


def test_your_real_recordings_now_stop_soon_after_you_finish_speaking():
    for number, (start, text) in TRACES.items():
        levels = [float(block) for block in text.split() for _ in range(5)]
        seen = states(levels, [start] * 4)
        assert "done" in seen, f"clip {number} never ended"
        seconds = seen.index("done") * 0.08
        assert 2.0 < seconds < 7.0, f"clip {number} ended at {seconds:.1f}s"


def test_a_short_noise_burst_is_not_mistaken_for_a_sentence():
    seen = states([100] * 6 + [800] * 2 + [100] * 20 + [2000] * 15 + [150] * 20)
    assert seen.index("done") > 40  # it ended after the real speech, not after the burst
    assert "abandoned" in seen


def test_noise_alone_never_counts_as_speech():
    assert "done" not in states([100] * 5 + [800] * 2 + [100] * 40)


def test_a_short_pause_inside_a_sentence_does_not_end_it():
    seen = states([100] * 6 + [2000] * 15 + [300] * 6 + [2000] * 15 + [150] * 20)
    assert seen.index("done") > 45  # waited for the second half


def test_a_recording_never_runs_past_the_limit():
    seen = states([100] * 6 + [2000] * 400)
    assert seen.index("done") <= 6 + 190 + 3

def test_an_echo_at_the_start_does_not_block_the_real_request():
    # The beep or Jarvis's own voice is still audible in the first frames: it must not raise the start threshold.
    seen = states([3000] * 4 + [150] * 6 + [2500] * 15 + [150] * 20, lead=(3000,) * 4)
    assert "done" in seen and seen.index("done") > 30

def test_quiet_speech_after_a_long_silence_is_still_heard():
    # Your real failed attempt: 5 seconds of digital silence, then about a second of soft speech.
    seen = states([0.0] * 65 + [834.0] * 5 + [1322.0] * 5 + [1023.0] * 5 + [2.0] * 10 + [1.0] * 10, lead=(0,) * 4)
    assert "done" in seen