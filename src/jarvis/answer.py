"""Réponses avec citations : `jarvis ask` et l'interface web (ADR 0006).

Trois protections contre les réponses inventées :
1. **avant le modèle** : si aucun passage n'est assez proche de la question
   (seuil de pertinence), on répond « je ne trouve pas » sans appeler le modèle ;
2. **dans les consignes** : le modèle répond uniquement à partir des passages
   numérotés, met [n] après chaque fait, et renvoie une phrase convenue s'il
   ne trouve pas ;
3. **après le modèle** : chaque [n] doit renvoyer à un passage fourni ; une
   réponse sans aucune citation valide est traitée comme un refus.

Pour une question de suivi (« Et celle de la moto ? »), le modèle reformule
d'abord la question pour qu'elle se suffise à elle-même, puis on cherche.

Le déroulé est un générateur d'**événements** (question reformulée, sources,
morceaux de texte, fin) : le terminal et l'interface web les affichent chacun
à leur façon, au fur et à mesure.
"""

import re
import time
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date

from jarvis.search import Embedder, SearchResult, hybrid_search, nearest_documents
from jarvis.store import ChunkStore

REFUSAL = "Je ne trouve pas cette information dans tes documents."
MAX_ANSWER_TOKENS = 600
MAX_REFORMULATION_TOKENS = 120
HISTORY_TURNS = 3

SYSTEM_PROMPT = f"""Tu es Jarvis, un assistant qui répond aux questions de son utilisateur \
uniquement à partir de ses documents personnels.

Nous sommes le {{today}}.

Règles :
- Réponds en français en tutoyant l'utilisateur, uniquement avec les informations des \
passages numérotés fournis. N'utilise jamais tes connaissances générales.
- Les documents appartiennent à l'utilisateur : le titulaire qui y est nommé, c'est lui. \
Quand il dit « ma voiture » ou « mes impôts », il parle de ce que décrivent ses documents.
- Après chaque fait, indique le numéro du passage d'où il vient, entre crochets : [1], [2]…
- Dans les passages, chaque date est suivie de « (passée) » ou « (à venir) » par rapport \
à aujourd'hui : fie-toi à ces mentions pour dire si un document est encore valide ou si \
un délai est dépassé. Ne recopie pas ces mentions entre parenthèses dans ta réponse.
- Ne donne ni conseil ni avis personnel : rapporte seulement ce que disent les documents.
- Si les passages ne contiennent pas la réponse, réponds exactement : « {REFUSAL} »
- Si les passages ne répondent qu'à une partie de la question, réponds à cette partie et \
dis clairement ce qui manque.
- Longueur : une ou deux phrases pour une question précise (une date, un montant, un \
nom). Pour « explique », « résume », « compare » ou « liste », une réponse structurée \
d'environ 250 mots au plus, avec des listes si c'est utile.
- Ne recopie pas les passages en entier et ne mentionne pas leurs numéros autrement \
qu'entre crochets."""

REFORMULATION_PROMPT = """Réécris la dernière question de l'utilisateur pour qu'elle se \
comprenne sans la conversation.
- Complète seulement ce qui manque, à partir de la conversation. Exemple : après une \
question sur la franchise en cas de vol, « et pour un incendie ? » devient « Quelle est la \
franchise en cas d'incendie ? ».
- Garde « je », « ma », « mes » : c'est l'utilisateur qui parle.
- N'ajoute aucune information, aucun chiffre ni aucune précision.
- Si la question se comprend déjà seule, recopie-la telle quelle.
Réponds uniquement par la question, sans guillemets ni explication."""

Message = dict[str, str]
ChatModel = Callable[[list[Message], int], Iterator[str]]
"""Envoie des messages au modèle de chat et renvoie la réponse morceau par morceau."""

_CITATION = re.compile(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]")


@dataclass(frozen=True)
class Turn:
    """Un échange passé : la question et la réponse."""

    question: str
    answer: str


@dataclass(frozen=True)
class Reformulated:
    question: str


@dataclass(frozen=True)
class Sources:
    results: list[SearchResult]


@dataclass(frozen=True)
class Token:
    text: str


