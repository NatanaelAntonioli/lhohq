import re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

novelty = []
new_media_cumulative = []
skip_cumulative = []

media_count = 0
skip_count = 0

with open('crawler_log.txt', 'r', encoding='utf-8', errors='replace') as f:
    for line in f:
        if '[NEW MEDIA]' in line:
            media_count += 1
        elif '[-] Skip duplicate' in line:
            skip_count += 1
        m = re.search(r'\[Novelty Rate\]: ([\d.]+)%', line)
        if m:
            novelty.append(float(m.group(1)))
            new_media_cumulative.append(media_count)
            skip_cumulative.append(skip_count)

print(f"Points: {len(novelty)}, Final media: {media_count}, Final skips: {skip_count}")

step = 20
x = list(range(0, len(novelty), step))
nov_y = [novelty[i] for i in x]
media_y = [new_media_cumulative[i] for i in x]
skip_y = [skip_cumulative[i] for i in x]

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10), sharex=True)

# Top: novelty rate
ax1.plot(x, nov_y, linewidth=0.8, color='#4a90d9')
ax1.fill_between(x, nov_y, alpha=0.15, color='#4a90d9')
ax1.set_ylabel('Novelty Rate (%)', fontsize=11)
ax1.set_title('lhohq.info Crawl — Novelty Rate & Cumulative Activity', fontsize=14, fontweight='bold')
ax1.set_ylim(0, 105)
ax1.axhline(y=0.1, color='red', linestyle='--', linewidth=0.8, label='Stagnation threshold')
ax1.legend(fontsize=9)
ax1.grid(True, alpha=0.3)

# Bottom: cumulative media vs skips
ax2.plot(x, media_y, linewidth=1.0, color='#27ae60', label=f'Cumulative new media ({media_count:,})')
ax2.plot(x, skip_y, linewidth=1.0, color='#e74c3c', label=f'Cumulative duplicate skips ({skip_count:,})')
ax2.set_ylabel('Count', fontsize=11)
ax2.set_xlabel('Novelty Check #', fontsize=11)
ax2.legend(fontsize=9)
ax2.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig('novelty_plot.png', dpi=150)
print("Saved to novelty_plot.png")