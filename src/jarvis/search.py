"""Recherche hybride des passages : `jarvis search` (ADR 0005).

Deux recherches sont lancées pour la même question :
- **par le sens** : on transforme la question en vecteur et on prend les
  passages dont le vecteur est le plus proche ;
- **par mots-clés** : on prend les passages qui contiennent les mots de la
  question (utile pour une plaque, un numéro de contrat, un montant).

Leurs classements sont ensuite fusionnés par **RRF** (Reciprocal Rank Fusion) :
chaque passage reçoit 1 / (60 + son rang) dans chaque liste où il apparaît, et
on additionne. Un passage bien classé dans les deux listes passe devant.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from jarvis.store import ChunkStore, Row

# Instruction placée devant la question pour le modèle d'embeddings, comme le
# recommande Qwen pour `qwen3-embedding` ; les passages n'en ont pas.
QUERY_INSTRUCTION = (
    "Instruct: Étant donné une question, retrouver les passages de documents qui y répondent\n"
    "Query: "
)
RRF_K = 60
CANDIDATES = 20
"""Nombre de passages pris dans chacune des deux recherches avant la fusion."""

Embedder = Callable[[list[str]], Sequence[Sequence[float]]]


@dataclass(frozen=True)
class SearchResult:
    """Un passage trouvé, avec de quoi le citer et le classer."""

    rank: int
    chunk_id: str
    document_path: str
    folder: str
    page: int
    header: str
    body: str
    score: float
    """Score de fusion RRF : sert seulement à classer."""
    similarity: float | None
    """Similarité de sens avec la question (0 à 1), si la recherche par le sens l'a trouvé."""

    @property
    def text(self) -> str:
        return f"{self.header}\n\n{self.body}"


def fuse(rankings: Sequence[Sequence[Row]], limit: int) -> list[tuple[Row, float]]:
    """Fusionne plusieurs classements de passages par RRF ; renvoie (passage, score)."""
    scores: dict[str, float] = {}
    rows: dict[str, Row] = {}
    for ranking in rankings:
        for rank, row in enumerate(ranking, start=1):
            key = str(row["chunk_id"])
            scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank)
            # On garde la version qui porte la similarité, si elle existe.
            if key not in rows or "similarity" in row:
                rows[key] = {**rows.get(key, {}), **row}
    best = sorted(scores, key=lambda key: scores[key], reverse=True)[:limit]
    return [(rows[key], scores[key]) for key in best]


def embed_question(embedder: Embedder, question: str) -> Sequence[float]:
    return embedder([QUERY_INSTRUCTION + question])[0]


def hybrid_search(
    store: ChunkStore,
    embedder: Embedder,
    question: str,
    *,
    folders: Sequence[str] | None = None,
    limit: int = 5,
) -> list[SearchResult]:
    """Les `limit` passages les plus pertinents pour la question."""
    if store.count() == 0:
        return []
    vector = embed_question(embedder, question)
    by_meaning = store.vector_search(vector, CANDIDATES, folders)
    by_words = store.text_search(question, CANDIDATES, folders)
    # La similarité n'est connue que pour les passages trouvés par le sens.
    similarity = {str(r["chunk_id"]): float(r["similarity"]) for r in by_meaning}
    return [
        SearchResult(
            rank=rank,
            chunk_id=str(row["chunk_id"]),
            document_path=str(row["document_path"]),
            folder=str(row["folder"]),
            page=int(row["page"]),
            header=str(row["header"]),
            body=str(row["body"]),
            score=score,
            similarity=similarity.get(str(row["chunk_id"])),
        )
        for rank, (row, score) in enumerate(fuse([by_meaning, by_words], limit), start=1)
    ]


def nearest_documents(
    store: ChunkStore,
    embedder: Embedder,
    question: str,
    *,
    folders: Sequence[str] | None = None,
    count: int = 3,
) -> list[str]:
    """Les documents les plus proches de la question (montrés avec un refus)."""
    if store.count() == 0:
        return []
    rows = store.vector_search(embed_question(embedder, question), CANDIDATES, folders)
    documents: list[str] = []
    for row in rows:
        path = str(row["document_path"])
        if path not in documents:
            documents.append(path)
    return documents[:count]


def format_results(results: Sequence[SearchResult], preview_chars: int = 160) -> str:
    """Les résultats de `jarvis search`, lisibles dans un terminal."""
    if not results:
        return "Aucun passage trouvé (l'index est-il vide ? Lance `jarvis index`)."
    lines: list[str] = []
    for r in results:
        similarity = f"{r.similarity:.2f}" if r.similarity is not None else "—"
        preview = " ".join(r.body.split())
        if len(preview) > preview_chars:
            preview = preview[:preview_chars] + "…"
        lines.append(
            f"{r.rank}. {r.document_path}, page {r.page} "
            f"(similarité {similarity}, score {r.score:.4f})\n   {preview}"
        )
    return "\n".join(lines)
