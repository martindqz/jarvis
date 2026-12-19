"""Tests des parties de `jarvis bench` qui ne dépendent ni d'Ollama ni de Docling."""

import json
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path

import httpx
import pytest

from jarvis.bench import (
    CHARS_PER_TOKEN,
    BenchReport,
    ChatBench,
    DoclingBench,
    EmbeddingBench,
    MachineInfo,
    MemorySample,
    MemoryWatch,
    bench_chat,
    filler_text,
    parse_swap_used_mb,
    read_machine_info,
    read_memory,
    render_report,
    tokens_per_second,
)
from jarvis.config import parse_config
from jarvis.ollama_client import OllamaClient


def fake_runner(outputs: dict[str, str]) -> Callable[[Sequence[str]], str]:
    def run(command: Sequence[str]) -> str:
        return outputs[command[-1]]

    return run


# --- Textes générés ----------------------------------------------------------


def test_filler_text_has_expected_size() -> None:
    text = filler_text(3000)
    assert 3000 * CHARS_PER_TOKEN <= len(text) < 3000 * CHARS_PER_TOKEN + 200


def test_filler_text_is_deterministic_and_varies_with_seed() -> None:
    assert filler_text(100, seed=1) == filler_text(100, seed=1)
    assert filler_text(100, seed=1) != filler_text(100, seed=2)


# --- Machine et mémoire ------------------------------------------------------


def test_read_machine_info() -> None:
    run = fake_runner(
        {
            "hw.model": "MacBookAir10,1",
            "machdep.cpu.brand_string": "Apple M1",
            "hw.memsize": str(16 * 1024**3),
            "-productVersion": "27.2.1",
        }
    )
    assert read_machine_info(run) == MachineInfo("MacBookAir10,1", "Apple M1", 16.0, "27.2.1")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("total = 2048.00M  used = 910.38M  free = 1137.62M  (encrypted)", 910.38),
        ("total = 4.00G  used = 1.50G  free = 2.50G  (encrypted)", 1536.0),
        ("total = 0,00M  used = 0,00M  free = 0,00M  (encrypted)", 0.0),
        ("total = 2048,00M  used = 512,50M  free = 1535,50M  (encrypted)", 512.5),
        ("total = 1024.00K  used = 512.00K  free = 512.00K", 0.5),
    ],
)
def test_parse_swap_used_mb(text: str, expected: float) -> None:
    assert parse_swap_used_mb(text) == pytest.approx(expected)


def test_parse_swap_used_mb_rejects_unknown_format() -> None:
    with pytest.raises(ValueError, match="inattendue"):
        parse_swap_used_mb("rien")


def test_read_memory() -> None:
    run = fake_runner(
        {
            "kern.memorystatus_level": "73",
            "vm.swapusage": "total = 1.00G  used = 0.50G  free = 0.50G",
        }
    )
    assert read_memory(run) == MemorySample(free_percent=73, swap_used_mb=512.0)


def test_memory_watch_keeps_worst_values() -> None:
    watch = MemoryWatch(before=MemorySample(70, 100.0))
    assert watch.min_free_percent == 70  # aucun échantillon : valeur d'avant
    watch.samples += [MemorySample(40, 300.0), MemorySample(55, 900.0)]
    assert watch.min_free_percent == 40
    assert watch.max_swap_used_mb == 900.0


# --- Calculs -----------------------------------------------------------------


def test_speeds() -> None:
    assert tokens_per_second(250, 25.0) == 10.0
    assert tokens_per_second(250, 0.0) == 0.0
    assert EmbeddingBench(100, 20.0).passages_per_second == 5.0
    assert DoclingBench(True, 2, 10, 5.0, 30.0, 2500.0).seconds_per_page == 3.0
    assert DoclingBench(False, 0, 0, 0.0, 0.0, 0.0).seconds_per_page == 0.0


# --- Mesure du chat avec un faux Ollama --------------------------------------


