import pickle
import sys
import matplotlib.pyplot as plt

from extract_resplan import ROOT

# The original ResPlan visualization tools remain with the source dataset.
sys.path.insert(0, str(ROOT))
from resplan_utils import plot_plan, plot_plan_and_graph

with (ROOT / "ResPlan.pkl").open("rb") as file:
    data = pickle.load(file)

print(len(data))

plot_plan(data[0])
plt.show()

plot_plan_and_graph(data[0])
plt.show()

print(data[0].keys())
print(data[0]["graph"].nodes(data=True))
print(data[0]["graph"].edges(data=True))
