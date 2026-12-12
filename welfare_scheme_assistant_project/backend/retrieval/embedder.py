import pickle
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer


class BaseEmbedder(ABC):
    @abstractmethod
    def fit(self, texts: List[str]) -> None:
        pass

    @abstractmethod
    def encode(self, texts: List[str]) -> np.ndarray:
        pass

    def save(self, path: Path) -> None:
        pass

    def load(self, path: Path) -> bool:
        return False


class TfidfDenseEmbedder(BaseEmbedder):
    """Lightweight CPU-friendly dense L2-normalized vector embedder for FAISS."""

    def __init__(self, max_features: int = 4096):
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=max_features,
            sublinear_tf=True,
            lowercase=True,
        )
        self._fitted = False

    def fit(self, texts: List[str]) -> None:
        if texts:
            self.vectorizer.fit(texts)
            self._fitted = True

    def encode(self, texts: List[str]) -> np.ndarray:
        if not self._fitted:
            raise RuntimeError("TfidfDenseEmbedder must be fitted before encode().")
        mat = self.vectorizer.transform(texts).toarray().astype(np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        return mat / norms

    def save(self, path: Path) -> None:
        with open(path, "wb") as f:
            pickle.dump({"vectorizer": self.vectorizer, "fitted": self._fitted}, f)

    def load(self, path: Path) -> bool:
        if not path.exists():
            return False
        with open(path, "rb") as f:
            data = pickle.load(f)
        self.vectorizer = data["vectorizer"]
        self._fitted = data["fitted"]
        return True


class BGEM3Embedder(BaseEmbedder):
    """Pretrained BAAI/bge-m3 multilingual embedder for GPU/T4 deployment."""

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        self.model_name = model_name
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name)
            except ImportError as e:
                raise RuntimeError(
                    "sentence-transformers is required for BGE-M3 backend. "
                    "Install optional GPU dependencies or use EMBEDDER_BACKEND=tfidf_dense."
                ) from e

    def fit(self, texts: List[str]) -> None:
        self._ensure_model()

    def encode(self, texts: List[str]) -> np.ndarray:
        self._ensure_model()
        emb = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(emb, dtype=np.float32)


def create_embedder(backend: str, model_name: str = "BAAI/bge-m3") -> BaseEmbedder:
    if backend == "bge_m3":
        return BGEM3Embedder(model_name=model_name)
    return TfidfDenseEmbedder()
