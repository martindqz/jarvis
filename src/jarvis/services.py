"""Assemblage des briques à partir de la configuration (index, registre, modèles).

Utilisé par les commandes `index`, `search`, `ask` et par le serveur web, pour
qu'ils partagent exactement les mêmes réglages.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from jarvis.answer import MAX_ANSWER_TOKENS, ChatModel, Message
from jarvis.config import Config
from jarvis.ollama_client import OllamaClient
from jarvis.registry import DocumentRegistry
from jarvis.search import Embedder
from jarvis.store import ChunkStore

INDEX_DIRNAME = "index"
REGISTRY_FILENAME = "jarvis.sqlite3"


@dataclass
class Services:
    config: Config
    client: OllamaClient
    store: ChunkStore
    registry: DocumentRegistry
    embedder: Embedder
    chat: ChatModel


def open_services(config: Config) -> Services:
    client = OllamaClient(config.ollama_host)

    def embedder(texts: list[str]) -> Sequence[Sequence[float]]:
        return client.embed(config.embedding_model, texts)

    def chat(messages: list[Message], max_tokens: int = MAX_ANSWER_TOKENS) -> Iterator[str]:
        return client.chat_stream(
            config.chat_model,
            messages,
            num_ctx=config.num_ctx,
            num_predict=max_tokens,
            keep_alive=config.keep_alive,
        )

    return Services(
        config=config,
        client=client,
        store=ChunkStore(config.data_dir / INDEX_DIRNAME),
        registry=DocumentRegistry(data_path(config, REGISTRY_FILENAME)),
        embedder=embedder,
        chat=chat,
    )


def data_path(config: Config, name: str) -> Path:
    return config.data_dir / name
