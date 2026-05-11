import os
import matplotlib.pyplot as plt
from collections import Counter

def get_extensions_from_folder(folder_path):
    """Returns a set of all lowercase extensions found in a folder."""
    found_exts = set()
    if os.path.exists(folder_path):
        for root, _, files in os.walk(folder_path):
            for filename in files:
                _, ext = os.path.splitext(filename)
                if ext:
                    found_exts.add(ext.lower())
    return found_exts

def analyze_and_beautify(primary_dir, secondary_dir):
    # 1. Logic: Identify what to exclude from the secondary folder
    existing_exts = get_extensions_from_folder(primary_dir)
    excluded = existing_exts.union({'.txt', '.html'})
    
    counts = Counter()

    # 2. Collect data from Primary Folder
    if os.path.exists(primary_dir):
        for root, _, files in os.walk(primary_dir):
            for filename in files:
                _, ext = os.path.splitext(filename)
                ext = ext.lower() if ext else 'no_ext'
                counts[ext] += 1

    # 3. Collect filtered data from Secondary Folder
    if os.path.exists(secondary_dir):
        for root, _, files in os.walk(secondary_dir):
            for filename in files:
                _, ext = os.path.splitext(filename)
                ext_lower = ext.lower()
                if ext_lower not in excluded:
                    final_ext = ext_lower if ext_lower else 'no_ext'
                    counts[final_ext] += 1

    if not counts:
        print("No files found matching the criteria.")
        return

    # 4. Prepare Data (Sorted by count ascending for horizontal layout)
    sorted_data = sorted(counts.items(), key=lambda item: item[1])
    labels, values = zip(*sorted_data)

    # 5. Beautified Plotting
    plt.style.use('ggplot') # Adds a clean background grid
    fig, ax = plt.subplots(figsize=(10, 8))
    
    # Create horizontal bars with a color gradient
    colors = plt.cm.viridis([i/len(labels) for i in range(len(labels))])
    bars = ax.barh(labels, values, color=colors, edgecolor='white', height=0.7)
    
    # Styling titles and labels
    ax.set_title(f'File Type Audit: {primary_dir} & {secondary_dir}', 
                 fontsize=16, fontweight='bold', pad=20, color='#333333')
    ax.set_xlabel('Total File Count', fontsize=12, fontweight='bold')
    ax.set_ylabel('Extension', fontsize=12, fontweight='bold')
    
    # Add data labels at the end of each bar
    for bar in bars:
        width = bar.get_width()
        ax.text(width + (max(values) * 0.01), bar.get_y() + bar.get_height()/2,
                f'{int(width)}', va='center', fontsize=10, fontweight='bold')

    plt.tight_layout()
    plt.show()

if __name__ == "__main__":
    # Ensure these folders exist in your directory
    analyze_and_beautify("sorted_categ", "crawled_data")