def test_bench_chat_unloads_before_each_run_and_varies_prompts() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={})
        return httpx.Response(
            200,
            json={
                "message": {"content": "ok"},
                "load_duration": 3_000_000_000,
                "prompt_eval_count": 3000,
                "prompt_eval_duration": 15_000_000_000,
                "eval_count": 250,
                "eval_duration": 25_000_000_000,
            },
        )

    client = OllamaClient("http://ollama.test", transport=httpx.MockTransport(handler))
    config = parse_config({"docs_dir": "/docs"}, Path("config.toml"))
    result = bench_chat(client, config, runs=2, log=lambda _: None, nonce=42)

    paths = [r.url.path for r in requests]
    assert paths == ["/api/generate", "/api/chat", "/api/chat"] * 2
    chats = [r for r in requests if r.url.path == "/api/chat"]
    prompts = [json.loads(r.content)["messages"][0]["content"] for r in chats]
    assert prompts[0] == prompts[2] == "Bonjour"  # question minuscule pour le chargement
    assert prompts[1] != prompts[3]  # consignes différentes d'un essai à l'autre
    assert prompts[1].startswith("Mesure 42, essai 0.")
    # Un autre nonce donne d'autres consignes : rien n'est réutilisé d'un lancement à l'autre.
    requests.clear()
    bench_chat(client, config, runs=1, log=lambda _: None, nonce=7)
    other = json.loads([r for r in requests if r.url.path == "/api/chat"][1].content)
    assert other["messages"][0]["content"] != prompts[1]
    assert len(result.load_seconds) == 2
    # Lecture chronométrée : durée réelle (quasi nulle ici) moins les 25 s de génération
    # annoncées par le faux serveur, donc négative ; on vérifie seulement le calcul.
    assert len(result.prompt_tokens_per_second) == 2
    assert result.chars_per_token[0] == pytest.approx(len(prompts[1]) / 3000)
    assert result.output_tokens_per_second == [10.0, 10.0]


# --- Rapport -----------------------------------------------------------------


def make_report() -> BenchReport:
    return BenchReport(
        day=date(2026, 12, 17),
        machine=MachineInfo("MacBookAir10,1", "Apple M1", 16.0, "27.2.1"),
        ollama_version="0.40.23",
        chat_model="qwen3.5:9b",
        chat_details={"format": "gguf", "parameter_size": "9B", "quantization_level": "Q4_K_M"},
        embedding_model="qwen3-embedding:0.6b",
        embedding_details={},
        num_ctx=8192,
    )


def test_render_minimal_report() -> None:
    text = render_report(make_report())
    assert text.startswith("# Mesures du 2026-12-17 : MacBookAir10,1")
    assert "Apple M1" in text
    assert "`qwen3.5:9b` (gguf, 9B, Q4_K_M)" in text
    assert "`qwen3-embedding:0.6b` (inconnu)" in text
    assert "## Modèle de chat" not in text
    assert "## Docling" not in text


def test_render_full_report() -> None:
    report = make_report()
    report.chat = ChatBench([3.0, 1.0], [3000, 3000], [200.0, 100.0], [10.0, 8.0], [5.5, 5.5])
    report.embeddings = EmbeddingBench(100, 20.0)
    report.docling = [
        DoclingBench(False, 2, 10, 4.0, 5.0, 1500.0),
        DoclingBench(True, 2, 10, 6.0, 30.0, 2500.0),
    ]
    report.memory = MemoryWatch(before=MemorySample(70, 100.0), samples=[MemorySample(30, 800.0)])
    report.notes.append("Une remarque.")
    text = render_report(report)

    assert "| Chargement à froid, chronométré (s) | **2.0** (3.0 / 1.0) |" in text
    assert "| Caractères par token | **5.5** (5.5 / 5.5) |" in text
    assert "| Génération (tokens/s) | **9.0** (10.0 / 8.0) |" in text
    assert "**5.0 passages/s**" in text
    assert "| sans OCR | 2 | 10 | 4.0 | **0.50** | 1500 Mo |" in text
    assert "| OCR forcé (Apple, fr-FR) | 2 | 10 | 6.0 | **3.00** | 2500 Mo |" in text
    assert "| Mémoire libre selon macOS | 70 % | 30 % |" in text
    assert "| Swap utilisé | 100 Mo | 800 Mo |" in text
    assert "- Une remarque." in text