@dataclass(frozen=True)
class Done:
    answer: str
    refused: bool
    cited: list[int] = field(default_factory=list[int])
    """Numéros des passages cités, valides, dans l'ordre d'apparition."""
    invalid: list[int] = field(default_factory=list[int])
    """Numéros cités qui ne correspondent à aucun passage fourni."""
    nearest: list[str] = field(default_factory=list[str])
    """Documents les plus proches, montrés avec un refus."""
    search_seconds: float = 0.0
    answer_seconds: float = 0.0


Event = Reformulated | Sources | Token | Done


def extract_citations(text: str) -> list[int]:
    """Les numéros cités dans une réponse ([1], [2, 3], [1][4]…), sans doublon."""
    numbers: list[int] = []
    for match in _CITATION.finditer(text):
        for part in re.split(r"[,;]", match.group(1)):
            number = int(part.strip())
            if number not in numbers:
                numbers.append(number)
    return numbers


def is_refusal(text: str) -> bool:
    """Le modèle a-t-il donné la réponse convenue « je ne trouve pas » ?

    Une réponse partielle (« je ne trouve pas la date, mais… ») n'en est pas une.
    """
    expected = " ".join(REFUSAL.lower().rstrip(".").split()[:5])  # « je ne trouve pas cette »
    return " ".join(text.lower().split()).startswith(expected)


def format_passages(results: Sequence[SearchResult], today: date | None = None) -> str:
    """Les passages numérotés, tels que le modèle les lit (dates marquées si `today`)."""
    blocks = [
        f"[{n}] {r.header} (page {r.page})\n{mark_dates(r.body, today) if today else r.body}"
        for n, r in enumerate(results, start=1)
    ]
    return "\n\n".join(blocks)


MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)  # fmt: skip


def french_date(day: date) -> str:
    """« 21 décembre 2026 » : la date telle que le modèle la lit."""
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


_DATE = re.compile(
    r"\b(?P<day>\d{1,2})(?:er)?\s+(?P<month>" + "|".join(MONTHS) + r")\s+(?P<year>\d{4})\b"
    r"|\b(?P<d>\d{2})/(?P<m>\d{2})/(?P<y>\d{4})\b",
    re.IGNORECASE,
)


def mark_dates(text: str, today: date) -> str:
    """Ajoute « (passée) » ou « (à venir) » après chaque date : « 9 juin 2026 (passée) ».

    Un petit modèle compare mal deux dates (il peut croire que juin 2026 vient après
    décembre 2026). Le code fait la comparaison, le modèle n'a plus qu'à lire.
    """

    def mark(match: re.Match[str]) -> str:
        try:
            if match["day"]:
                month = MONTHS.index(match["month"].lower()) + 1
                day = date(int(match["year"]), month, int(match["day"]))
            else:
                day = date(int(match["y"]), int(match["m"]), int(match["d"]))
        except ValueError:  # 31/02/2026 et autres dates impossibles
            return match[0]
        if day == today:
            return f"{match[0]} (aujourd'hui)"
        return f"{match[0]} ({'passée' if day < today else 'à venir'})"

    return _DATE.sub(mark, text)


def system_prompt(today: date) -> str:
    """Les consignes du modèle, avec la date du jour (pour « est-ce encore valide ? »)."""
    return SYSTEM_PROMPT.replace("{today}", french_date(today))


# Les formules de politesse seules (« Bonjour », « Merci ! ») ne sont pas des questions :
# sans ça, la recherche ne trouve rien et Jarvis répond « je ne trouve pas ».
_COURTESY_REPLIES = {
    "Bonjour ! Pose-moi une question sur tes documents.": (
        "bonjour", "bonsoir", "salut", "coucou", "hello", "hey", "yo",
    ),
    "Avec plaisir !": (
        "merci", "merci beaucoup", "merci bien", "merci encore", "super merci", "top merci",
        "parfait merci", "ok merci", "thanks", "thank you",
    ),
    "À bientôt !": (
        "au revoir", "bonne journee", "bonne soiree", "a plus", "a bientot", "bye", "ciao",
    ),
}  # fmt: skip


def _normalize(text: str) -> str:
    """Minuscules, sans accents ni ponctuation : « Merci beaucoup !! » → « merci beaucoup »."""
    plain = unicodedata.normalize("NFD", text.lower())
    plain = "".join(c for c in plain if unicodedata.category(c) != "Mn")
    words = re.sub(r"[^a-z0-9]+", " ", plain).split()
    return " ".join(w for w in words if w != "jarvis")


