from ortools.sat.python import cp_model
import matplotlib.pyplot as plt

# -----------------------------
# DATA
# -----------------------------
agents = ["robot", "human1", "human2"]


task_ids = [
"Art-1-Block",
"Art-2-Block",
"Art-Base",
"Art-Hammer-1-Block",
"Art-Hammer-2-Block",
"Art-Hammer-Pin-Left",
"Art-Hammer-Pin-Middle",
"Art-Hammer-Pin-Right",
"Art-Pin-Left",
"Art-Pin-Middle",
"Art-Pin-Right",
"Dog-Body",
"Dog-Connect-Body-Neck",
"Dog-Hammer-Body-Neck",
"Dog-Hammer-Neck",
"Dog-L-Blue-Wheel-Right",
"Dog-L-Hammer-Nut-Left",
"Dog-L-Hammer-Nut-Right",
"Dog-L-Hammer-Pin-Left",
"Dog-L-Hammer-Pin-Right",
"Dog-L-Nut-Left",
"Dog-L-Nut-Right",
"Dog-L-Pin-Left-Wheel",
"Dog-L-Pin-Right-Wheel",
"Dog-L-Yellow-Wheel-Left",
"Dog-Neck",
"Dog-R-Green-Wheel-Left",
"Dog-R-Hammer-Nut-Left",
"Dog-R-Hammer-Nut-Right",
"Dog-R-Hammer-Pin-Left",
"Dog-R-Hammer-Pin-Right",
"Dog-R-Nut-Left",
"Dog-R-Nut-Right",
"Dog-R-Pin-Left-Wheel",
"Dog-R-Pin-Right-Wheel",
"Dog-R-Red-Wheel-Right",
"Dog-Turn-Body",
"Dog-Turn-Final-Position",
"Dog-Turn-From-R-To-L",
"Verification_All",
"Verification_Art",
"Verification_Dog",
"Verification_WF",
"WF-Back",
"WF-Base",
"WF-Connection-Pin",
"WF-Hammer-Base",
"WF-Hammer-Pin",
"WF-Turn-Final_Position",
]

