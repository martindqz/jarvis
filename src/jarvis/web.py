"""Serveur web : l'API FastAPI et l'interface (ADR 0007), lancé par `jarvis serve`.

L'API est séparée de l'interface : l'interface (HTML, CSS et JavaScript sans
framework, dans `jarvis/static/`) ne fait qu'appeler ces adresses.

- `POST /api/ask` : pose une question ; la réponse arrive au fur et à mesure,
  une ligne JSON par événement (question reformulée, sources, morceau de texte, fin).
- `GET /api/conversations`, `GET /api/conversations/{id}` : l'historique.
- `GET /api/folders` : les dossiers thématiques, pour le filtre.
- `GET /api/documents` : l'état d'indexation de chaque document.
- `GET /api/page` : l'image d'une page citée ; `GET /api/original` : le document.

Protection : un mot de passe unique (authentification HTTP « Basic », que le
navigateur demande lui-même). Sans mot de passe, le serveur refuse d'écouter
ailleurs que sur ce Mac.
"""

import base64
import binascii
import json
import secrets
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from jarvis.answer import Done, Reformulated, Sources, Token, Turn, answer_question
from jarvis.conversations import ConversationStore
from jarvis.ollama_client import OllamaError
from jarvis.pdf_pages import PdfPageError, render_page_png
from jarvis.reader import IMAGE_EXTENSIONS, SUPPORTED_EXTENSIONS
from jarvis.registry import DocumentRegistry
from jarvis.services import REGISTRY_FILENAME, Services
from jarvis.store import ChunkStore

STATIC_DIR = Path(__file__).parent / "static"
USERNAME = "jarvis"
PAGE_IMAGE_DPI = 110
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = None
    folders: list[str] = Field(default_factory=list[str])


def _check_basic_auth(authorization: str | None, password: str) -> bool:
    """Vérifie l'en-tête « Authorization: Basic … » envoyé par le navigateur.

    Décodé ici en UTF-8 (et non en ASCII comme le fait FastAPI), pour accepter un
    mot de passe avec des accents. La comparaison prend toujours le même temps,
    pour ne rien laisser deviner.
    """
    scheme, _, encoded = (authorization or "").partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        username, _, given = base64.b64decode(encoded, validate=True).decode("utf-8").partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return False
    return secrets.compare_digest(username.encode(), USERNAME.encode()) & secrets.compare_digest(
        given.encode(), password.encode()
    )


def check_listen_address(host: str, password: str) -> None:
    """Refuse d'ouvrir l'interface au réseau sans mot de passe."""
    if host not in LOCAL_HOSTS and not password:
        raise ValueError(
            f"web_host = {host!r} ouvre Jarvis au réseau local : choisis d'abord un "
            "mot de passe (web_password dans config.toml)."
        )


