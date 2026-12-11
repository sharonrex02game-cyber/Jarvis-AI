"""Speaker embeddings (WeSpeaker via sherpa-onnx), computed locally."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from core.errors import JarvisError

MODEL = "wespeaker_en_voxceleb_resnet34.onnx"


class SpeakerEmbedder:
    def __init__(self, models_dir) -> None:
        self.path = Path(models_dir) / MODEL
        self._extractor = None

    def _load(self):
        if self._extractor is None:
            if not self.path.is_file():
                raise JarvisError("The speaker model is missing. Run: python -m scripts.download_identity_models")
            import sherpa_onnx

            config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(self.path), num_threads=2, provider="cpu")
            self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
        return self._extractor

    def embed(self, audio_int16) -> np.ndarray:
        extractor = self._load()
        stream = extractor.create_stream()
        stream.accept_waveform(sample_rate=16000, waveform=audio_int16.astype(np.float32) / 32768.0)
        stream.input_finished()
        return np.asarray(extractor.compute(stream), dtype=np.float32)