dependencies = {
"Art-1-Block": ["Art-Hammer-Pin-Left"],
"Art-2-Block": ["Art-Hammer-Pin-Right", "Art-Hammer-Pin-Middle"],
"Art-Base": [],
"Art-Hammer-1-Block": ["Art-1-Block"],
"Art-Hammer-2-Block": ["Art-2-Block"],
"Art-Hammer-Pin-Left": ["Art-Pin-Left"],
"Art-Hammer-Pin-Middle": ["Art-Pin-Middle"],
"Art-Hammer-Pin-Right": ["Art-Pin-Right"],
"Art-Pin-Left": ["Art-Base"],
"Art-Pin-Middle": ["Art-Base"],
"Art-Pin-Right": ["Art-Base"],
"Dog-Body": [],
"Dog-Connect-Body-Neck": ["Dog-Body"],
"Dog-Hammer-Body-Neck": ["Dog-Connect-Body-Neck"],
"Dog-Hammer-Neck": ["Dog-Neck"],
"Dog-L-Blue-Wheel-Right": ["Dog-L-Hammer-Pin-Right"],
"Dog-L-Hammer-Nut-Left": ["Dog-L-Nut-Left"],
"Dog-L-Hammer-Nut-Right": ["Dog-L-Nut-Right"],
"Dog-L-Hammer-Pin-Left": ["Dog-L-Pin-Left-Wheel"],
"Dog-L-Hammer-Pin-Right": ["Dog-L-Pin-Right-Wheel"],
"Dog-L-Nut-Left": ["Dog-L-Yellow-Wheel-Left"],
"Dog-L-Nut-Right": ["Dog-L-Blue-Wheel-Right"],
"Dog-L-Pin-Left-Wheel": ["Dog-Turn-From-R-To-L"],
"Dog-L-Pin-Right-Wheel": ["Dog-Turn-From-R-To-L"],
"Dog-L-Yellow-Wheel-Left": ["Dog-L-Hammer-Pin-Left"],
"Dog-Neck": ["Dog-Hammer-Body-Neck"],
"Dog-R-Green-Wheel-Left": ["Dog-R-Hammer-Pin-Left"],
"Dog-R-Hammer-Nut-Left": ["Dog-R-Nut-Left"],
"Dog-R-Hammer-Nut-Right": ["Dog-R-Nut-Right"],
"Dog-R-Hammer-Pin-Left": ["Dog-R-Pin-Left-Wheel"],
"Dog-R-Hammer-Pin-Right": ["Dog-R-Pin-Right-Wheel"],
"Dog-R-Nut-Left": ["Dog-R-Green-Wheel-Left"],
"Dog-R-Nut-Right": ["Dog-R-Red-Wheel-Right"],
"Dog-R-Pin-Left-Wheel": ["Dog-Turn-Body"],
"Dog-R-Pin-Right-Wheel": ["Dog-Turn-Body"],
"Dog-R-Red-Wheel-Right": ["Dog-R-Hammer-Pin-Right"],
"Dog-Turn-Body": ["Dog-Hammer-Neck"],
"Dog-Turn-Final-Position": ["Dog-L-Hammer-Nut-Right", "Dog-L-Hammer-Nut-Left"],
"Dog-Turn-From-R-To-L": ["Dog-R-Hammer-Nut-Right", "Dog-R-Hammer-Nut-Left"],
"Verification_All": ["Verification_Dog", "Verification_WF", "Verification_Art"],
"Verification_Art": ["Art-Hammer-1-Block", "Art-Hammer-2-Block"],
"Verification_Dog": ["Dog-Turn-Final-Position"],
"Verification_WF": ["WF-Turn-Final_Position"],
"WF-Back": [],
"WF-Base": ["WF-Hammer-Pin"],
"WF-Connection-Pin": ["WF-Back"],
"WF-Hammer-Base": ["WF-Base"],
"WF-Hammer-Pin": ["WF-Connection-Pin"],
"WF-Turn-Final_Position": ["WF-Hammer-Base"],
}


w_array = [
[23.47775,5.25275,5.092],
[22.783,7.239,5.2165],
[23.92075,8.0345,5.1175],
[1000,3.39225,3.656],
[1000,4.412,3.431],
[1000,3.18925,3.3645],
[1000,3.41725,3.9315],
[1000,3.856,3.7575],
[22.71025,6.82025,5.875],
[21.31675,6.234,5.77],
[21.265,7.86625,6.351],
[18.054,8.08925,6.577],
[16.732,8.29925,5.978],
[1000,4.4345,3.9105],
[1000,4.78975,3.8595],
[16.38875,6.0045,5.6935],
[1000,5.0275,3.178],
[1000,3.5515,3.609],
[1000,4.3225,3.2035],
[1000,3.9935,3.454],
[18.97025,5.42775,5.1195],
[17.49475,6.87275,5.6225],
[18.66525,8.597,5.8685],
[17.39175,6.62575,6.148],
[17.47325,4.987,4.8895],
[17.0005,6.87575,5.768],
[17.64275,6.92,5.143],
[1000,4.05425,4.3595],
[1000,5.78375,4.1325],
[1000,4.54625,4.259],
[1000,4.26125,3.6365],
[18.749,5.7425,5.9435],
[17.61825,6.79525,6.379],
[19.1105,7.50425,6.044],
[18.05,7.21325,7.2525],
[17.2885,6.81525,6.273],
[1000,7.945,6.3225],
[1000,10.30175,4.714],
[1000,8.34,7.175],
[1000,2.87475,1.6425],
[1000,1.6815,1.5935],
[1000,2.8225,1.468],
[1000,1.629,1.6695],
[24.13325,7.40325,6.728],
[23.35525,6.01025,5.24],
[23.408,9.24425,5.341],
[1000,3.5685,3.5815],
[1000,3.65425,2.6215],
[1000,6.63675,5.3185],

]


num_tasks = len(task_ids)

# -----------------------------
# MODEL
# -----------------------------
model = cp_model.CpModel()

# Variables
start = {}
end = {}
intervals = {}
assign = {}