def create_app(services: Services, conversations: ConversationStore | None = None) -> FastAPI:
    """Construit l'application web à partir des briques de Jarvis."""
    config = services.config
    store: ChunkStore = services.store
    conversations = conversations or ConversationStore(config.data_dir / REGISTRY_FILENAME)

    def authenticate(authorization: Annotated[str | None, Header()] = None) -> None:
        if not config.web_password:
            return
        if not _check_basic_auth(authorization, config.web_password):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Mot de passe requis",
                headers={"WWW-Authenticate": 'Basic realm="Jarvis", charset="UTF-8"'},
            )

    app = FastAPI(title="Jarvis", docs_url=None, redoc_url=None, openapi_url=None)
    protected = [Depends(authenticate)]

    def document_file(path: str) -> Path:
        """Le fichier d'un document, sans jamais sortir du dossier des documents."""
        docs_dir = config.docs_dir.resolve()
        candidate = (docs_dir / path).resolve()
        if (
            not candidate.is_relative_to(docs_dir)
            or candidate.suffix.lower() not in SUPPORTED_EXTENSIONS
            or not candidate.is_file()
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document introuvable")
        return candidate

    @app.get("/", dependencies=protected, include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/folders", dependencies=protected)
    def folders() -> list[str]:
        return store.folders()

    @app.get("/api/conversations", dependencies=protected)
    def list_conversations() -> list[dict[str, Any]]:
        return [asdict(c) for c in conversations.all()]

    @app.get("/api/conversations/{conversation_id}", dependencies=protected)
    def get_conversation(conversation_id: int) -> dict[str, Any]:
        conversation = conversations.get(conversation_id)
        if conversation is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
        return conversation

    @app.delete("/api/conversations/{conversation_id}", dependencies=protected)
    def delete_conversation(conversation_id: int) -> dict[str, bool]:
        conversations.delete(conversation_id)
        return {"ok": True}

    @app.get("/api/documents", dependencies=protected)
    def documents() -> list[dict[str, Any]]:
        registry = DocumentRegistry(config.data_dir / REGISTRY_FILENAME)
        try:
            return [{**asdict(r), "status": r.status.value} for r in registry.all()]
        finally:
            registry.close()

    @app.get("/api/page", dependencies=protected)
    def page_image(path: str, page: Annotated[int, Query(ge=1)]) -> Response:
        file = document_file(path)
        if file.suffix.lower() in IMAGE_EXTENSIONS - {".heic"}:
            return FileResponse(file)
        if file.suffix.lower() != ".pdf":
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas d'aperçu pour ce format")
        try:
            png = render_page_png(file, page, PAGE_IMAGE_DPI)
        except PdfPageError as error:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
        return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    @app.get("/api/original", dependencies=protected)
    def original(path: str) -> FileResponse:
        file = document_file(path)
        return FileResponse(file, content_disposition_type="inline", filename=file.name)

    @app.post("/api/ask", dependencies=protected)
    def ask(request: AskRequest) -> StreamingResponse:
        conversation_id = request.conversation_id
        if conversation_id is not None and not conversations.exists(conversation_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation introuvable")
        history = conversations.history(conversation_id) if conversation_id else []
        if conversation_id is None:
            conversation_id = conversations.create(request.question, request.folders)
        return StreamingResponse(
            _ask_events(services, conversations, request, conversation_id, history),
            media_type="application/x-ndjson",
        )

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


def _line(event: dict[str, Any]) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


def _ask_events(
    services: Services,
    conversations: ConversationStore,
    request: AskRequest,
    conversation_id: int,
    history: list[Turn],
) -> Iterator[str]:
    """Les événements de la réponse, une ligne JSON chacun ; l'échange est enregistré à la fin."""
    yield _line({"type": "conversation", "id": conversation_id})
    standalone: str | None = None
    sources: list[dict[str, Any]] = []
    try:
        for event in answer_question(
            request.question,
            store=services.store,
            embedder=services.embedder,
            chat=services.chat,
            relevance_threshold=services.config.relevance_threshold,
            history=history,
            folders=request.folders or None,
        ):
            match event:
                case Reformulated(question=question):
                    standalone = question
                    yield _line({"type": "reformulated", "question": question})
                case Sources(results=results):
                    sources = [
                        {
                            "n": n,
                            "document_path": r.document_path,
                            "folder": r.folder,
                            "page": r.page,
                            "header": r.header,
                            "body": r.body,
                            "similarity": r.similarity,
                        }
                        for n, r in enumerate(results, start=1)
                    ]
                    yield _line({"type": "sources", "sources": sources})
                case Token(text=text):
                    yield _line({"type": "token", "text": text})
                case Done() as done:
                    details = {
                        "sources": sources,
                        "refused": done.refused,
                        "cited": done.cited,
                        "invalid": done.invalid,
                        "nearest": done.nearest,
                        "search_seconds": round(done.search_seconds, 2),
                        "answer_seconds": round(done.answer_seconds, 2),
                    }
                    conversations.add_turn(
                        conversation_id,
                        question=request.question,
                        standalone_question=standalone,
                        answer=done.answer,
                        details=details,
                        folders=request.folders,
                    )
                    yield _line({"type": "done", "answer": done.answer, **details})
    except OllamaError as error:
        yield _line({"type": "error", "message": str(error)})
