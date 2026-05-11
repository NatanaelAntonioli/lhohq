import pandas as pd
import matplotlib.pyplot as plt

df = pd.read_csv(r"metadata.csv")  # <-- change this

software = (
    df["Software"].dropna()
    .str.strip().replace("", pd.NA).dropna()
    .value_counts()
)

fig, ax = plt.subplots(figsize=(10, 5))
bars = ax.barh(software.index[::-1], software.values[::-1], color="#3a7ebf")

for bar, val in zip(bars, software.values[::-1]):
    ax.text(bar.get_width() + 0.3, bar.get_y() + bar.get_height() / 2,
            str(val), va="center", fontsize=9)

ax.set_title("Software found in image metadata", fontweight="bold", fontsize=12)
ax.set_xlabel("Count")
ax.spines[["top", "right"]].set_visible(False)
ax.tick_params(axis="y", labelsize=9)

plt.tight_layout()
plt.show()