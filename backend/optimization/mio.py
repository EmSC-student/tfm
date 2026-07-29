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

import pulp
import matplotlib.pyplot as plt

# -----------------------------
# DATA
# -----------------------------
agents = ["robot", "human1", "human2"]


num_tasks = len(task_ids)

# -----------------------------
# MODEL
# -----------------------------
model = pulp.LpProblem("Scheduling", pulp.LpMinimize)

start = pulp.LpVariable.dicts("start", task_ids, lowBound=0)

assign = pulp.LpVariable.dicts(
    "assign",
    ((t, a) for t in task_ids for a in agents),
    cat="Binary"
)

makespan = pulp.LpVariable("makespan", lowBound=0)

# -----------------------------
# OBJECTIVE
# -----------------------------
model += makespan

# -----------------------------
# CONSTRAINTS
# -----------------------------

# Each task assigned exactly once
for t_idx, t in enumerate(task_ids):
    valid_agents = []

    for a_idx, a in enumerate(agents):
        if w_array[t_idx][a_idx] < 100:  # ✅ HARD CONSTRAINT
            valid_agents.append(assign[(t, a)])
        else:
            model += assign[(t, a)] == 0  # forbid assignment

    model += pulp.lpSum(valid_agents) == 1

# Precedence
for t in task_ids:
    for pred in dependencies[t]:
        pred_idx = task_ids.index(pred)

        model += start[t] >= start[pred] + pulp.lpSum(
            assign[(pred, a)] * w_array[pred_idx][i]
            for i, a in enumerate(agents)
        )

# Non-overlap
BIG_M = 100000

for a_idx, a in enumerate(agents):
    for i in range(num_tasks):
        for j in range(i + 1, num_tasks):

            ti = task_ids[i]
            tj = task_ids[j]

            # skip impossible assignments
            if w_array[i][a_idx] >= 100 or w_array[j][a_idx] >= 100:
                continue

            y = pulp.LpVariable(f"order_{ti}_{tj}_{a}", cat="Binary")

            dur_i = w_array[i][a_idx]
            dur_j = w_array[j][a_idx]

            model += start[ti] + dur_i <= start[tj] + BIG_M * (1 - y + 2 - assign[(ti,a)] - assign[(tj,a)])
            model += start[tj] + dur_j <= start[ti] + BIG_M * (y + 2 - assign[(ti,a)] - assign[(tj,a)])

# Makespan
for t_idx, t in enumerate(task_ids):
    model += makespan >= start[t] + pulp.lpSum(
        assign[(t, a)] * w_array[t_idx][i]
        for i, a in enumerate(agents)
    )

# -----------------------------
# SOLVE
# -----------------------------
solver = pulp.GLPK_CMD(
    path=r"C:\Users\LorenzKothmayr\Downloads\winglpk-4.65\glpk-4.65\w64\glpsol.exe",
    msg=1
)
model.solve(solver)

print("Status:", pulp.LpStatus[model.status])
print("Makespan:", pulp.value(makespan))

# -----------------------------
# EXTRACT SCHEDULE
# -----------------------------
schedule = []

for t_idx, t in enumerate(task_ids):
    for a_idx, a in enumerate(agents):
        if pulp.value(assign[(t, a)]) > 0.5:
            s = pulp.value(start[t])
            d = w_array[t_idx][a_idx]
            schedule.append((t, a, s, s + d))

schedule.sort(key=lambda x: x[2])

# -----------------------------
# PRINT
# -----------------------------
for t, a, s, e in schedule:
    print(f"{t:35s} | {a:7s} | {s:8.2f} -> {e:8.2f}")

# -----------------------------
# GANTT CHART
# -----------------------------
fig, ax = plt.subplots(figsize=(14, 8))

agent_y = {a: i for i, a in enumerate(agents)}

for task, agent, start_t, end_t in schedule:
    ax.barh(
        agent_y[agent],
        end_t - start_t,
        left=start_t
    )
    ax.text(start_t, agent_y[agent], task, fontsize=6)

ax.set_yticks(list(agent_y.values()))
ax.set_yticklabels(agents)
ax.set_xlabel("Time")
ax.set_title("Multi-Agent Schedule (Gantt Chart)")

plt.tight_layout()
plt.show()