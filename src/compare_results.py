"""
Faza 6 — uporedna analiza performansi pre/posle optimizacije.

Učitava results_before.json i results_after.json (benchmark.py) i
generiše:
  - tabelu ubrzanja po upitu (konzola + results/comparison.csv)
  - grafik medijane vremena izvršavanja (pre/posle, log skala)
  - grafik broja pregledanih dokumenata (pre/posle, log skala)
"""

import csv
import json

import matplotlib.pyplot as plt
import numpy as np

from config import PROJECT_ROOT

RESULTS_DIR = PROJECT_ROOT / "results"

# paleta (dataviz skill: kategorijalni slotovi 1 i 4 — obe iznad 3:1 kontrasta)
COLOR_BEFORE = "#2a78d6"  # blue — slot 1
COLOR_AFTER = "#008300"  # green — slot 4
INK_PRIMARY = "#0b0b0b"
INK_MUTED = "#898781"
GRIDLINE = "#e1e0d9"

QUERY_LABELS = {
    "q1_productivity_by_work_mode": "Q1\nproduktivnost /\nwork_mode",
    "q2_category_by_occupation": "Q2\nkategorija /\nzanimanje",
    "q3_burnout_by_age_group": "Q3\nburnout /\nstarosna grupa",
    "q4_stress_fatigue_exhaustion_late_night": "Q4\nstres×umor →\niscrpljenost",
    "q5_high_risk_profile_share_by_occupation": "Q5\nprofil visokog\nrizika",
}


def load(label):
    with open(RESULTS_DIR / f"results_{label}.json", encoding="utf-8") as f:
        return json.load(f)


def _compact(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 1_000:
        return f"{n / 1_000:.0f}K"
    if n == 0:
        return "0"
    return f"{n:.2f}" if isinstance(n, float) and n < 1000 else f"{n:,.0f}"


def make_bar_chart(before, after, metric_path, title, ylabel, filename, is_time=False):
    names = list(QUERY_LABELS.keys())
    labels = [QUERY_LABELS[n] for n in names]

    def get(d, name):
        v = d[name]
        for key in metric_path:
            v = v[key]
        return v

    before_vals = [get(before, n) for n in names]
    after_vals = [get(after, n) for n in names]

    x = np.arange(len(names))
    width = 0.32

    fig, ax = plt.subplots(figsize=(10, 6), facecolor="#fcfcfb")
    ax.set_facecolor("#fcfcfb")

    bars_before = ax.bar(
        x - width / 2, before_vals, width, label="Pre optimizacije", color=COLOR_BEFORE, zorder=3
    )
    bars_after = ax.bar(
        x + width / 2, after_vals, width, label="Posle optimizacije", color=COLOR_AFTER, zorder=3
    )

    ax.set_ylabel(ylabel, color=INK_PRIMARY)
    ax.set_title(title, color=INK_PRIMARY, fontsize=13, fontweight="bold", pad=34)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.5, color=INK_PRIMARY)
    ax.tick_params(axis="y", colors=INK_MUTED)
    ax.grid(axis="y", color=GRIDLINE, linewidth=1, zorder=0)
    ax.set_axisbelow(True)
    ax.set_ylim(top=max(before_vals + after_vals) * 1.18)  # mesta za labele iznad bar-ova
    for spine in ["top", "right", "left"]:
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(INK_MUTED)

    for bars in (bars_before, bars_after):
        for bar in bars:
            h = bar.get_height()
            text = f"{h:.2f}s" if is_time else _compact(h)
            ax.annotate(
                text,
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.5,
                color=INK_PRIMARY,
            )

    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.legend(
        [bars_before, bars_after],
        ["Pre optimizacije", "Posle optimizacije"],
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.985),
        ncol=2,
        fontsize=9,
    )
    out_path = RESULTS_DIR / filename
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    print(f"Sačuvano: {out_path}")


def print_comparison_table(before, after):
    rows = []
    print(f"\n{'upit':45} {'pre (s)':>10} {'posle (s)':>10} {'ubrzanje':>10} {'docs pre':>12} {'docs posle':>12}")
    for name in QUERY_LABELS:
        t_before = before[name]["timing"]["median_seconds"]
        t_after = after[name]["timing"]["median_seconds"]
        d_before = before[name]["explain"]["totalDocsExamined"]
        d_after = after[name]["explain"]["totalDocsExamined"]
        speedup = t_before / t_after if t_after > 0 else float("inf")
        print(f"{name:45} {t_before:>10.3f} {t_after:>10.3f} {speedup:>9.1f}x {d_before:>12,} {d_after:>12,}")
        rows.append(
            {
                "upit": name,
                "vreme_pre_s": t_before,
                "vreme_posle_s": t_after,
                "ubrzanje": round(speedup, 2),
                "docs_examined_pre": d_before,
                "docs_examined_posle": d_after,
                "scan_pre": ",".join(before[name]["explain"]["stages"]),
                "scan_posle": ",".join(after[name]["explain"]["stages"]),
            }
        )

    csv_path = RESULTS_DIR / "comparison.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nTabela sačuvana: {csv_path}")


def main():
    before = load("before")
    after = load("after")

    print_comparison_table(before, after)

    make_bar_chart(
        before,
        after,
        metric_path=["timing", "median_seconds"],
        title="Vreme izvršavanja upita — pre vs posle optimizacije",
        ylabel="sekunde (medijana od 3 ponavljanja)",
        filename="chart_execution_time.png",
        is_time=True,
    )
    make_bar_chart(
        before,
        after,
        metric_path=["explain", "totalDocsExamined"],
        title="Broj pregledanih dokumenata — pre vs posle optimizacije",
        ylabel="totalDocsExamined",
        filename="chart_docs_examined.png",
        is_time=False,
    )


if __name__ == "__main__":
    main()
