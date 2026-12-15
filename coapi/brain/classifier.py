"""Bounded prediction from JSON linear weights, without pickle or imported code."""
from collections import Counter
import math
import re
import sys

from .contracts import advisory, bounded_list, canonical, digest, object_keys, require, sha, text
from .features import decision_features


def classify(artifact, snapshot, *, expected_sha):
    sha(expected_sha)
    require(len(canonical(artifact).encode()) <= 16 * 1024 * 1024, "CLASSIFIER_BOUND")
    require(digest(artifact) == expected_sha, "CLASSIFIER_DIGEST_MISMATCH")
    object_keys(artifact, ("schema", "mode", "status", "datasetSha256", "sklearnVersion", "vocabulary", "idf", "classes",
                           "coefficients", "intercept", "featureVersion", "analyzer", "ngramRange", "promotionAllowed"))
    require(artifact["schema"] == "coapi.brain-classifier/v1" and artifact["status"] == "CANDIDATE_ONLY"
            and artifact["promotionAllowed"] is False, "CLASSIFIER_CONTRACT")
    require(artifact["mode"] in ("SYNTHETIC", "VERIFIED_EXPORT"), "CLASSIFIER_MODE")
    require(artifact["mode"] == "SYNTHETIC" or sys.platform == "linux", "CLASSIFIER_VPS_ONLY")
    require(artifact["featureVersion"] == "symptom-only/v1" and artifact["analyzer"] == "char"
            and artifact["ngramRange"] == [3, 5], "CLASSIFIER_FEATURE_VERSION")
    sha(artifact["datasetSha256"]); text(artifact["sklearnVersion"], 128)
    vocabulary = artifact["vocabulary"]
    require(isinstance(vocabulary, dict) and 1 <= len(vocabulary) <= 20000, "CLASSIFIER_VOCABULARY")
    require(all(isinstance(k, str) and 3 <= len(k) <= 5 and type(v) is int for k, v in vocabulary.items())
            and set(vocabulary.values()) == set(range(len(vocabulary))), "CLASSIFIER_VOCABULARY_INDEX")
    classes = bounded_list(artifact["classes"], 64, 2)
    for label in classes: text(label, 128)
    require(len(set(classes)) == len(classes), "CLASSIFIER_CLASSES")
    def vector(values, size):
        bounded_list(values, size, size)
        require(all(type(v) in (int, float) and math.isfinite(v) for v in values), "CLASSIFIER_WEIGHT_INVALID")
    vector(artifact["idf"], len(vocabulary))
    require(all(v > 0 for v in artifact["idf"]), "CLASSIFIER_IDF")
    count = 1 if len(classes) == 2 else len(classes)
    bounded_list(artifact["coefficients"], count, count); vector(artifact["intercept"], count)
    for row in artifact["coefficients"]: vector(row, len(vocabulary))
    features = decision_features(snapshot)
    # Match TfidfVectorizer char analyzer: lower case, collapse consecutive
    # whitespace, raw term counts, learned IDF, then L2 normalization.
    value = re.sub(r"\s\s+", " ", features["text"].lower())
    counts = Counter(value[start:start + size] for size in (3, 4, 5) for start in range(len(value) - size + 1))
    weighted = {vocabulary[k]: n * artifact["idf"][vocabulary[k]] for k, n in counts.items() if k in vocabulary}
    norm = math.sqrt(sum(v * v for v in weighted.values()))
    scores = [intercept + sum(row[i] * v / norm for i, v in weighted.items()) if norm else intercept
              for row, intercept in zip(artifact["coefficients"], artifact["intercept"])]
    require(all(math.isfinite(v) for v in scores), "CLASSIFIER_SCORE_INVALID")
    if len(classes) == 2: scores = [0.0, scores[0]]
    maximum = max(scores); exp = [math.exp(v - maximum) for v in scores]; total = sum(exp)
    ranking = sorted([dict(label=label, uncalibratedScore=value / total) for label, value in zip(classes, exp)],
                     key=lambda r: (-r["uncalibratedScore"], r["label"]))
    return advisory("coapi.brain-classification/v1", modelSha256=expected_sha, snapshotSha256=features["snapshotSha256"],
                    ranking=ranking, confidenceType="UNCALIBRATED_MODEL", outOfVocabulary=not weighted,
                    currentRootCauseVerified=False, promotionAllowed=False)
