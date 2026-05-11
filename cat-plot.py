import os
import matplotlib.pyplot as plt
import seaborn as sns

folder_path = "crawled_categories"  # <-- Your folder path

# 1. Data Collection
counts = {
    entry.name: sum(1 for f in os.scandir(entry.path) if f.is_file())
    for entry in sorted(os.scandir(folder_path), key=lambda e: e.name)
    if entry.is_dir()
}

if not counts:
    print("No subdirectories found.")
    exit()

labels, values = list(counts.keys()), list(counts.values())
total = sum(values)

# 2. Styling Setup
sns.set_theme(style="whitegrid")
# Create a unique color palette for the number of items we have
colors = sns.color_palette("husl", len(labels))

# 3. Figure Creation
fig, ax = plt.subplots(figsize=(10, 8), dpi=100)

# Create the pie chart (Donut style)
wedges, texts, autotexts = ax.pie(
    values,
    labels=None,  # Labels moved to legend for cleanliness
    autopct=lambda p: f'{p:.1f}%' if p > 3 else '', # Only show % if large enough
    startangle=140,
    colors=colors,
    pctdistance=0.82,
    explode=[0.03] * len(labels), # Slight uniform separation
    wedgeprops={'width': 0.4, 'edgecolor': 'w', 'linewidth': 1} # Makes it a donut
)

# 4. Beautify Labels & Text
plt.setp(autotexts, size=9, weight="bold", color="black")

# 5. Legend with Counts
# We format the legend to show 'Category: 1,234 (15%)'
legend_labels = [f"{l}: {v:,} ({v/total:.1%})" for l, v in zip(labels, values)]

ax.legend(
    wedges, 
    legend_labels,
    title="Categories",
    loc="center left",
    bbox_to_anchor=(1, 0, 0.5, 1),
    fontsize=10,
    frameon=False
)

# 6. Title and Layout
ax.set_title(
    f"Distribution of Files: {os.path.basename(folder_path)}",
    pad=20,
    fontsize=16,
    weight='bold',
    loc='center'
)

# Add a total count in the center of the donut
ax.text(0, 0, f'Total Files\n{total:,}', ha='center', va='center', fontsize=12, weight='bold')

plt.tight_layout()
plt.show()