def courtesy_reply(question: str) -> str | None:
    """La réponse à une simple formule de politesse, ou None pour une vraie question."""
    normalized = _normalize(question)
    for reply, phrases in _COURTESY_REPLIES.items():
        if normalized in phrases:
            return reply
    return None


def build_messages(
    question: str,
    results: Sequence[SearchResult],
    history: Sequence[Turn],
    today: date | None = None,
) -> list[Message]:
    """Les messages envoyés au modèle : consignes, derniers échanges, passages et question."""
    today = today or date.today()
    messages: list[Message] = [{"role": "system", "content": system_prompt(today)}]
    for turn in history[-HISTORY_TURNS:]:
        messages.append({"role": "user", "content": turn.question})
        messages.append({"role": "assistant", "content": turn.answer})
    messages.append(
        {
            "role": "user",
            "content": f"Passages :\n\n{format_passages(results, today)}\n\nQuestion : {question}",
        }
    )
    return messages


def build_reformulation_messages(question: str, history: Sequence[Turn]) -> list[Message]:
    lines = [
        f"Question : {turn.question}\nRéponse : {turn.answer}" for turn in history[-HISTORY_TURNS:]
    ]
    conversation = "\n\n".join(lines)
    return [
        {"role": "system", "content": REFORMULATION_PROMPT},
        {
            "role": "user",
            "content": f"Conversation :\n{conversation}\n\nNouvelle question : {question}",
        },
    ]


def reformulate(chat: ChatModel, question: str, history: Sequence[Turn]) -> str:
    """Réécrit une question de suivi pour qu'elle se suffise à elle-même."""
    if not history:
        return question
    text = "".join(chat(build_reformulation_messages(question, history), MAX_REFORMULATION_TOKENS))
    text = text.strip().strip("«»\"' ").strip()
    return text or question


def answer_question(
    question: str,
    *,
    store: ChunkStore,
    embedder: Embedder,
    chat: ChatModel,
    relevance_threshold: float,
    history: Sequence[Turn] = (),
    folders: Sequence[str] | None = None,
) -> Iterator[Event]:
    """Répond à une question, en produisant les événements au fur et à mesure."""
    start = time.perf_counter()
    reply = courtesy_reply(question)
    if reply is not None:
        yield Done(reply, refused=False, search_seconds=time.perf_counter() - start)
        return
    standalone = reformulate(chat, question, history)
    if standalone != question:
        yield Reformulated(standalone)

    results = hybrid_search(store, embedder, standalone, folders=folders)
    # Protection 1 : on ne garde que les passages assez proches de la question.
    # Ceux trouvés seulement par mots-clés (similarité inconnue) sont gardés : ils
    # contiennent des mots exacts de la question (plaque, numéro de contrat…).
    relevant = [r for r in results if r.similarity is None or r.similarity >= relevance_threshold]
    if not any(r.similarity is not None for r in relevant):
        nearest = nearest_documents(store, embedder, standalone, folders=folders)
        yield Done(
            REFUSAL,
            refused=True,
            nearest=nearest,
            search_seconds=time.perf_counter() - start,
        )
        return
    search_seconds = time.perf_counter() - start
    yield Sources(relevant)

    # Protection 2 : les consignes. La réponse arrive morceau par morceau.
    start = time.perf_counter()
    pieces: list[str] = []
    for piece in chat(build_messages(standalone, relevant, history), MAX_ANSWER_TOKENS):
        pieces.append(piece)
        yield Token(piece)
    answer = "".join(pieces).strip()
    answer_seconds = time.perf_counter() - start

    # Protection 3 : chaque [n] doit renvoyer à un passage fourni.
    numbers = extract_citations(answer)
    cited = [n for n in numbers if 1 <= n <= len(relevant)]
    invalid = [n for n in numbers if n not in cited]
    refused = is_refusal(answer) or not cited
    yield Done(
        answer,
        refused=refused,
        cited=cited,
        invalid=invalid,
        nearest=nearest_documents(store, embedder, standalone, folders=folders) if refused else [],
        search_seconds=search_seconds,
        answer_seconds=answer_seconds,
    )
