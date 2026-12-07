"""Versioned local evidence embeddings. Permissions/hard filters precede retrieval."""

import hashlib
import math
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.db.models.signals import m2m_changed, post_save, pre_delete
from django.dispatch import receiver

from .models import EngineeringAssertion, EngineeringEmbedding, EngineeringEvidence

MODEL_ID = "minishlab/potion-base-8M"
MODEL_REVISION = "bf8b056651a2c21b8d2565580b8569da283cab23"
MODEL_VERSION = MODEL_ID + "@" + MODEL_REVISION + ":evidence-v1"
DIMENSIONS = 256


class SemanticUnavailable(Exception):
    pass


@lru_cache(maxsize=2)
def load_model(path):
    folder = Path(path)
    if not all(
        (folder / name).is_file() for name in ["config.json", "tokenizer.json", "model.safetensors"]
    ):
        raise SemanticUnavailable(
            "Semantic model is not prepared. Run prepare_engineering_semantics."
        )
    try:
        from model2vec import StaticModel

        # A local directory only: requests never fetch model files or send evidence externally.
        return StaticModel.from_pretrained(folder)
    except Exception as error:
        raise SemanticUnavailable("The local semantic model could not be loaded.") from error


def embed(texts):
    try:
        model = load_model(str(settings.ENGINEERING_EMBEDDING_PATH))
        vectors = model.encode(texts).tolist()
        if len(vectors) != len(texts):
            raise ValueError("Invalid embedding batch.")
        result = []
        for vector in vectors:
            if len(vector) != DIMENSIONS or not all(math.isfinite(v) for v in vector):
                raise ValueError("Invalid embedding dimensions.")
            norm = math.sqrt(sum(value * value for value in vector))
            result.append([value / norm for value in vector] if norm else [0.0] * DIMENSIONS)
        return result
    except SemanticUnavailable:
        raise
    except Exception as error:
        raise SemanticUnavailable("Local semantic inference is unavailable.") from error


def passage(assertion):
    # Only this achievement and its sources, never pedigree or unrelated profile data.
    parts = [assertion.finding]
    parts += [
        fact.get("value", "")
        for key, fact in assertion.details.items()
        if key not in {"employment_company", "demonstrated_date"}
    ]
    parts += [excerpt.quote for excerpt in assertion.evidence.all()]
    return "\n".join(dict.fromkeys(part.strip() for part in parts if part.strip()))[:12000]


def retrieve(query, candidate_rows):
    if not query.strip():
        return candidate_rows
    if not settings.ENGINEERING_SEMANTIC_ENABLED:
        raise SemanticUnavailable(
            "Semantic search is disabled. Clear the problem field to use structured filters."
        )
    from .engineering_context import CONTEXTUAL_SIGNALS

    assertions = {
        a.pk: a
        for row in candidate_rows
        for a in row["assertions"]
        if a.status != "not_established"
        and a.signal.key not in CONTEXTUAL_SIGNALS
        and any(e.quote.strip() and e.quote in e.source.original_text for e in a.evidence.all())
    }
    if len(assertions) > settings.ENGINEERING_SEMANTIC_MAX_ASSERTIONS:
        raise SemanticUnavailable(
            "Too much evidence for local retrieval. Narrow the structured filters."
        )
    # No passage is unknown relevance, not a demonstrated semantic mismatch.
    unknown_rows = [
        row
        for row in candidate_rows
        if "candidate" in row and not any(a.pk in assertions for a in row["assertions"])
    ]
    for row in unknown_rows:
        row["review_required"] = True
        row.setdefault("missing", []).append(
            "Problem relevance: Not Established; no eligible engineering evidence"
        )
    if not assertions:
        return unknown_rows
    cached = {
        item.assertion_id: item
        for item in EngineeringEmbedding.objects.filter(
            assertion_id__in=assertions, model_version=MODEL_VERSION
        )
    }
    vectors, pending = {}, []
    for pk, assertion in assertions.items():
        text = passage(assertion)
        digest = hashlib.sha256(text.encode()).hexdigest()
        item = cached.get(pk)
        if (
            item
            and item.source_hash == digest
            and isinstance(item.vector, list)
            and len(item.vector) == DIMENSIONS
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in item.vector)
        ):
            vectors[pk] = item.vector
        else:
            pending.append((pk, text, digest))
    for offset in range(0, len(pending), 64):
        batch = pending[offset : offset + 64]
        encoded = embed([text for _, text, _ in batch])
        for (pk, _, digest), vector in zip(batch, encoded, strict=True):
            EngineeringEmbedding.objects.update_or_create(
                assertion_id=pk,
                model_version=MODEL_VERSION,
                source_hash=digest,
                defaults={"vector": vector},
            )
            EngineeringEmbedding.objects.filter(
                assertion_id=pk, model_version=MODEL_VERSION
            ).exclude(source_hash=digest).delete()
            vectors[pk] = vector
    query_vector = embed([query])[0]
    scores = {
        pk: sum(a * b for a, b in zip(query_vector, vector, strict=True))
        for pk, vector in vectors.items()
    }
    output = list(unknown_rows)
    for row in candidate_rows:
        if row in unknown_rows:
            continue
        ordered = sorted(
            [
                a
                for a in row["assertions"]
                if scores.get(a.pk, -1) >= settings.ENGINEERING_SEMANTIC_MIN_SIMILARITY
            ],
            key=lambda a: (-scores[a.pk], a.pk),
        )
        unique = {}
        for assertion in ordered:
            unique.setdefault(passage(assertion).casefold(), assertion)
        matching = list(unique.values())[:3]
        if not matching:
            # Similarity is not evidence that an unknown required capability is absent.
            # Keep the existing review outcome without claiming a semantic match.
            if row.get("review_required"):
                row.setdefault("missing", []).append(
                    "Problem relevance: Not Established; no matching source passage found"
                )
                output.append(row)
            continue
        row["semantic_matches"] = matching
        row["ranking"]["semantic_similarity"] = scores[matching[0].pk]
        row["ranking"]["version"] = "local-semantic-evidence-v1"
        row["reasons"].insert(
            0, "Related engineering evidence found by meaning; review the original claims below."
        )
        output.append(row)
    return output


@receiver(post_save, sender=EngineeringAssertion, dispatch_uid="invalidate_assertion_embeddings")
def assertion_changed(sender, instance, **kwargs):
    EngineeringEmbedding.objects.filter(assertion=instance).delete()


@receiver(
    m2m_changed,
    sender=EngineeringAssertion.evidence.through,
    dispatch_uid="invalidate_assertion_evidence_embeddings",
)
def evidence_links_changed(sender, instance, action, reverse, pk_set, **kwargs):
    if action not in {"pre_add", "pre_remove", "pre_clear"}:
        return
    if not reverse:
        EngineeringEmbedding.objects.filter(assertion=instance).delete()
    elif action == "pre_clear":
        EngineeringEmbedding.objects.filter(assertion__evidence=instance).delete()
    else:
        EngineeringEmbedding.objects.filter(assertion_id__in=pk_set or []).delete()


@receiver(
    pre_delete, sender=EngineeringEvidence, dispatch_uid="invalidate_deleted_evidence_embeddings"
)
def evidence_deleted(sender, instance, **kwargs):
    EngineeringEmbedding.objects.filter(assertion__evidence=instance).delete()
