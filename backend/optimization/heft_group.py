import numpy as np

task_ids = [
"Dog-Body",
"Dog-Connect-Body-Neck",
"Dog-Hammer-Body-Neck",
"Dog-Neck",
"Dog-Hammer-Neck",
"Dog-Turn-Body",
"Dog-R-Pin-Right-Wheel",
"Dog-R-Hammer-Pin-Right",
"Dog-R-Pin-Left-Wheel",
"Dog-R-Hammer-Pin-Left",
"Dog-R-Red-Wheel-Right",
"Dog-R-Green-Wheel-Left",
"Dog-R-Nut-Right",
"Dog-R-Hammer-Nut-Right",
"Dog-R-Nut-Left",
"Dog-R-Hammer-Nut-Left",
"Dog-Turn-From-R-To-L",
"Dog-L-Pin-Right-Wheel",
"Dog-L-Hammer-Pin-Right",
"Dog-L-Pin-Left-Wheel",
"Dog-L-Hammer-Pin-Left",
"Dog-L-Blue-Wheel-Right",
"Dog-L-Yellow-Wheel-Left",
"Dog-L-Nut-Right",
"Dog-L-Hammer-Nut-Right",
"Dog-L-Nut-Left",
"Dog-L-Hammer-Nut-Left",
"Dog-Turn-Final-Position",
"WF-Back",
"WF-Connection-Pin",
"WF-Hammer-Pin",
"WF-Base",
"WF-Hammer-Base",
"WF-Turn-Final_Position",
"Art-Base",
"Art-Pin-Right",
"Art-Hammer-Pin-Right",
"Art-Pin-Middle",
"Art-Hammer-Pin-Middle",
"Art-Pin-Left",
"Art-Hammer-Pin-Left",
"Art-2-Block",
"Art-Hammer-2-Block",
"Art-1-Block",
"Art-Hammer-1-Block",
"Verification_Dog",
"Verification_WF",
"Verification_Art",
"Verification_All"
]

dependencies = {
"Dog-Body": [],
"Dog-Connect-Body-Neck": ["Dog-Body"],
"Dog-Hammer-Body-Neck": ["Dog-Connect-Body-Neck"],
"Dog-Neck": ["Dog-Hammer-Body-Neck"],
"Dog-Hammer-Neck": ["Dog-Neck"],
"Dog-Turn-Body": ["Dog-Hammer-Neck"],
"Dog-R-Pin-Right-Wheel": ["Dog-Turn-Body"],
"Dog-R-Hammer-Pin-Right": ["Dog-R-Pin-Right-Wheel"],
"Dog-R-Pin-Left-Wheel": ["Dog-Turn-Body"],
"Dog-R-Hammer-Pin-Left": ["Dog-R-Pin-Left-Wheel"],
"Dog-R-Red-Wheel-Right": ["Dog-R-Hammer-Pin-Right"],
"Dog-R-Green-Wheel-Left": ["Dog-R-Hammer-Pin-Left"],
"Dog-R-Nut-Right": ["Dog-R-Red-Wheel-Right"],
"Dog-R-Hammer-Nut-Right": ["Dog-R-Nut-Right"],
"Dog-R-Nut-Left": ["Dog-R-Green-Wheel-Left"],
"Dog-R-Hammer-Nut-Left": ["Dog-R-Nut-Left"],
"Dog-Turn-From-R-To-L": ["Dog-R-Hammer-Nut-Right", "Dog-R-Hammer-Nut-Left"],
"Dog-L-Pin-Right-Wheel": ["Dog-Turn-From-R-To-L"],
"Dog-L-Hammer-Pin-Right": ["Dog-L-Pin-Right-Wheel"],
"Dog-L-Pin-Left-Wheel": ["Dog-Turn-From-R-To-L"],
"Dog-L-Hammer-Pin-Left": ["Dog-L-Pin-Left-Wheel"],
"Dog-L-Blue-Wheel-Right": ["Dog-L-Hammer-Pin-Right"],
"Dog-L-Yellow-Wheel-Left": ["Dog-L-Hammer-Pin-Left"],
"Dog-L-Nut-Right": ["Dog-L-Blue-Wheel-Right"],
"Dog-L-Hammer-Nut-Right": ["Dog-L-Nut-Right"],
"Dog-L-Nut-Left": ["Dog-L-Yellow-Wheel-Left"],
"Dog-L-Hammer-Nut-Left": ["Dog-L-Nut-Left"],
"Dog-Turn-Final-Position": ["Dog-L-Hammer-Nut-Right", "Dog-L-Hammer-Nut-Left"],
"WF-Back": [],
"WF-Connection-Pin": ["WF-Back"],
"WF-Hammer-Pin": ["WF-Connection-Pin"],
"WF-Base": ["WF-Hammer-Pin"],
"WF-Hammer-Base": ["WF-Base"],
"WF-Turn-Final_Position": ["WF-Hammer-Base"],
"Art-Base": [],
"Art-Pin-Right": ["Art-Base"],
"Art-Hammer-Pin-Right": ["Art-Pin-Right"],
"Art-Pin-Middle": ["Art-Base"],
"Art-Hammer-Pin-Middle": ["Art-Pin-Middle"],
"Art-Pin-Left": ["Art-Base"],
"Art-Hammer-Pin-Left": ["Art-Pin-Left"],
"Art-2-Block": ["Art-Hammer-Pin-Right", "Art-Hammer-Pin-Middle"],
"Art-Hammer-2-Block": ["Art-2-Block"],
"Art-1-Block": ["Art-Hammer-Pin-Left"],
"Art-Hammer-1-Block": ["Art-1-Block"],
"Verification_Dog": ["Dog-Turn-Final-Position"],
"Verification_WF": ["WF-Turn-Final_Position"],
"Verification_Art": ["Art-Hammer-1-Block", "Art-Hammer-2-Block"],
"Verification_All": ["Verification_Dog", "Verification_WF", "Verification_Art"]
}


