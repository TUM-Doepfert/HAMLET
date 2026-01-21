import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

# Example data (could contain negatives)
designs = [f'D{i}' for i in range(1, 9)]
cs = np.array([0, -2, -6, -3, -1, 1, 3, 5])  # Δ consumer change (k€)
ps = np.array([0, 3, 5, 8, 10, 12, 14, 16])  # Δ producer change (k€)
rc = np.array([0, 1, 3, 2, 2, 3, 4, 6])  # Δ redispatch cost (k€)  (positive means cost higher)

delta_df = pd.DataFrame({'ΔCons': cs, 'ΔProd': ps, 'ΔRC': rc}, index=designs)

fig, ax = plt.subplots(figsize=(6, 3))

cons_col = '#A5D6A7'  # light green
prod_col = '#2E7D78'  # dark teal
rc_col = '#F15854'  # red

# Plot stacked positives and negatives separately for clarity
# Approach: stack component wise with bottom arrays
bottom_pos = np.zeros(len(designs))
bottom_neg = np.zeros(len(designs))

# Δ Cons
pos_mask = delta_df['ΔCons'] >= 0
neg_mask = ~pos_mask
ax.bar(np.array(designs)[pos_mask], delta_df['ΔCons'][pos_mask],
       bottom=bottom_pos[pos_mask], color=cons_col, label='Δ Consumer change')
ax.bar(np.array(designs)[neg_mask], delta_df['ΔCons'][neg_mask],
       bottom=bottom_neg[neg_mask] + delta_df['ΔCons'][neg_mask], color=cons_col)

bottom_pos += np.clip(delta_df['ΔCons'], 0, None)
bottom_neg += np.clip(delta_df['ΔCons'], None, 0)

# Δ Prod
pos_mask = delta_df['ΔProd'] >= 0
neg_mask = ~pos_mask
ax.bar(np.array(designs)[pos_mask], delta_df['ΔProd'][pos_mask],
       bottom=bottom_pos[pos_mask], color=prod_col, label='Δ Producer change')
ax.bar(np.array(designs)[neg_mask], delta_df['ΔProd'][neg_mask],
       bottom=bottom_neg[neg_mask] + delta_df['ΔProd'][neg_mask], color=prod_col)

bottom_pos += np.clip(delta_df['ΔProd'], 0, None)
bottom_neg += np.clip(delta_df['ΔProd'], None, 0)

# −ΔRC
minus_rc = -delta_df['ΔRC']
pos_mask = minus_rc >= 0
neg_mask = ~pos_mask
ax.bar(np.array(designs)[pos_mask], minus_rc[pos_mask],
       bottom=bottom_pos[pos_mask], color=rc_col, label='− Δ Redispatch change')
ax.bar(np.array(designs)[neg_mask], minus_rc[neg_mask],
       bottom=bottom_neg[neg_mask] + minus_rc[neg_mask], color=rc_col)

totals = delta_df['ΔCons'] + delta_df['ΔProd'] - delta_df['ΔRC']
for x, tot in zip(designs, totals):
    ax.text(x, tot + (2 if tot >= 0 else -2), f'{tot:+.0f}', ha='center',
            va='bottom' if tot >= 0 else 'top', fontsize=8)

ax.axhline(0, color='black', lw=0.6)
ax.set_ylabel('Δ Welfare vs D1 [k€]')
ax.set_xlabel('Market Design')
ax.yaxis.grid(True, ls=':', lw=0.4, color='grey', alpha=0.6)
ax.legend(frameon=False, fontsize=8, ncol=2)
plt.tight_layout()
plt.show()