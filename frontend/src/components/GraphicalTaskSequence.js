// javascript
import React, { useEffect, useMemo, useRef } from "react";
import "./GraphicalTaskSequence.css";

function GraphicalTaskSequence({ tasks, currentHumanStep, currentRobotTask, executedRobotTasks, finishedTasks, selectedTaskId, onSelectTask }) {
  const humanTaskIdsAll = tasks
    .filter((t) => (t.actor || "").toUpperCase().startsWith("HUMAN"))
    .map((t) => t.id || t.task_id);

  const svgContainerRef = useRef(null);
  const lastScrolledIdRef = useRef(null);

  // DEBUG
  console.log("[GraphicalTaskSequence] Tasks received:", tasks.length);
  if (tasks.length > 0) {
    console.log("[GraphicalTaskSequence] First 5 tasks:");
    tasks.slice(0, 5).forEach((task, idx) => {
      console.log(`  #${idx}: id=${task.id}, task_id=${task.task_id}, deps=${JSON.stringify(task.dependencies)}`);
    });
    console.log("[GraphicalTaskSequence] Full task object #0:", JSON.stringify(tasks[0], null, 2));
  }

  const normalize = (val) => (val || "").toString().trim().toLowerCase();
  const selectedIdNorm = normalize(selectedTaskId);

  const robotKeysForTask = (task) => [
    normalize(task.name),
    normalize(task.task_id),
    normalize(task.RobotCode),
  ].filter(Boolean);

  const getTaskClass = (task, isSelected) => {
    const actor = (task.actor || "").toUpperCase();

    const humanFinishedNorm = (finishedTasks?.human_finished || []).map(normalize);
    const robotFinishedNorm = (finishedTasks?.robot_finished || []).map(normalize);
    const executedRobotNorm = (executedRobotTasks || []).map(normalize);
    const currentRobotNorm = normalize(currentRobotTask);

    let baseClass;

    if (actor.startsWith("HUMAN")) {
      const taskNameNorm = normalize(task.name || task.description || task.task_id);
      const isFinished = humanFinishedNorm.includes(taskNameNorm);

      const idForStep = task.id || task.task_id;
      const idx = humanTaskIdsAll.indexOf(idForStep);
      const isCurrent = idx !== -1 && idx === currentHumanStep;

      if (isFinished || (idx !== -1 && idx < currentHumanStep)) baseClass = "completed-task";
      else if (isCurrent) baseClass = "current-task";
      else baseClass = "future-task";

      if (actor === "HUMAN1") baseClass = `${baseClass} human1`;
      else if (actor === "HUMAN2") baseClass = `${baseClass} human2`;
    } else if (actor === "ROBOT") {
      const keys = robotKeysForTask(task);
      const isCurrent = currentRobotNorm && keys.some((k) => k === currentRobotNorm);
      if (isCurrent) baseClass = "robot-current";
      else {
        const isExecuted =
          keys.some((k) => executedRobotNorm.includes(k)) ||
          keys.some((k) => robotFinishedNorm.includes(k));
        baseClass = isExecuted ? "robot-completed" : "robot-future";
      }
    } else {
      baseClass = "future-task";
    }

    if (isSelected) {
      baseClass += " selected";
    }

    return baseClass;
  };

  // Build the dependency graph with positions
  const { graphData, svgLines } = useMemo(() => {
    const nodeMap = new Map(); // task index -> {x, y, level}
    const levels = []; // level -> [taskIndex, taskIndex, ...]

    const taskCount = (tasks || []).length;

    // Helper to get dependency indices for a task index
    const getDependencyIndices = (idx) => {
      const deps = tasks[idx].dependencies || [];
      const indices = [];
      deps.forEach((depId) => {
        (tasks || []).forEach((t, j) => {
          if (
            t.task_id === depId ||
            t.name === depId ||
            t.id === depId ||
            String(t.id) === depId
          ) {
            indices.push(j);
          }
        });
      });
      return indices;
    };

    // Compute minimal level for each task such that all dependencies are on
    // strictly smaller levels (i.e. visually above their dependents)
    const levelsByTask = new Array(taskCount).fill(null);

    const computeLevel = (idx, stack = new Set()) => {
      if (levelsByTask[idx] !== null) return levelsByTask[idx];
      if (stack.has(idx)) {
        console.warn("[GraphicalTaskSequence] Cycle detected at", idx);
        // Break cycles gracefully by staying on the current stack depth
        return 0;
      }
      stack.add(idx);
      const depIndices = getDependencyIndices(idx);
      if (depIndices.length === 0) {
        levelsByTask[idx] = 0;
      } else {
        let maxDepLevel = 0;
        depIndices.forEach((dIdx) => {
          const l = computeLevel(dIdx, stack);
          if (l > maxDepLevel) maxDepLevel = l;
        });
        levelsByTask[idx] = maxDepLevel + 1;
      }
      stack.delete(idx);
      return levelsByTask[idx];
    };

    (tasks || []).forEach((_, idx) => computeLevel(idx));

    // Build levels array from computed levelsByTask
    levelsByTask.forEach((lvl, idx) => {
      if (!levels[lvl]) levels[lvl] = [];
      levels[lvl].push(idx);
    });

    console.log(
      "[GraphicalTaskSequence] Built levels (from dependencies):",
      levels.length,
      "levels with counts:",
      levels.map((l) => l.length)
    );

    // Calculate positions
    let svgLinesData = [];
    const boxWidth = 150; // Increased from 100 to show full descriptions
    const boxHeight = 70; // Increased from 50
    const nodeSpacingX = 200; // base horizontal spacing between nodes in same level
    const nodeSpacingY = 100;
    const levelOffsetX = 20; // additional shift to the right for each level

    levels.forEach((level, levelIdx) => {
      level.forEach((taskIdx, posIdx) => {
        const x = 100 + levelIdx * levelOffsetX + posIdx * nodeSpacingX;
        const y = 100 + levelIdx * nodeSpacingY;
        nodeMap.set(taskIdx, { x, y, level: levelIdx });
      });
    });

    // Create SVG lines
    (tasks || []).forEach((task, taskIdx) => {
      const taskDeps = task.dependencies || [];
      const toNode = nodeMap.get(taskIdx);

      taskDeps.forEach((depTaskId) => {
        // Find the task index of the dependency
        let depIdx = -1;
        (tasks || []).forEach((depTask, idx) => {
          if (
            depTask.task_id === depTaskId ||
            depTask.name === depTaskId ||
            depTask.id === depTaskId ||
            String(depTask.id) === depTaskId
          ) {
            depIdx = idx;
          }
        });

        if (depIdx !== -1) {
          const fromNode = nodeMap.get(depIdx);
          if (fromNode && toNode) {
            svgLinesData.push({
              x1: fromNode.x + boxWidth / 2,
              y1: fromNode.y + boxHeight,
              x2: toNode.x + boxWidth / 2,
              y2: toNode.y,
            });
          }
        }
      });
    });

    return {
      graphData: { nodeMap, levels, boxWidth, boxHeight, levelOffsetX, nodeSpacingX, nodeSpacingY },
      svgLines: svgLinesData,
    };
  }, [tasks]);

  const { nodeMap, levels, boxWidth, boxHeight, levelOffsetX, nodeSpacingX, nodeSpacingY } = graphData;

  // Auto-Scroll: wenn selectedTaskId sich ändert, zu passendem Knoten scrollen
  useEffect(() => {
    if (!selectedIdNorm) return;
    if (!svgContainerRef.current) return;

    // Verhindern, dass wir bei derselben Auswahl mehrfach scrollen (z.B. durch Polling-Updates)
    if (lastScrolledIdRef.current === selectedIdNorm) {
      return;
    }

    // finde den Index des selektierten Tasks
    const taskIdx = (tasks || []).findIndex((task) => {
      const idNorm = normalize(task.task_id || task.name || task.id);
      return idNorm === selectedIdNorm;
    });
    if (taskIdx === -1) return;

    const pos = nodeMap.get(taskIdx);
    if (!pos) return;

    const container = svgContainerRef.current;

    // gewünschte Scrollposition berechnen (zentriert um den Knoten)
    const targetX = pos.x + boxWidth / 2;
    const targetY = pos.y + boxHeight / 2;

    const scrollLeft = Math.max(0, targetX - container.clientWidth / 2);
    const scrollTop = Math.max(0, targetY - container.clientHeight / 2);

    container.scrollTo({ left: scrollLeft, top: scrollTop, behavior: "smooth" });

    // merken, dass wir für diese ID bereits gescrollt haben
    lastScrolledIdRef.current = selectedIdNorm;
  }, [selectedIdNorm, tasks, nodeMap, boxWidth, boxHeight]);

  if (!tasks || tasks.length === 0) {
    return (
      <div className="graphical-flow">
        <h3>Graphical Task Sequence</h3>
        <div>No tasks available.</div>
      </div>
    );
  }

  // Calculate SVG dimensions - account for level-based x-offset as well
  const maxLevel = levels.length;
  const maxPerLevel = Math.max(...levels.map((l) => l.length), 1);
  const svgWidth = 100 + maxLevel * levelOffsetX + maxPerLevel * nodeSpacingX + 100;
  const svgHeight = 100 + maxLevel * nodeSpacingY + 100;

  const handleNodeClick = (task) => {
    onSelectTask && onSelectTask(task);
  };

  return (
    <div className="graphical-flow">
      <h3>Task Dependency Graph</h3>
      <div
        className="dependency-tree-root"
        ref={svgContainerRef}
        style={{ position: "relative" }}
      >
        <svg
          width={svgWidth}
          height={svgHeight}
          className="dependency-svg"
          style={{ minWidth: svgWidth, minHeight: svgHeight, display: "block" }}
        >
          {/* Draw edges first (so they appear behind nodes) */}
          {svgLines.map((line, idx) => (
            <line
              key={`line-${idx}`}
              x1={line.x1}
              y1={line.y1}
              x2={line.x2}
              y2={line.y2}
              stroke="#999"
              strokeWidth="1.5"
            />
          ))}

          {/* Draw nodes */}
          {(tasks || []).map((task, taskIdx) => {
            const pos = nodeMap.get(taskIdx);
            if (!pos) return null;

            const idNorm = normalize(task.task_id || task.name || task.id);
            const isSelected = selectedIdNorm && selectedIdNorm === idNorm;

            const cssClass = getTaskClass(task, isSelected);
            const partLabel = task.part ? String(task.part) : null;

            return (
              <g
                key={taskIdx}
                transform={`translate(${pos.x}, ${pos.y})`}
                onClick={() => handleNodeClick(task)}
                style={{ cursor: "pointer" }}
              >
                <rect
                  width={boxWidth}
                  height={boxHeight}
                  rx="4"
                  className={`task-node ${cssClass}`}
                />
                <text
                  x={boxWidth / 2}
                  y={boxHeight / 2 - 20}
                  textAnchor="middle"
                >
                  Task {task.id}
                </text>
                <text
                  x={boxWidth / 2}
                  y={boxHeight / 2 - 5}
                  textAnchor="middle"
                  className="task-label"
                >
                  {task.name}
                </text>
                <text
                  x={boxWidth / 2}
                  y={boxHeight / 2 + 15}
                  textAnchor="middle"
                  className="task-actor"
                >
                  {task.actor || "?"}
                </text>
                {partLabel && (
                  <text
                    x={boxWidth / 2}
                    y={boxHeight / 2 + 30}
                    textAnchor="middle"
                    className="task-part"
                  >
                    {partLabel}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

export default GraphicalTaskSequence;