w_array = [
[18.054,     8.08925,   8.08925],    # 0 Dog-Body
[16.732,     8.29925,   8.29925],    # 1 Dog-Connect-Body-Neck
[100,    4.4345,    4.4345],     # 2 Dog-Hammer-Body-Neck
[17.005,     6.87575,   6.87575],    # 3 Dog-Neck
[100,    4.78975,   4.78975],    # 4 Dog-Hammer-Neck
[100,    7.945,     7.945],      # 5 Dog-Turn-Body
[18.05,      7.21325,   7.21325],    # 6 Dog-R-Pin-Right-Wheel
[100,   4.26125,   4.26125],    # 7 Dog-R-Hammer-Pin-Right
[19.1105,    7.50425,   7.50425],    # 8 Dog-R-Pin-Left-Wheel
[100,     4.54625,   4.54625],    # 9 Dog-R-Hammer-Pin-Left
[17.2885,    6.81525,   6.81525],    # 10 Dog-R-Red-Wheel-Right
[17.64275,   6.92,      6.92],       # 11 Dog-R-Green-Wheel-Left
[17.61825,   6.79525,   6.79525],    # 12 Dog-R-Nut-Right
[100,    4.05425,   4.05425],    # 13 Dog-R-Hammer-Nut-Right
[18.749,     5.7425,    5.7425],     # 14 Dog-R-Nut-Left
[100,    5.78375,   5.78375],    # 15 Dog-R-Hammer-Nut-Left
[100,     8.34,      8.34],       # 16 Dog-Turn-From-R-To-L
[17.3915,    6.62575,   6.62575],    # 17 Dog-L-Pin-Right-Wheel
[100,    4.3225,    4.3225],     # 18 Dog-L-Hammer-Pin-Right
[18.66525,   8.597,     8.597],      # 19 Dog-L-Pin-Left-Wheel
[100,    3.9935,    3.9935],     # 20 Dog-L-Hammer-Pin-Left
[16.38875,   6.0045,    6.0045],     # 21 Dog-L-Blue-Wheel-Right
[17.47325,   4.987,     4.987],      # 22 Dog-L-Yellow-Wheel-Left
[17.4945,    6.87275,   6.87275],    # 23 Dog-L-Nut-Right
[100,     5.0275,    5.0275],     # 24 Dog-L-Hammer-Nut-Right
[18.97075,   5.42775,   5.42775],    # 25 Dog-L-Nut-Left
[100,   3.5515,    3.5515],     # 26 Dog-L-Hammer-Nut-Left
[100,     10.30175,  10.30175],   # 27 Dog-Turn-Final-Position

[24.13325,   7.40325,   7.40325],    # 28 WF-Back
[23.048,     9.24425,   9.24425],    # 29 WF-Connection-Pin
[100,    3.65425,   3.65425],    # 30 WF-Hammer-Pin
[23.35525,   6.01025,   6.01025],    # 31 WF-Base
[100,    3.5685,    3.5685],     # 32 WF-Hammer-Base
[100,     6.63675,   6.63675],    # 33 WF-Turn-Final-Position

[23.92075,   8.0345,    8.0345],     # 34 Art-Base
[21.965,     7.86625,   7.86625],    # 35 Art-Pin-Right
[100,    3.856,     3.856],      # 36 Art-Hammer-Pin-Right
[21.31675,   6.234,     6.234],      # 37 Art-Pin-Middle
[100,     3.41725,   3.41725],    # 38 Art-Hammer-Pin-Middle
[22.71025,   6.82025,   6.82025],    # 39 Art-Pin-Left
[100,      3.18925,   3.18925],    # 40 Art-Hammer-Pin-Left
[22.783,     7.239,     7.239],      # 41 Art-2-Block
[100,     4.412,     4.412],      # 42 Art-Hammer-2-Block
[23.47775,   5.25275,   5.25275],    # 43 Art-1-Block
[100,     3.39225,   3.39225],    # 44 Art-Hammer-1-Block

[100,    2.8225,    2.8225],     # 45 Verification_Dog
[100,    1.629,     1.629],      # 46 Verification_WF
[100,    1.6815,    1.6815],     # 47 Verification_Art
[100,    2.87475,   2.87475]     # 48 Verification_All
]

