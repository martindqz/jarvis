"""Mesure des performances de la machine : `jarvis bench` (ticket 06).

Mesure, au lieu d'estimer, ce que la machine sait faire (ADR 0002 et 0008) :

- **modèle de chat** : chargement à froid, vitesse de lecture d'une consigne
  d'environ 3 000 tokens, vitesse de génération d'environ 250 tokens ;
- **modèle d'embeddings** : passages par seconde ;
- **Docling** : secondes par page, sans OCR puis avec OCR forcé, et mémoire
  maximale du programme ;
- **mémoire de la machine** pendant Docling, modèle de chat chargé.

Aucun vrai document n'est nécessaire : les textes sont générés, et les PDF
sont fournis par l'utilisateur (documents publics).

Le rapport ne contient pas le nom de la machine, qui peut contenir un prénom.
"""

import os
import random
import re
import resource
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from multiprocessing import get_context
from pathlib import Path
from statistics import mean

from jarvis.config import Config
from jarvis.ollama_client import OllamaClient

# Caractères par token pour fabriquer des textes de la bonne taille. Mesuré à
# environ 5,5 avec Qwen sur ces textes ; le nombre exact de tokens vient d'Ollama.
CHARS_PER_TOKEN = 5
PROMPT_TOKENS = 3000
OUTPUT_TOKENS = 250
EMBEDDING_PASSAGES = 100
EMBEDDING_PASSAGE_TOKENS = 350
EMBEDDING_BATCH = 10
MEMORY_SAMPLE_SECONDS = 0.5

_WORDS = [
    "contrat",
    "assurance",
    "véhicule",
    "garantie",
    "franchise",
    "échéance",
    "montant",
    "facture",
    "document",
    "administratif",
    "déclaration",
    "revenus",
    "impôt",
    "adresse",
    "propriétaire",
    "entretien",
    "vidange",
    "kilométrage",
    "révision",
    "contrôle",
    "technique",
    "pneus",
    "freins",
    "cours",
    "chapitre",
    "exercice",
    "examen",
    "semestre",
    "note",
    "crédit",
    "rapport",
    "annexe",
    "le",
    "la",
    "les",
    "un",
    "une",
    "des",
    "du",
    "de",
    "et",
    "ou",
    "pour",
    "avec",
    "dans",
    "sur",
    "par",
    "au",
    "aux",
    "est",
    "sont",
    "doit",
    "peut",
    "selon",
    "chaque",
    "cette",
    "ces",
    "notre",
    "votre",
    "leur",
    "date",
    "page",
    "total",
]

Runner = Callable[[Sequence[str]], str]


def _run(command: Sequence[str]) -> str:
    # Réglages régionaux neutres : en français, `sysctl` écrirait « 0,00M » au lieu de « 0.00M ».
    env = {**os.environ, "LC_ALL": "C"}
    result = subprocess.run(command, check=True, capture_output=True, text=True, env=env)
    return result.stdout.strip()


def filler_text(approx_tokens: int, seed: int = 0) -> str:
    """Fabrique un texte pseudo-français d'environ `approx_tokens` tokens."""
    rng = random.Random(seed)
    target = approx_tokens * CHARS_PER_TOKEN
    sentences: list[str] = []
    length = 0
    while length < target:
        words = rng.choices(_WORDS, k=rng.randint(8, 16))
        sentence = " ".join(words).capitalize() + "."
        sentences.append(sentence)
        length += len(sentence) + 1
    return " ".join(sentences)


# --- Informations sur la machine ----------------------------------------------


@dataclass(frozen=True)
class MachineInfo:
    model_id: str
    chip: str
    memory_gb: float
    macos: str


def read_machine_info(run: Runner = _run) -> MachineInfo:
    """Lit le modèle de Mac, la puce, la mémoire et la version de macOS."""
    return MachineInfo(
        model_id=run(["sysctl", "-n", "hw.model"]),
        chip=run(["sysctl", "-n", "machdep.cpu.brand_string"]),
        memory_gb=int(run(["sysctl", "-n", "hw.memsize"])) / 1024**3,
        macos=run(["sw_vers", "-productVersion"]),
    )


def parse_swap_used_mb(swapusage: str) -> float:
    """Extrait le swap utilisé (en Mo) de la sortie de `sysctl vm.swapusage`."""
    # Accepte aussi la virgule décimale (« 0,00M ») des réglages régionaux français.
    match = re.search(r"used = ([\d.,]+)([KMG])", swapusage)
    if match is None:
        raise ValueError(f"Sortie de vm.swapusage inattendue : {swapusage!r}")
    value = float(match.group(1).replace(",", "."))
    return value * {"K": 1 / 1024, "M": 1, "G": 1024}[match.group(2)]


