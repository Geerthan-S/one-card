"""Saves the average Param 2 vector of 320 real complaints that the grouping test never uses. Needs data/corpus.jsonl."""
import numpy as np

from onecard import db
from onecard.embed import embed
from scripts.evaluate_grouping import load, real_complaints

if __name__ == "__main__":
    db.init()
    rest = real_complaints(load("eval/grouping.txt"))[320:640]
    np.save("onecard/common.npy", embed([r["text"] for r in rest], "evaluation").mean(0).astype(np.float32))
