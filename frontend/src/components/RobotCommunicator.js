import React, { useEffect, useState } from "react";
import "./RobotCommunicator.css";

const RobotCommunicator = ({ message, robotExecutionMessage, currentRobotTaskImage, handlePause, handleResume, isRobotRunning, robotPaused, isPausing, isResuming }) => {
  console.log("🔍 RobotCommunicator props:", {
    message,
    robotExecutionMessage,
    currentRobotTaskImage,
  });

  const [pendingRobotTasks, setPendingRobotTasks] = useState([]);
  const [pendingError, setPendingError] = useState(null);
  const [blockedInfo, setBlockedInfo] = useState(null);
  const [currentRobotTask, setCurrentRobotTask] = useState(null);

  // Fetch pending ROBOT tasks (and thus their dependencies) from backend
  useEffect(() => {
    const controller = new AbortController();

    const fetchPending = async () => {
      try {
        const resp = await fetch(
          "http://127.0.0.1:8000/api/v1/robot/pending-tasks",
          { signal: controller.signal }
        );
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const data = await resp.json();

        // New API format example:
        // {
        //   pending: [ { task_id, description, ... } ],
        //   blocked: { has_work, reasons: [...], blocking_dependencies: [...] }
        // }

        if (Array.isArray(data)) {
          // legacy: array of tasks
          setPendingRobotTasks(data);
          setBlockedInfo(null);
          setCurrentRobotTask(null);
        } else {
          const pending = Array.isArray(data.pending)
            ? data.pending
            : Array.isArray(data.tasks)
            ? data.tasks
            : [];

          setPendingRobotTasks(pending);
          setBlockedInfo(data.blocked || null);

          // determine current task the robot is working on (first pending element)
          if (pending && pending.length > 0) {
            setCurrentRobotTask(pending[0]);
          } else {
            setCurrentRobotTask(null);
          }
        }

        setPendingError(null);
      } catch (err) {
        if (err.name === "AbortError") return;
        console.error("[RobotCommunicator] Failed to load pending robot tasks", err);
        setPendingError("Pending robot tasks not available.");
        setBlockedInfo(null);
        setCurrentRobotTask(null);
      }
    };

    fetchPending();

    // Poll frequently so the view stays up to date
    const intervalId = setInterval(fetchPending, 500);
    return () => {
      controller.abort();
      clearInterval(intervalId);
    };
  }, []);

  const renderPendingTasks = () => {
    if (pendingError) {
      return <div className="robot-pending-error">{pendingError}</div>;
    }

    if ((!pendingRobotTasks || pendingRobotTasks.length === 0) && !blockedInfo) {
      return <div className="robot-pending-empty">No pending ROBOT tasks.</div>;
    }

    // determine if there is any real blocking information we want to show
    const hasBlockingInfo =
      blockedInfo &&
      ((Array.isArray(blockedInfo.reasons) && blockedInfo.reasons.length > 0) ||
        (Array.isArray(blockedInfo.blocking_dependencies) &&
          blockedInfo.blocking_dependencies.length > 0));

    return (
      <>
        {currentRobotTask && (
          <div className="robot-current-task">
            <div className="robot-current-title">Current Robot Task</div>
            <div className="robot-current-body">
              <div className="robot-current-id">{currentRobotTask.task_id || currentRobotTask.id}</div>
            </div>
          </div>
        )}

        {hasBlockingInfo && (
          <div className="robot-blocked-box">
            <div className="robot-blocked-title">Blocking dependencies</div>
            {Array.isArray(blockedInfo.reasons) && blockedInfo.reasons.length > 0 && (
              <ul className="robot-blocked-reasons">
                {blockedInfo.reasons.map((r, idx) => (
                  <li key={idx}>
                    <strong>{r.code}</strong>: {r.message}
                  </li>
                ))}
              </ul>
            )}
            {Array.isArray(blockedInfo.blocking_dependencies) &&
              blockedInfo.blocking_dependencies.length > 0 && (
                <ul className="robot-blocking-deps">
                  {blockedInfo.blocking_dependencies.map((b, idx) => (
                    <li key={idx}>
                      Task <strong>{b.task_id}</strong> is waiting for: {Array.isArray(b.missing) ? b.missing.join(", ") : String(b.missing)}
                    </li>
                  ))}
                </ul>
              )}
          </div>
        )}
      </>
    );
  };

  return (
    <div className="robot-communicator">
      {/* make content box a full-height column so the image can be pushed to bottom */}
      <div className="robot-content-box" style={{ display: "flex", flexDirection: "column", height: "100%", padding: "0.4vw" }}>
        <h3 style={{ fontSize: "0.9vw", margin: "0 0 0.3vw 0" }}>🤖 Robot Communicator</h3>

        <div style={{ display: "flex", gap: "0.6vw", marginBottom: "0.6vw" }}>
          <button onClick={handlePause} disabled={!isRobotRunning || robotPaused || isPausing || isResuming} style={{ backgroundColor: isPausing ? "#ffa500" : (!isRobotRunning || robotPaused) ? "gray" : "#f0ad4e", color: "white", border: "none", padding: "0.35vw 0.6vw", borderRadius: "0.3vw", cursor: (!isRobotRunning || robotPaused) ? "not-allowed" : "pointer", fontWeight: "bold" }}>{isPausing ? "⏳ Pausing…" : "⏸️ Pause"}</button>
          <button onClick={handleResume} disabled={!robotPaused || isResuming || isPausing} style={{ backgroundColor: isResuming ? "#28a745" : robotPaused ? "#28a745" : "gray", color: "white", border: "none", padding: "0.35vw 0.6vw", borderRadius: "0.3vw", cursor: robotPaused ? "pointer" : "not-allowed", fontWeight: "bold" }}>{isResuming ? "⏳ Resuming…" : "▶️ Resume"}</button>
        </div>

       <div className="robot-pending-section">
         {renderPendingTasks()}
       </div>
      </div>
    </div>
  );
};

export default RobotCommunicator;