@dataclass(frozen=True)
class MemorySample:
    free_percent: int
    """Mémoire libre selon macOS (`kern.memorystatus_level`), en %."""
    swap_used_mb: float


def read_memory(run: Runner = _run) -> MemorySample:
    return MemorySample(
        free_percent=int(run(["sysctl", "-n", "kern.memorystatus_level"])),
        swap_used_mb=parse_swap_used_mb(run(["sysctl", "-n", "vm.swapusage"])),
    )


# --- Modèles ------------------------------------------------------------------


@dataclass(frozen=True)
class ChatBench:
    load_seconds: list[float]
    prompt_tokens: list[int]
    prompt_tokens_per_second: list[float]
    output_tokens_per_second: list[float]
    chars_per_token: list[float]
    """Caractères par token mesurés sur la consigne : utile pour régler le découpeur."""


def tokens_per_second(tokens: int, seconds: float) -> float:
    return tokens / seconds if seconds > 0 else 0.0


def bench_chat(
    client: OllamaClient,
    config: Config,
    runs: int,
    log: Callable[[str], None],
    nonce: int | None = None,
) -> ChatBench:
    """Mesure le modèle de chat en deux temps à chaque essai.

    1. Chargement à froid : on décharge le modèle, puis on chronomètre une question
       minuscule. On utilise le chronomètre plutôt que `load_duration`, car le moteur
       MLX d'Ollama compte la lecture de la première consigne dans le chargement.
    2. Modèle chargé : une consigne d'environ 3 000 tokens et une réponse de 250 tokens.
       La génération vient des chiffres d'Ollama ; la lecture est chronométrée (durée
       totale moins génération), car Ollama peut réutiliser une lecture précédente et
       annoncer alors une durée quasi nulle.

    Chaque mesure utilise des consignes uniques (`nonce` tiré au hasard), pour
    qu'aucune lecture ne soit réutilisée, même d'un lancement à l'autre.
    """
    nonce = random.randrange(10**9) if nonce is None else nonce
    loads: list[float] = []
    prompt_tokens: list[int] = []
    prompt_speeds: list[float] = []
    output_speeds: list[float] = []
    chars_per_token: list[float] = []
    for run_index in range(runs):
        log(f"  essai {run_index + 1}/{runs}…")
        client.unload(config.chat_model)
        start = time.perf_counter()
        client.chat(
            config.chat_model,
            "Bonjour",
            num_ctx=config.num_ctx,
            num_predict=1,
            keep_alive=config.keep_alive,
        )
        loads.append(time.perf_counter() - start)

        prompt = (
            f"Mesure {nonce}, essai {run_index}. Voici un document :\n\n"
            f"{filler_text(PROMPT_TOKENS, seed=nonce + run_index)}\n\n"
            "Résume ce document en français, en environ 200 mots."
        )
        start = time.perf_counter()
        result = client.chat(
            config.chat_model,
            prompt,
            num_ctx=config.num_ctx,
            num_predict=OUTPUT_TOKENS,
            keep_alive=config.keep_alive,
        )
        reading_seconds = time.perf_counter() - start - result.output_seconds
        prompt_tokens.append(result.prompt_tokens)
        prompt_speeds.append(tokens_per_second(result.prompt_tokens, reading_seconds))
        output_speeds.append(tokens_per_second(result.output_tokens, result.output_seconds))
        chars_per_token.append(len(prompt) / result.prompt_tokens if result.prompt_tokens else 0.0)
    return ChatBench(loads, prompt_tokens, prompt_speeds, output_speeds, chars_per_token)


@dataclass(frozen=True)
class EmbeddingBench:
    passages: int
    seconds: float

    @property
    def passages_per_second(self) -> float:
        return self.passages / self.seconds if self.seconds > 0 else 0.0


def bench_embeddings(client: OllamaClient, model: str) -> EmbeddingBench:
    """Mesure le calcul des embeddings, modèle déjà chargé."""
    client.embed(model, ["échauffement"])  # charge le modèle hors chronomètre
    passages = [
        filler_text(EMBEDDING_PASSAGE_TOKENS, seed=1000 + i) for i in range(EMBEDDING_PASSAGES)
    ]
    start = time.perf_counter()
    for batch_start in range(0, len(passages), EMBEDDING_BATCH):
        client.embed(model, passages[batch_start : batch_start + EMBEDDING_BATCH])
    return EmbeddingBench(len(passages), time.perf_counter() - start)


# --- Docling ------------------------------------------------------------------