horizon = 100000  # large enough

for t_idx, t in enumerate(task_ids):
    start[t] = model.NewIntVar(0, horizon, f"start_{t}")
    end[t] = model.NewIntVar(0, horizon, f"end_{t}")

    for a_idx, a in enumerate(agents):
        if w_array[t_idx][a_idx] < 100:
            dur = int(w_array[t_idx][a_idx] * 100)  # scale to int

            assign[(t, a)] = model.NewBoolVar(f"assign_{t}_{a}")

            intervals[(t, a)] = model.NewOptionalIntervalVar(
                start[t],
                dur,
                end[t],
                assign[(t, a)],
                f"interval_{t}_{a}"
            )
        else:
            assign[(t, a)] = model.NewConstant(0)

# Each task exactly one agent
for t in task_ids:
    model.Add(sum(assign[(t, a)] for a in agents) == 1)

# Precedence constraints
for t in task_ids:
    for pred in dependencies[t]:
        model.Add(start[t] >= end[pred])

# No overlap per agent
for a in agents:
    agent_intervals = []
    for t in task_ids:
        if (t, a) in intervals:
            agent_intervals.append(intervals[(t, a)])
    model.AddNoOverlap(agent_intervals)

# Entferne die fehlerhafte "Link end time"-Schleife und ersetze sie durch eine korrekte Verknüpfung
# zwischen start[t], end[t] und der gewählten Dauer (abhängig vom Agenten).

# Big-M-Konstante für optionale Verknüpfung von Start/Ende mit der Dauer
M = horizon

for t_idx, t in enumerate(task_ids):
    # Für jede mögliche Agenten-Zuordnung (t, a) mit definierter Dauer
    for a_idx, a in enumerate(agents):
        if (t, a) in intervals:
            dur = int(w_array[t_idx][a_idx] * 100)
            # Wenn assign[t,a] == 1, dann soll end[t] = start[t] + dur gelten.
            # Das modellieren wir mit Big-M-Constraints (Implikationen):
            # end[t] >= start[t] + dur - M*(1 - assign[t,a])
            # end[t] <= start[t] + dur + M*(1 - assign[t,a])
            model.Add(end[t] >= start[t] + dur - M * (1 - assign[(t, a)]) )
            model.Add(end[t] <= start[t] + dur + M * (1 - assign[(t, a)]) )

# Makespan
makespan = model.NewIntVar(0, horizon, "makespan")
model.AddMaxEquality(makespan, [end[t] for t in task_ids])

model.Minimize(makespan)

# -----------------------------
# SOLVE
# -----------------------------
solver = cp_model.CpSolver()
solver.parameters.max_time_in_seconds = 300
solver.parameters.num_search_workers = 16

status = solver.Solve(model)

# -----------------------------
# OUTPUT
# -----------------------------
print("Status:", solver.StatusName(status))
print("Makespan:", solver.Value(makespan) / 100)

schedule = []

for t_idx, t in enumerate(task_ids):
    for a_idx, a in enumerate(agents):
        if solver.Value(assign[(t, a)]) == 1:
            s = solver.Value(start[t]) / 100
            d = w_array[t_idx][a_idx]
            e = s + d

            schedule.append((t, a, s, e))

schedule.sort(key=lambda x: x[2])

print("\nFinal Assignment:\n")
for t, a, s, e in schedule:
    print(f"{t:35s} | {a:7s} | {s:8.2f} -> {e:8.2f}")

# -----------------------------
# GANTT CHART
# -----------------------------
fig, ax = plt.subplots(figsize=(14, 8))

agent_y = {a: i for i, a in enumerate(agents)}

for task, agent, start_t, end_t in schedule:
    ax.barh(agent_y[agent], end_t - start_t, left=start_t)
    ax.text(start_t, agent_y[agent], task, fontsize=6)

ax.set_yticks(list(agent_y.values()))
ax.set_yticklabels(agents)
ax.set_xlabel("Time")
ax.set_title("CP-SAT Schedule (Gantt Chart)")

plt.tight_layout()
plt.show()