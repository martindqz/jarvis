"""Client minimal pour l'API HTTP d'Ollama.

On parle directement à l'API REST d'Ollama avec `httpx`, plutôt que d'utiliser
la bibliothèque `ollama` : quatre requêtes suffisent, et on voit exactement ce
qui est envoyé. Documentation de l'API : https://github.com/ollama/ollama/blob/main/docs/api.md

Les réponses d'Ollama contiennent des mesures de temps en **nanosecondes** :
`load_duration` (chargement du modèle), `prompt_eval_count` / `prompt_eval_duration`
(lecture de la consigne), `eval_count` / `eval_duration` (génération).
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx

NANOSECONDS = 1_000_000_000


class OllamaError(Exception):
    """Ollama est injoignable ou a renvoyé une erreur."""


@dataclass(frozen=True)
class ChatResult:
    """Une réponse du modèle de chat, avec ses mesures."""

    text: str
    load_seconds: float
    prompt_tokens: int
    prompt_seconds: float
    output_tokens: int
    output_seconds: float


class OllamaClient:
    """Accès à un serveur Ollama."""

    def __init__(self, host: str, *, transport: httpx.BaseTransport | None = None) -> None:
        # Le chargement d'un modèle ou une longue génération peuvent prendre plusieurs minutes.
        self._http = httpx.Client(base_url=host, timeout=600.0, transport=transport)

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._http.post(path, json=payload)
        except httpx.HTTPError as error:
            raise OllamaError(
                f"Ollama injoignable ({self._http.base_url}) : {error}. "
                "Est-il lancé ? (brew services start ollama)"
            ) from None
        if response.status_code != 200:
            raise OllamaError(
                f"Ollama a répondu {response.status_code} sur {path} : {response.text}"
            )
        data: dict[str, Any] = response.json()
        return data

    def version(self) -> str:
        """Version du serveur Ollama."""
        try:
            response = self._http.get("/api/version")
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise OllamaError(f"Ollama injoignable ({self._http.base_url}) : {error}") from None
        return str(response.json()["version"])

    def model_details(self, model: str) -> dict[str, Any]:
        """Détails d'un modèle téléchargé : format, quantification, taille…"""
        details: dict[str, Any] = self._post("/api/show", {"model": model}).get("details", {})
        return details

    def unload(self, model: str) -> None:
        """Retire un modèle de la mémoire (`keep_alive: 0`)."""
        self._post("/api/generate", {"model": model, "keep_alive": 0})

    def chat(
        self,
        model: str,
        prompt: str,
        *,
        num_ctx: int,
        num_predict: int,
        keep_alive: str,
    ) -> ChatResult:
        """Envoie une question au modèle de chat, mode réflexion désactivé."""
        data = self._post(
            "/api/chat",
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
                "keep_alive": keep_alive,
                "options": {"num_ctx": num_ctx, "num_predict": num_predict},
            },
        )
        return ChatResult(
            text=str(data["message"]["content"]),
            load_seconds=data.get("load_duration", 0) / NANOSECONDS,
            prompt_tokens=int(data.get("prompt_eval_count", 0)),
            prompt_seconds=data.get("prompt_eval_duration", 0) / NANOSECONDS,
            output_tokens=int(data.get("eval_count", 0)),
            output_seconds=data.get("eval_duration", 0) / NANOSECONDS,
        )

    def chat_stream(
        self,
        model: str,
        messages: list[dict[str, str]],
        *,
        num_ctx: int,
        num_predict: int,
        keep_alive: str,
    ) -> Iterator[str]:
        """Envoie une conversation au modèle de chat et renvoie sa réponse morceau par morceau.

        Ollama envoie une ligne JSON par morceau de texte : on peut afficher la
        réponse au fur et à mesure, sans attendre la fin.
        """
        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            "think": False,
            "keep_alive": keep_alive,
            # Température 0 : le modèle prend toujours le mot le plus probable. On veut des
            # réponses fidèles aux documents et identiques d'une fois à l'autre, pas de variété.
            "options": {"num_ctx": num_ctx, "num_predict": num_predict, "temperature": 0},
        }
        try:
            with self._http.stream("POST", "/api/chat", json=payload) as response:
                if response.status_code != 200:
                    response.read()
                    raise OllamaError(
                        f"Ollama a répondu {response.status_code} sur /api/chat : {response.text}"
                    )
                for line in response.iter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        raise OllamaError(f"Erreur d'Ollama : {data['error']}")
                    piece = str(data.get("message", {}).get("content", ""))
                    if piece:
                        yield piece
                    if data.get("done"):
                        return
        except httpx.HTTPError as error:
            raise OllamaError(
                f"Ollama injoignable ({self._http.base_url}) : {error}. "
                "Est-il lancé ? (brew services start ollama)"
            ) from None

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        """Calcule les embeddings d'une liste de textes."""
        data = self._post("/api/embed", {"model": model, "input": texts})
        embeddings: list[list[float]] = data["embeddings"]
        return embeddings