@dataclass(frozen=True)
class DoclingBench:
    ocr: bool
    files: int
    pages: int
    warmup_seconds: float
    """Chargement des modèles de Docling (et téléchargement au tout premier lancement)."""
    seconds: float
    peak_memory_mb: float

    @property
    def seconds_per_page(self) -> float:
        return self.seconds / self.pages if self.pages else 0.0


def _peak_memory_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS donne des octets, Linux des kilo-octets.
    return peak / 1024**2 if sys.platform == "darwin" else peak / 1024


def _docling_worker(pdf_paths: list[str], ocr: bool) -> tuple[int, float, float, float]:
    """Exécuté dans un programme séparé, pour mesurer sa mémoire maximale à part.

    Renvoie `(pages, secondes_de_chauffe, secondes, mémoire_max_Mo)`.
    """
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import OcrMacOptions, OcrMode, PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(do_ocr=ocr)
    if ocr:
        options.ocr_options = OcrMacOptions(mode=OcrMode.FULL_PAGE, lang=["fr-FR"])
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )

    start = time.perf_counter()
    # Première page seulement (`page_range`, car `max_num_pages` rejette un document plus long).
    converter.convert(pdf_paths[0], page_range=(1, 1))  # charge les modèles hors chronomètre
    warmup = time.perf_counter() - start

    pages = 0
    start = time.perf_counter()
    for path in pdf_paths:
        pages += len(converter.convert(path).document.pages)
    return pages, warmup, time.perf_counter() - start, _peak_memory_mb()


@dataclass
class MemoryWatch:
    """Mémoire de la machine observée pendant une mesure."""

    before: MemorySample
    samples: list[MemorySample] = field(default_factory=list[MemorySample])

    @property
    def min_free_percent(self) -> int:
        return min((s.free_percent for s in self.samples), default=self.before.free_percent)

    @property
    def max_swap_used_mb(self) -> float:
        return max((s.swap_used_mb for s in self.samples), default=self.before.swap_used_mb)


def bench_docling(
    pdf_paths: list[Path], ocr: bool, watch: MemoryWatch | None = None
) -> DoclingBench:
    """Mesure Docling dans un programme séparé ; échantillonne la mémoire si `watch` est fourni."""
    with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
        future = pool.submit(_docling_worker, [str(p) for p in pdf_paths], ocr)
        while not future.done():
            if watch is not None:
                watch.samples.append(read_memory())
            time.sleep(MEMORY_SAMPLE_SECONDS)
        pages, warmup, seconds, peak = future.result()
    return DoclingBench(ocr, len(pdf_paths), pages, warmup, seconds, peak)


# --- Rapport ------------------------------------------------------------------


@dataclass
class BenchReport:
    day: date
    machine: MachineInfo
    ollama_version: str
    chat_model: str
    chat_details: dict[str, object]
    embedding_model: str
    embedding_details: dict[str, object]
    num_ctx: int
    chat: ChatBench | None = None
    embeddings: EmbeddingBench | None = None
    docling: list[DoclingBench] = field(default_factory=list[DoclingBench])
    memory: MemoryWatch | None = None
    notes: list[str] = field(default_factory=list[str])


def _details(details: dict[str, object]) -> str:
    keys = ("format", "parameter_size", "quantization_level")
    return ", ".join(str(details[key]) for key in keys if key in details) or "inconnu"


def _speeds(values: Sequence[float]) -> str:
    return f"**{mean(values):.1f}** ({' / '.join(f'{v:.1f}' for v in values)})"