w_array = np.array(w_array, dtype=float)

import numpy as np

taskNum = 49
vmNum = 3


def build_dependency_matrix(task_ids, dependencies):
    """
    task_ids: list of task names in order
    dependencies: dict {task_name: [list of predecessor task names]}
    returns: NxN numpy matrix with 1 = dependency, 0 = none
    """

    n = len(task_ids)
    index = {task: i for i, task in enumerate(task_ids)}

    # initialize NxN matrix
    matrix = np.zeros((n, n), dtype=int)

    # fill matrix
    for task, preds in dependencies.items():
        for p in preds:
            i = index[p]      # predecessor row
            j = index[task]   # successor column
            matrix[i][j] = 1

    return matrix

t_array=build_dependency_matrix(task_ids, dependencies)
import numpy as np

# -----------------------------
# INPUT
# -----------------------------
taskNum = len(task_ids)
vmNum = 3

agents = ["Robot", "Human1", "Human2"]

w_array = np.array(w_array)

# -----------------------------
# DEPENDENCY MATRIX
# -----------------------------
def build_dependency_matrix():
    index = {t:i for i,t in enumerate(task_ids)}
    mat = np.zeros((taskNum, taskNum), dtype=int)

    for t, preds in dependencies.items():
        for p in preds:
            mat[index[p]][index[t]] = 1
    return mat

t_array = build_dependency_matrix()

# -----------------------------
# SUCCESSORS / PREDECESSORS
# -----------------------------
def succ(i):
    return np.where(t_array[i] == 1)[0]

def pred(i):
    return np.where(t_array[:, i] == 1)[0]

# -----------------------------
# HEFT RANK (FIXED)
# -----------------------------
w_ave = np.mean(w_array, axis=1)
rank_u = np.zeros(taskNum)

for i in range(taskNum-1, -1, -1):
    s = succ(i)
    if len(s) == 0:
        rank_u[i] = w_ave[i]
    else:
        rank_u[i] = w_ave[i] + np.max([
            1 + rank_u[j] for j in s
        ])

order = np.argsort(-rank_u)

# -----------------------------
# SCHEDULING STATE
# -----------------------------
EFT = np.zeros((taskNum, vmNum))
available_time = np.zeros(vmNum)
assignment = np.full(taskNum, -1)

# -----------------------------
# MAIN LOOP (FIXED HEFT)
# -----------------------------
for task in order:

    est = np.zeros(vmNum)
    preds = pred(task)

    for vm in range(vmNum):

        ready = 0

        for p in preds:
            if assignment[p] == -1:
                continue  # not scheduled yet

            comm = 0 if assignment[p] == vm else 1

            ready = max(
                ready,
                EFT[p][assignment[p]] + comm
            )

        est[vm] = max(ready, available_time[vm])

    eft = est + w_array[task]

    best_vm = np.argmin(eft)

    EFT[task] = eft
    assignment[task] = best_vm
    available_time[best_vm] = eft[best_vm]

# -----------------------------
# GANTT SCHEDULE EXPORT
# -----------------------------

EXPORT_SCHEDULE_CSV = False
EXPORT_SCHEDULE_JSON = False
PLOT_GANTT = True

import json


