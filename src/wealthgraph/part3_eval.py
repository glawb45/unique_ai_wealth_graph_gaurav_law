"""Part 3: measure the classifier against the hand labels -> outputs/part3_evaluation.md

Reports per-class precision/recall for the base layer (Form D + ADV only) and the enriched
layer (+ GLEIF + website), a confusion matrix, bootstrap 95% CIs (n=50 is small), every
misclassified record with the classifier's reasons, and, if present, Cohen's kappa between
the human labels and an LLM second annotator (data/labels/llm_labels.csv).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score, confusion_matrix, precision_recall_fscore_support

from .config import LABELS, OUTPUTS
from .labels import CATEGORIES, load_labels

BOOT = 2000
RNG = np.random.default_rng(7)


def _metrics(y_true, y_pred) -> pd.DataFrame:
    p, r, f, n = precision_recall_fscore_support(y_true, y_pred, labels=CATEGORIES,
                                                 zero_division=0)
    df = pd.DataFrame({"class": CATEGORIES, "precision": p, "recall": r, "f1": f, "n_true": n})
    df["n_pred"] = [int((np.asarray(y_pred) == c).sum()) for c in CATEGORIES]
    return df


def _boot_ci(y_true, y_pred, cls: str) -> tuple[str, str]:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    ps, rs = [], []
    for _ in range(BOOT):
        idx = RNG.integers(0, len(y_true), len(y_true))
        t, pr = y_true[idx], y_pred[idx]
        if (pr == cls).any():
            ps.append(((pr == cls) & (t == cls)).sum() / (pr == cls).sum())
        if (t == cls).any():
            rs.append(((pr == cls) & (t == cls)).sum() / (t == cls).sum())
    def fmt(xs):
        return f"{np.percentile(xs, 2.5):.2f}-{np.percentile(xs, 97.5):.2f}" if xs else "n/a"
    return fmt(ps), fmt(rs)


def _section(title: str, y_true, y_pred) -> list[str]:
    m = _metrics(y_true, y_pred)
    cis = [_boot_ci(y_true, y_pred, c) for c in CATEGORIES]
    m["precision_95ci"] = [c[0] for c in cis]
    m["recall_95ci"] = [c[1] for c in cis]
    acc = float((np.asarray(y_true) == np.asarray(y_pred)).mean())
    macro = m[["precision", "recall", "f1"]].mean()
    cm = pd.DataFrame(confusion_matrix(y_true, y_pred, labels=CATEGORIES),
                      index=[f"true {c}" for c in CATEGORIES],
                      columns=[f"pred {c}" for c in CATEGORIES])
    # 'operating vs everything else' is the decision a banker cares about
    op_t = np.asarray(y_true) == "operating"
    op_p = np.asarray(y_pred) == "operating"
    op_prec = (op_t & op_p).sum() / max(op_p.sum(), 1)
    op_rec = (op_t & op_p).sum() / max(op_t.sum(), 1)
    return [
        f"## {title}", "",
        f"Accuracy {acc:.2f} · macro precision {macro.precision:.2f} · macro recall "
        f"{macro.recall:.2f} · **operating-vs-rest precision {op_prec:.2f}, recall {op_rec:.2f}**",
        "", m.round(2).to_markdown(index=False), "", cm.to_markdown(), "",
    ]


def evaluate(con) -> None:
    OUTPUTS.mkdir(exist_ok=True)
    out = OUTPUTS / "part3_evaluation.md"
    lab = load_labels()
    if lab.empty:
        out.write_text("# Part 3 evaluation\n\nNo hand labels yet: fill in "
                       "data/labels/label_sample_50.csv (see LABELLING_GUIDE.md) and re-run.\n")
        return
    con.register("_lab", lab[["cik", "label", "confidence", "reason"]])
    df = con.execute("""
        SELECT l.*, i.entity_name, b.predicted_class AS pred_base,
               f.predicted_class AS pred_final, f.layer, f.reasons AS final_reasons,
               f.margin AS final_margin
        FROM _lab l JOIN issuers i USING (cik)
        JOIN classified_base b USING (cik) JOIN classified_final f USING (cik)""").df()
    con.unregister("_lab")
    df.to_csv(OUTPUTS / "part3_predictions_vs_labels.csv", index=False)

    lines = ["# Part 3: classifier vs 50 hand labels", "",
             f"Labelled records: {len(df)} (label distribution: "
             f"{df.label.value_counts().to_dict()}). Sample drawn by hash-ordered random draw "
             "BEFORE the classifier was written; rules were tuned only on other issuers.", ""]
    lines += _section("Base layer: Form D + SEC adviser roster (applied to all 70k issuers)",
                      df.label, df.pred_base)
    lines += _section("Enriched layer: + GLEIF + company website (applied to looked-up subset)",
                      df.label, df.pred_final)
    hi = df[df.confidence.fillna("").str.lower() == "high"]
    if len(hi) and len(hi) < len(df):
        lines += _section(f"Enriched layer, high-confidence labels only (n={len(hi)})",
                          hi.label, hi.pred_final)
    err = df[df.label != df.pred_final]
    lines += ["## Misclassified records (enriched layer)", "",
              err[["entity_name", "label", "pred_final", "confidence", "reason", "final_reasons"]]
              .to_markdown(index=False), ""]

    llm_path = LABELS / "llm_labels.csv"
    if llm_path.exists():
        llm = pd.read_csv(llm_path, dtype={"cik": str})
        j = df.merge(llm[["cik", "llm_label"]], on="cik")
        j = j[j.llm_label.isin(CATEGORIES)]
        if len(j):
            k_h = cohen_kappa_score(j.label, j.llm_label)
            k_c = cohen_kappa_score(j.pred_final, j.llm_label)
            k_hc = cohen_kappa_score(j.label, j.pred_final)
            boots = []
            for _ in range(BOOT):
                idx = RNG.integers(0, len(j), len(j))
                s = j.iloc[idx]
                if s.label.nunique() > 1 or s.llm_label.nunique() > 1:
                    boots.append(cohen_kappa_score(s.label, s.llm_label))
            lines += ["## Inter-annotator agreement (Cohen's kappa)", "",
                      f"- human vs LLM ({llm.get('model', pd.Series(['?'])).iloc[0]}): "
                      f"**{k_h:.2f}** (95% CI {np.nanpercentile(boots, 2.5):.2f}-"
                      f"{np.nanpercentile(boots, 97.5):.2f}, n={len(j)})",
                      f"- human vs classifier: {k_hc:.2f}",
                      f"- LLM vs classifier: {k_c:.2f}", "",
                      "Kappa measures agreement beyond chance, not accuracy. Human-vs-LLM "
                      "agreement indicates how clear-cut the four-way taxonomy is.", ""]
    out.write_text("\n".join(lines) + "\n")