def render_report(report: BenchReport) -> str:
    """Met le rapport en forme, en Markdown."""
    m = report.machine
    lines = [
        f"# Mesures du {report.day.isoformat()} : {m.model_id}",
        "",
        "## Machine",
        "",
        "| | |",
        "|---|---|",
        f"| Modèle | {m.model_id} |",
        f"| Puce | {m.chip} |",
        f"| Mémoire | {m.memory_gb:.0f} Go |",
        f"| macOS | {m.macos} |",
        f"| Ollama | {report.ollama_version} |",
        f"| Modèle de chat | `{report.chat_model}` ({_details(report.chat_details)}) |",
        f"| Modèle d'embeddings | `{report.embedding_model}` "
        f"({_details(report.embedding_details)}) |",
        f"| Contexte (`num_ctx`) | {report.num_ctx} tokens |",
        "",
    ]

    if report.chat is not None:
        c = report.chat
        lines += [
            "## Modèle de chat",
            "",
            f"Moyenne en gras, puis chaque essai. Consigne d'environ {mean(c.prompt_tokens):.0f} "
            f"tokens, réponse limitée à {OUTPUT_TOKENS} tokens, mode réflexion désactivé.",
            "",
            "| Mesure | Résultat |",
            "|---|---|",
            f"| Chargement à froid, chronométré (s) | {_speeds(c.load_seconds)} |",
            f"| Lecture de la consigne (tokens/s) | {_speeds(c.prompt_tokens_per_second)} |",
            f"| Génération (tokens/s) | {_speeds(c.output_tokens_per_second)} |",
            f"| Caractères par token | {_speeds(c.chars_per_token)} |",
            "",
        ]
        reading = mean(c.prompt_tokens) / mean(c.prompt_tokens_per_second)
        writing = OUTPUT_TOKENS / mean(c.output_tokens_per_second)
        lines += [
            f"Pour une question type (~{mean(c.prompt_tokens):.0f} tokens lus, "
            f"{OUTPUT_TOKENS} écrits), modèle déjà chargé : environ **{reading + writing:.0f} s** "
            f"({reading:.0f} s de lecture + {writing:.0f} s d'écriture).",
            "",
        ]

    if report.embeddings is not None:
        e = report.embeddings
        lines += [
            "## Modèle d'embeddings",
            "",
            f"{e.passages} passages d'environ {EMBEDDING_PASSAGE_TOKENS} tokens, "
            f"par lots de {EMBEDDING_BATCH} : **{e.passages_per_second:.1f} passages/s** "
            f"({e.seconds:.1f} s).",
            "",
        ]

    if report.docling:
        lines += [
            "## Docling",
            "",
            "| Mode | Fichiers | Pages | Chargement (s) | s / page | Mémoire max du programme |",
            "|---|---|---|---|---|---|",
        ]
        for d in report.docling:
            mode = "OCR forcé (Apple, fr-FR)" if d.ocr else "sans OCR"
            lines.append(
                f"| {mode} | {d.files} | {d.pages} | {d.warmup_seconds:.1f} | "
                f"**{d.seconds_per_page:.2f}** | {d.peak_memory_mb:.0f} Mo |"
            )
        lines.append("")

    if report.memory is not None:
        w = report.memory
        lines += [
            "## Mémoire de la machine pendant Docling (OCR), modèle de chat chargé",
            "",
            "| | Avant | Pire moment |",
            "|---|---|---|",
            f"| Mémoire libre selon macOS | {w.before.free_percent} % | {w.min_free_percent} % |",
            f"| Swap utilisé | {w.before.swap_used_mb:.0f} Mo | {w.max_swap_used_mb:.0f} Mo |",
            "",
        ]

    if report.notes:
        lines += ["## Remarques", ""] + [f"- {note}" for note in report.notes] + [""]
    return "\n".join(lines)


# --- Orchestration ------------------------------------------------------------


def run_bench(
    config: Config,
    *,
    pdf_dir: Path | None,
    runs: int,
    log: Callable[[str], None],
) -> BenchReport:
    """Lance toutes les mesures et renvoie le rapport."""
    client = OllamaClient(config.ollama_host)
    report = BenchReport(
        day=date.today(),
        machine=read_machine_info(),
        ollama_version=client.version(),
        chat_model=config.chat_model,
        chat_details=client.model_details(config.chat_model),
        embedding_model=config.embedding_model,
        embedding_details=client.model_details(config.embedding_model),
        num_ctx=config.num_ctx,
    )

    log(f"Modèle de chat ({config.chat_model}), {runs} essais…")
    report.chat = bench_chat(client, config, runs, log)
    log(f"Modèle d'embeddings ({config.embedding_model})…")
    report.embeddings = bench_embeddings(client, config.embedding_model)

    pdf_paths = sorted(pdf_dir.glob("*.pdf")) if pdf_dir is not None else []
    if not pdf_paths:
        report.notes.append(
            "Docling non mesuré : indique un dossier de PDF publics avec `--pdf-dir`."
        )
        return report

    # Le modèle d'embeddings n'est pas utile pendant Docling : on libère sa mémoire.
    client.unload(config.embedding_model)
    log(f"Docling sans OCR ({len(pdf_paths)} PDF)…")
    report.docling.append(bench_docling(pdf_paths, ocr=False))

    log("Chargement du modèle de chat, puis Docling avec OCR forcé…")
    client.chat(
        config.chat_model, "Bonjour", num_ctx=config.num_ctx, num_predict=1, keep_alive="15m"
    )
    report.memory = MemoryWatch(before=read_memory())
    report.docling.append(bench_docling(pdf_paths, ocr=True, watch=report.memory))
    client.unload(config.chat_model)
    report.notes.append(
        "Le chargement de Docling inclut le téléchargement de ses modèles "
        "au tout premier lancement."
    )
    return report
