"""Reproduce the aggregate-only cash-out chart and the separate accounting fixture."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE=Path(__file__).parent
data=json.loads((HERE.parent/"test.json").read_bytes())
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"svg.fonttype":"none","svg.hashsalt":"isobar-p4"})
fig,axes=plt.subplots(1,2,figsize=(11.8,4.5),width_ratios=[1.25,1],layout="constrained")
ax=axes[0]
order=["positive_surplus","positive_shortfall","negative_surplus","negative_shortfall"]
labels=["P > 0, surplus","P > 0, shortfall","P < 0, surplus","P < 0, shortfall"]
for j,(model,label,color) in enumerate((("windfor_residual","WINDFOR residual","#166d81"),("neural","Neural","#9c5b24"))):
    vals=[data["quadrants"][model][k][1]/data["eligible_days"]/1000 for k in order]
    offsets=np.arange(4)+(j-.5)*.34
    ax.barh(offsets,vals,height=.31,label=label,color=color)
    for y,v in zip(offsets,vals,strict=True):
        ax.text(max(0,v)+1.2,y,f"{v:+.3f}",va="center",fontsize=8,color="#293941")
ax.set_yticks(range(4),labels)
ax.invert_yaxis()
ax.set_xlim(-5,107)
ax.axvline(0,color="#46565d",lw=.8)
ax.set_xlabel("Mean signed cash-out contribution (£ thousands/day)")
ax.set_title("Held-out cash-out by price and imbalance",loc="left")
ax.legend(frameon=False,fontsize=9)
ax=axes[1]
h=np.arange(101)/100
g=20
for basis,price,label,color,style in ((0,-40,"Zero basis, P = −£40/MWh","#166d81","-"),(25,70,"P = K = £70/MWh","#9c5b24","--")):
    ax.plot(100*h,70*h*basis+price*(g-h*basis),label=label,color=color,lw=2.2,ls=style)
ax.set_title("Constructed checks · 20 MWh generated",loc="left")
ax.set_xlabel("Hedge (%)")
ax.set_ylabel("Gross revenue (£ per half-hour)")
ax.set_xlim(0,100)
ax.set_ylim(-1250,1900)
ax.legend(frameon=False,fontsize=9,loc="center")
for ax in axes:
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(axis="x",alpha=.12)
fig.savefig(HERE/"cashout.svg",metadata={"Date":None})
svg=HERE/"cashout.svg"
svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines())+"\n")
