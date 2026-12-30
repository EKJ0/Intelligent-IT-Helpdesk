"""Small stand-in for the pretrained model, for tests and the offline demo. It is not AI."""
import re
import zlib

import numpy as np


class WordCountModel:
    """Texts with the same words are similar. The result is always the same."""

    def encode(self, texts, normalize_embeddings=True):
        vectors = np.zeros((len(texts), 4096))
        for row, text in enumerate(texts):
            for word in re.findall('[a-z]+', text.lower()):
                vectors[row, zlib.crc32(word.encode()) % 4096] += 1
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
