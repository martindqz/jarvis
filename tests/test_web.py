"""Tests du serveur web, avec de faux modèles et un dossier temporaire (contenu inventé)."""

import json
import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from jarvis.answer import Message
from jarvis.chunker import Chunk
from jarvis.config import Config, parse_config
from jarvis.conversations import ConversationStore
from jarvis.ollama_client import OllamaClient
from jarvis.registry import DocumentRegistry, IndexStatus
from jarvis.services import REGISTRY_FILENAME, Services
from jarvis.store import ChunkStore
from jarvis.web import check_listen_address, create_app
from tests.pdf_factory import make_contract_pdf


def embedder(texts: list[str]) -> Sequence[Sequence[float]]:
    return [[1.0, 0.0] if "franchise" in t.lower() else [0.0, 1.0] for t in texts]


class FakeChat:
    def __init__(self) -> None:
        self.answers = ["La franchise vol est de 300 € [1]."]

    def __call__(self, messages: list[Message], max_tokens: int) -> Iterator[str]:
        yield from re.findall(r"\S+\s*", self.answers.pop(0))  # mot par mot


def make_services(tmp_path: Path, password: str = "") -> Services:
    docs = tmp_path / "docs"
    (docs / "Voiture").mkdir(parents=True)
    make_contract_pdf(docs / "Voiture" / "contrat.pdf")
    (tmp_path / "secret.txt").write_text("hors du dossier")
    config: Config = parse_config(
        {"docs_dir": str(docs), "data_dir": str(tmp_path / "data"), "web_password": password},
        tmp_path / "config.toml",
    )
    store = ChunkStore(config.data_dir / "index")
    chunk = Chunk(
        "Voiture/contrat.pdf", "Voiture", 2, "Voiture > contrat.pdf", "Franchise vol : 300 €."
    )
    store.add([chunk], embedder([chunk.text]), "x")
    store.rebuild_text_index()
    registry = DocumentRegistry(config.data_dir / REGISTRY_FILENAME)
    registry.set_status("Voiture/contrat.pdf", "x", IndexStatus.INDEXED)
    return Services(
        config=config,
        client=OllamaClient("http://ollama.test"),
        store=store,
        registry=registry,
        embedder=embedder,
        chat=FakeChat(),
    )


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(make_services(tmp_path)))


def events(response: Any) -> list[dict[str, Any]]:
    return [json.loads(line) for line in response.text.splitlines() if line]


def test_home_page_and_static_files(client: TestClient) -> None:
    assert "<title>Jarvis</title>" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200


def test_folders(client: TestClient) -> None:
    assert client.get("/api/folders").json() == ["Voiture"]


def test_ask_streams_events_and_saves_the_conversation(client: TestClient) -> None:
    response = client.post("/api/ask", json={"question": "Quelle franchise ?"})
    stream = events(response)
    types = [e["type"] for e in stream]
    assert types[0] == "conversation"
    assert "sources" in types
    assert "token" in types
    done = stream[-1]
    assert done["type"] == "done"
    assert done["cited"] == [1]
    assert done["refused"] is False
    assert done["sources"][0]["document_path"] == "Voiture/contrat.pdf"

    conversation_id = stream[0]["id"]
    listing = client.get("/api/conversations").json()
    assert [c["title"] for c in listing] == ["Quelle franchise ?"]
    saved = client.get(f"/api/conversations/{conversation_id}").json()
    assert saved["turns"][0]["answer"] == "La franchise vol est de 300 € [1]."
    assert saved["turns"][0]["cited"] == [1]

    assert client.delete(f"/api/conversations/{conversation_id}").json() == {"ok": True}
    assert client.get(f"/api/conversations/{conversation_id}").status_code == 404


def test_unknown_conversation(client: TestClient) -> None:
    response = client.post("/api/ask", json={"question": "x", "conversation_id": 999})
    assert response.status_code == 404


def test_documents(client: TestClient) -> None:
    [document] = client.get("/api/documents").json()
    assert document["path"] == "Voiture/contrat.pdf"
    assert document["status"] == "indexed"


def test_page_image_and_original(client: TestClient) -> None:
    image = client.get("/api/page", params={"path": "Voiture/contrat.pdf", "page": 2})
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert (
        client.get("/api/page", params={"path": "Voiture/contrat.pdf", "page": 9}).status_code
        == 404
    )
    original = client.get("/api/original", params={"path": "Voiture/contrat.pdf"})
    assert original.content.startswith(b"%PDF")


@pytest.mark.parametrize("path", ["../secret.txt", "../../etc/passwd", "/etc/passwd", "absent.pdf"])
def test_files_outside_the_documents_folder_are_refused(client: TestClient, path: str) -> None:
    assert client.get("/api/original", params={"path": path}).status_code == 404


def test_password_is_required_when_set(tmp_path: Path) -> None:
    client = TestClient(create_app(make_services(tmp_path, password="sésame")))
    assert client.get("/").status_code == 401
    assert client.get("/api/folders", auth=("jarvis", "faux")).status_code == 401
    assert client.get("/api/folders", auth=("jarvis", "sésame")).status_code == 200


def test_network_access_requires_a_password() -> None:
    check_listen_address("127.0.0.1", "")
    check_listen_address("0.0.0.0", "sésame")
    with pytest.raises(ValueError, match="mot de passe"):
        check_listen_address("0.0.0.0", "")


def test_conversation_history(tmp_path: Path) -> None:
    store = ConversationStore(tmp_path / "c.sqlite3")
    conversation_id = store.create("Une question " * 10, ["Voiture"])
    assert store.all()[0].title.endswith("…")
    store.add_turn(
        conversation_id,
        question="Q1",
        standalone_question=None,
        answer="R1",
        details={},
        folders=["Voiture"],
    )
    assert [(t.question, t.answer) for t in store.history(conversation_id)] == [("Q1", "R1")]
    conversation = store.get(conversation_id)
    assert conversation is not None
    assert conversation["folders"] == ["Voiture"]
