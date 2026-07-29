// javascript
import React, { useEffect, useRef, useState } from "react";
import "./TaskSequenceView.css";

function TaskCard({ task, editable, onActorChange, onLogAction, selected, onSelect, cardRef }) {
  const currentActor = (task.actor || "").toUpperCase();
  const fixedToHuman = Boolean(task.fixedToHuman || task.fixed_to_human);

  const handleActorClick = (next) => (e) => {
    e.stopPropagation();
    if (!editable || next === currentActor) return;
    if (fixedToHuman && next === "ROBOT") return;
    onLogAction && onLogAction("change_task_actor", task.name, { oldActor: currentActor, newActor: next });
    onActorChange(task.name, next);
  };

  const handleCardClick = () => {
    onSelect && onSelect(task);
  };

  const actorClass =
    currentActor === "ROBOT"
      ? "robot"
      : currentActor === "HUMAN1"
      ? "human1"
      : currentActor === "HUMAN2"
      ? "human2"
      : "unassigned";

  const selectedClass = selected ? "selected" : "";

  return (
    <div
      ref={cardRef}
      className={`task-card ${actorClass} ${selectedClass}`}
      style={{ display: "flex", flexDirection: "column", gap: 6 }}
      onClick={handleCardClick}
    >
      <div className="task-header">
        Task {task.id}: {task.name}
        {fixedToHuman && <span className="lock-icon" style={{ marginLeft: 8 }}>🔒</span>}
      </div>

      <div
        className="actor-switch-row"
        style={{ display: "flex", flexDirection: "row", gap: "0.5vw", alignItems: "center", marginTop: "0.3vw" }}
      >
        <button
          onClick={handleActorClick("HUMAN1")}
          disabled={!editable}
          style={{
            flex: 1,
            padding: "0.6vw",
            fontSize: "0.85vw",
            fontWeight: "bold",
            border: "none",
            borderRadius: "0.3vw",
            cursor: !editable ? "not-allowed" : "pointer",
            backgroundColor: currentActor === "HUMAN1" ? "#1976d2" : "#e0e0e0",
            color: currentActor === "HUMAN1" ? "white" : "#333",
            opacity: !editable ? 0.6 : 1,
          }}
        >
          HUMAN
        </button>

        <button
          onClick={handleActorClick("ROBOT")}
          disabled={!editable || fixedToHuman}
          style={{
            flex: 1,
            padding: "0.6vw",
            fontSize: "0.85vw",
            fontWeight: "bold",
            border: "none",
            borderRadius: "0.3vw",
            cursor: (!editable || fixedToHuman) ? "not-allowed" : "pointer",
            backgroundColor: currentActor === "ROBOT" ? "#388e3c" : "#e0e0e0",
            color: currentActor === "ROBOT" ? "white" : "#333",
            opacity: (!editable || fixedToHuman) ? 0.6 : 1,
          }}
        >
          ROBOT
        </button>
      </div>
    </div>
  );
}

function TaskSequenceView({ tasks, editable, onActorChange, onLogAction, selectedTaskId, onSelectTask }) {
  const [collapsedParts, setCollapsedParts] = useState({});

  // Map von Task-Key -> Ref, um später scrollIntoView auszuführen
  const cardRefs = useRef({});

  const normalizeId = (val) => (val || "").toString().trim();

  useEffect(() => {
    if (!selectedTaskId) return;
    const key = normalizeId(selectedTaskId);
    const ref = cardRefs.current[key];
    if (ref && ref.current) {
      ref.current.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [selectedTaskId]);

  // Falls keine Tasks vorhanden sind, unverändert behandeln
  if (!Array.isArray(tasks) || tasks.length === 0) {
    return (
      <div className="sequence-view single-list">
        <h4 className="column-title">Tasks</h4>
        <div className="empty-state">No tasks available.</div>
      </div>
    );
  }

  // Tasks nach task.part gruppieren; Fallback "Other" für Tasks ohne part
  const groups = tasks.reduce((acc, task) => {
    const partKey = task.part ? String(task.part) : "Other";
    if (!acc[partKey]) acc[partKey] = [];
    acc[partKey].push(task);
    return acc;
  }, {});

  const sortedPartKeys = Object.keys(groups).sort();

  const togglePart = (partKey) => {
    setCollapsedParts((prev) => ({
      ...prev,
      [partKey]: !prev[partKey],
    }));
  };

  return (
    <div className="sequence-view single-list" style={{ overflowY: "auto", maxHeight: "100%" }}>
      <h4 className="column-title">Tasks</h4>
      {sortedPartKeys.map((partKey) => {
        const isCollapsed = !!collapsedParts[partKey];
        const displayName = partKey === "Other" ? "General" : partKey;
        const tasksInGroup = groups[partKey];

        return (
          <div key={partKey} className="task-part-group">
            <button
              type="button"
              className="task-part-group-header collapsible-header large-header-button"
              onClick={() => togglePart(partKey)}
            >
              <span className="collapse-icon">{isCollapsed ? "+" : "−"}</span>
              <span className="collapse-title">{displayName}</span>
              <span className="collapse-count">({tasksInGroup.length})</span>
            </button>

            {!isCollapsed && (
              <div className="task-part-group-body">
                {tasksInGroup.map((task, idx) => {
                  const id = normalizeId(task.task_id || task.name || task.id);
                  const isSelected = selectedTaskId && normalizeId(selectedTaskId) === id;

                  if (!cardRefs.current[id]) {
                    cardRefs.current[id] = React.createRef();
                  }

                  return (
                    <TaskCard
                      key={task.id ?? task.name ?? `${partKey}-${idx}`}
                      task={task}
                      editable={editable}
                      onActorChange={onActorChange}
                      onLogAction={onLogAction}
                      selected={!!isSelected}
                      onSelect={onSelectTask}
                      cardRef={cardRefs.current[id]}
                    />
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

export default TaskSequenceView;

