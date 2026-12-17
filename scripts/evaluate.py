"""Scores routing on real Bengaluru complaints with Param 2. The limit is chosen on the dev half and scored on the test half."""
import json
import random
import re
from pathlib import Path

import numpy as np

from onecard import core, db
from onecard.embed import embed

# Two plain sentences each, written from the type names only.
DEPARTMENTS = {
    "Clearance Of Garbage Dump Or Black Spot": "Removes garbage dumped on streets and empty plots. Clears spots where waste piles up again and again.",
    "Fixing/Reparing Potholes": "Repairs potholes in roads. Fills holes and broken patches that are dangerous to vehicles.",
    "Maintenance/Repair Of Streetlights": "Repairs street lights that do not work. Handles dark streets and broken lamp posts.",
    "Stray Dog Sterilisation/Animal Birth Control (ABC)": "Handles stray dogs that bite, chase or bark. Catches and sterilises street dogs.",
    "Fogging (Mosquito Menace) Or Pest Control": "Controls mosquitoes and pests. Sprays and fogs areas where mosquitoes breed.",
}
PER_TYPE = 140
# Real types that none of the five departments handles: these should wait for an officer.
NO_DEPARTMENT = ["Regular Water Supply", "Regular Supply Of Electricity", "Noise Pollution", "Riding Without A Helmet"]


def word_vectors(texts):
    """The comparison without any model: words weighted by how rare they are (TF-IDF), unit length."""
    words = [re.findall(r"\w+", t.lower()) for t in texts]
    vocab = {w: i for i, w in enumerate(sorted({w for ws in words for w in ws}))}
    counts = np.zeros((len(texts), len(vocab)), np.float32)
    for row, ws in enumerate(words):
        for w in ws:
            counts[row, vocab[w]] += 1
    weights = counts * np.log(len(texts) / (counts > 0).sum(0))
    return weights / np.maximum(np.linalg.norm(weights, axis=1, keepdims=True), 1e-9)


def routing(items, limit=None):
    """The rule the app runs (core.best_department): the closest department if it reaches the limit, otherwise the
    keyword step (one department named by its plain words, and close enough), otherwise held back for an officer."""
    names = list(DEPARTMENTS)
    vectors, dept_vectors = embed([t for _, t in items], "evaluation"), embed(list(DEPARTMENTS.values()), "evaluation")
    scores = vectors @ dept_vectors.T
    truth, best, top = np.array([names.index(t) for t, _ in items]), scores.argmax(1), scores.max(1)
    if limit is None:
        return best, top, truth
    pick = app_rule([t for _, t in items], vectors, dept_vectors, limit)
    sent = pick >= 0
    closest_sent = top >= limit
    return {"limit": limit, "accuracy_no_limit": float((best == truth).mean()), "sent": float(sent.mean()),
            "right_when_sent": float((pick == truth)[sent].mean()),
            "sent_by_keyword_step": int((sent & ~closest_sent).sum()),
            "right_by_keyword_step": int(((pick == truth) & sent & ~closest_sent).sum()),
            "closest_only": {"sent": float(closest_sent.mean()), "right_when_sent": float((best == truth)[closest_sent].mean())},
            "by_department": {n: float((best == truth)[truth == k].mean()) for k, n in enumerate(names)}}


def app_rule(texts, vectors, dept_vectors, limit):
    """Index of the department the app would pick for each text, or -1 when it waits. Uses saved vectors only."""
    from scripts.sample_data import NAMES  # the app's names for these five departments; the keyword step uses them
    depts = [{"id": k, "name": n} for k, n in enumerate(NAMES)]
    out = []
    for text, vector in zip(texts, vectors):
        scores = dept_vectors @ vector
        if scores.max() >= limit:
            out.append(int(scores.argmax()))
        else:
            # The app looks for the words in the text as sent and in the masked text sent to the model.
            named = core.word_department([text, core.model_text(core.mask(text))], vector, depts, dept_vectors)
            out.append(named["id"] if named else -1)
    return np.array(out)


def main():
    db.init()
    by_type = {t: [] for t in [*DEPARTMENTS, *NO_DEPARTMENT]}
    for line in open("data/corpus.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["source"] == "i_change_my_city" and r["label"] in by_type:
            by_type[r["label"]].append(r["text"])
    real = [(t, x) for t in DEPARTMENTS for xs in [by_type[t]] for x in random.Random(2).sample(xs, min(PER_TYPE, len(xs)))]
    random.Random(3).shuffle(real)
    half = len(real) // 2
    homeless = [x for t in NO_DEPARTMENT for x in random.Random(2).sample(by_type[t], min(PER_TYPE, len(by_type[t])))]
    random.Random(3).shuffle(homeless)
    homeless_vectors, dept_vectors = embed(homeless, "evaluation"), embed(list(DEPARTMENTS.values()), "evaluation")
    closest = (homeless_vectors @ dept_vectors.T).max(1)
    middle = len(homeless) // 2
    best, top, truth = routing(real[:half])
    # The limit that is best on average at sending the right ones and holding back the ones with no department
    fit = max((round(float(x), 2) for x in np.arange(0.5, 0.76, 0.01)),
              key=lambda x: ((best == truth) & (top >= x)).mean() + (closest[:middle] < x).mean())
    test = real[half:]
    words = word_vectors([t for _, t in test] + list(DEPARTMENTS.values()))
    by_words = (words[:len(test)] @ words[len(test):].T).argmax(1)
    result = {
        "dev": half, "test": len(real) - half, "no_department_test": len(homeless) - middle,
        "held_back_current": float((app_rule(homeless[middle:], homeless_vectors[middle:], dept_vectors, core.DEPARTMENT_FIT) < 0).mean()),
        "held_back_closest_only": float((closest[middle:] < core.DEPARTMENT_FIT).mean()),
        "held_back_tuned": float((app_rule(homeless[middle:], homeless_vectors[middle:], dept_vectors, fit) < 0).mean()),
        "rule": "closest department at the limit, then the keyword step (core.DEPARTMENT_WORDS, core.WORD_FIT); "
                "the keyword step was added after the first scoring",
        "word_matching_accuracy": float((by_words == np.array([list(DEPARTMENTS).index(t) for t, _ in test])).mean()),
        "routing_current": routing(real[half:], core.DEPARTMENT_FIT), "routing_tuned": routing(real[half:], fit),
    }
    Path("results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