def build_schedule_from_heft(EFT, w_array, assignment, task_ids, agents, normalize=True):
    """Build a flat schedule list from HEFT results for Gantt/exports.

    Each entry is a dict with keys:
    - task_index, task_id, agent, vm_index, start, end, duration
    """
    schedule = []

    # collect raw start/end
    for i, vm in enumerate(assignment):
        if vm == -1:
            # task not assigned -> skip
            continue

        duration = float(w_array[i, vm])
        end_time = float(EFT[i, vm])
        start_time = end_time - duration

        schedule.append({
            "task_index": int(i),
            "task_id": str(task_ids[i]),
            "agent": str(agents[vm]),
            "vm_index": int(vm),
            "start": start_time,
            "end": end_time,
            "duration": duration,
        })

    if not schedule:
        return [], 0.0

    t0 = min(item["start"] for item in schedule)

    if normalize:
        for item in schedule:
            item["start"] -= t0
            item["end"] -= t0

    return schedule, t0


def export_schedule_csv(schedule, filepath):
    import csv

    fieldnames = [
        "task_index", "task_id", "agent", "vm_index",
        "start", "end", "duration",
    ]

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in schedule:
            writer.writerow(row)


def export_schedule_json(schedule, agents, filepath, time_origin):
    payload = {
        "agents": list(agents),
        "time_origin": float(time_origin),
        "tasks": schedule,
    }
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


try:
    import matplotlib.pyplot as plt
except ImportError:  # optional dependency
    plt = None


def plot_schedule_gantt(schedule, agents, save_path=None):
    if plt is None:
        return

    # map agents to rows
    agent_to_y = {a: idx for idx, a in enumerate(agents)}

    fig, ax = plt.subplots(figsize=(10, 4))

    colors = {
        "Robot": "tab:blue",
        "Human1": "tab:green",
        "Human2": "tab:orange",
    }

    # wir speichern die Bars, um spätere Hover-Events zu nutzen
    bars = []

    for item in schedule:
        y = agent_to_y[item["agent"]]
        start = item["start"]
        duration = item["duration"]

        bar = ax.barh(y, duration, left=start,
                      height=0.8,
                      color=colors.get(item["agent"], "gray"),
                      edgecolor="black",
                      picker=True)  # pickable für Hover
        bars.append((bar[0], item))

        # Kürzeres Label im Balken (z.B. Index oder gekürzter Name)
        short_label = item["task_id"]
        if len(short_label) > 15:
            short_label = short_label[:12] + "…"

        label_x = start + duration / 2.0
        label_y = y
        ax.text(label_x, label_y, short_label,
                ha="center", va="center",
                fontsize=6, color="black", rotation=0)

    ax.set_yticks(list(agent_to_y.values()))
    ax.set_yticklabels(list(agent_to_y.keys()))
    ax.set_xlabel("Zeit [s]")
    ax.set_title("HEFT Task Schedule")

    ax.grid(True, axis="x", linestyle=":", alpha=0.5)

    # Einfaches Tooltip, das beim Hovern den vollen Tasknamen anzeigt
    annot = ax.annotate("", xy=(0, 0), xytext=(10, 10), textcoords="offset points",
                        bbox=dict(boxstyle="round", fc="w"),
                        arrowprops=dict(arrowstyle="->"))
    annot.set_visible(False)

    def update_annot(bar, item, event):
        x = event.xdata
        y = bar.get_y() + bar.get_height() / 2
        annot.xy = (x, y)
        text = item["task_id"]
        annot.set_text(text)
        annot.get_bbox_patch().set_facecolor("w")
        annot.get_bbox_patch().set_alpha(0.9)

    def hover(event):
        if event.inaxes != ax:
            return
        visible = False
        for bar, item in bars:
            cont, _ = bar.contains(event)
            if cont:
                update_annot(bar, item, event)
                annot.set_visible(True)
                visible = True
                break
        if not visible and annot.get_visible():
            annot.set_visible(False)
        fig.canvas.draw_idle()

    fig.canvas.mpl_connect("motion_notify_event", hover)

    fig.tight_layout()

    if save_path:
        plt.savefig(save_path, bbox_inches="tight")
    else:
        plt.show()


# -----------------------------
# OUTPUT
# -----------------------------
print("\nTASK ASSIGNMENT:")
for i in range(taskNum):
    print(task_ids[i], "->", agents[assignment[i]])

print("\nMAKESPAN:", np.max(EFT))

# Build schedule and optionally export / plot
schedule, origin = build_schedule_from_heft(EFT, w_array, assignment, task_ids, agents)

if EXPORT_SCHEDULE_CSV:
    export_schedule_csv(schedule, "heft_schedule.csv")

if EXPORT_SCHEDULE_JSON:
    export_schedule_json(schedule, agents, "heft_schedule.json", origin)

if PLOT_GANTT:
    plot_schedule_gantt(schedule, agents)
