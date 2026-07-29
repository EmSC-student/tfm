// javascript
import React, { useState, useEffect, useRef } from "react";

function TopBar({
  participantId,
  participantMode,
  onParticipantIdChange,
  onParticipantModeChange,
  saveParticipant,
  participantSaved,
  participantSaving,
  taskOrder,
  setTaskOrder,
  _allTasksAssigned,
  startRobot,
  robotInitialized,
  _resetEnabled,
  handleResetAfterRun,
  handleInitializeRobot,
  handlePause,
  handleResume,
  robotPaused,
  isInitializingRobot,
  isPausing,
  isResuming,
  // Upload-Props
  tasksFile,
  boardsFile,
  onTasksFileChange,
  onBoardsFileChange,
  uploadFiles,
  isUploadingFiles,
  fileUploadMessage,
  // NEU: laufender Status
  isRobotRunning,
  // NEW: allocation measurement props
  allocationMeasurementState,
  onStartAllocationMeasurement,
  onStopAllocationMeasurement,
  // NEW: logger
  onLogAction,
  sessionStatus,        // { mode, mode_label, sequence, sequence_label, block_started, block_finished }
  // NEW: finished flag (all tasks finished)
  finished,
  allocationAConfirmed
}) {
  // Modal state for Robot Targets
  const [showTargetsModal, setShowTargetsModal] = useState(false);
  const [targets, setTargets] = useState([]);
  const [targetsLoading, setTargetsLoading] = useState(false);
  const [targetsError, setTargetsError] = useState("");
  // NEW: configuration panel toggle (collapsed by default)
  const [showConfiguration, setShowConfiguration] = useState(false);

  const fetchRobotTargets = async () => {
    try {
      onLogAction && onLogAction("fetch_robot_targets", null, {});
      setTargetsLoading(true);
      setTargetsError("");
      // Fetch from provided endpoint
      const res = await fetch("http://127.0.0.1:8000/api/v1/orchestration/robot-targets");
      if (!res.ok) {
        setTargetsError(`HTTP ${res.status}`);
        return;
      }
      const data = await res.json();
      // Expecting an array of targets
      setTargets(Array.isArray(data) ? data : (data?.targets ?? []));
      setShowTargetsModal(true);
    } catch (e) {
      setTargetsError(String(e));
    } finally {
      setTargetsLoading(false);
    }
  };

  // derive allocation measurement flags
  const isAllocationRunning = allocationMeasurementState === "running";
  const isAllocationStopping = allocationMeasurementState === "stopping";

  const isAllocationIdle = allocationMeasurementState === "idle" 
    || allocationMeasurementState === "error"
    || !allocationMeasurementState;

  // Participant state
  const participantSavedFlag = !!participantSaved;
  const robotReady = robotInitialized === true;

  // Base condition: robot initialized and not running
  const canPressRegularStartBase = robotReady && !isRobotRunning;

  // Start (regular orchestration) allowed only when robot initialized, allocation running and prerequisites done
  const skipAllocationModes = ["practice_collab", "experiment_time"];
  const canPressRegularStart = canPressRegularStartBase && (isAllocationRunning || skipAllocationModes.includes(participantMode)) && participantSavedFlag;

  // Start Allocation allowed only when robot is initialized, not running and allocation not yet running, and prerequisites done
  const canPressStartAllocation = robotReady && !isRobotRunning && isAllocationIdle;

  // Initialize allowed only after participant saved (templates optional)
  const canInitialize = !robotReady && !isInitializingRobot && participantSavedFlag;

  // Timer for orchestration run (shows elapsed time since Start pressed)
  const [startTimestamp, setStartTimestamp] = useState(null); // ms
  const [elapsedMs, setElapsedMs] = useState(0);
  const timerRef = useRef(null);
  const pollRef = useRef(null);

  // Current clock (always shown)
  const [currentTimeStr, setCurrentTimeStr] = useState(
    new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
  );

  const formatElapsed = (ms) => {
    if (ms == null || ms < 0) return "00:00";
    const totalSec = Math.floor(ms / 1000);
    const h = Math.floor(totalSec / 3600);
    const m = Math.floor((totalSec % 3600) / 60);
    const s = totalSec % 60;
    if (h > 0)
      return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  // Single effect that manages the interval based on startTimestamp and run state
  useEffect(() => {
    // Clear any existing interval first
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }

    // Start a new interval only if we currently have an active run (startTimestamp set and robot running and not finished)
    if (startTimestamp !== null && isRobotRunning && !finished) {
      timerRef.current = setInterval(() => {
        setElapsedMs(Date.now() - startTimestamp);
      }, 500);
    }

    // Cleanup on unmount
    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [startTimestamp, isRobotRunning, finished]);

  // Finalize elapsed when run stops or finishes
  useEffect(() => {
    if (!isRobotRunning && startTimestamp !== null) {
      const finalElapsed = Date.now() - startTimestamp;
      setElapsedMs(finalElapsed);
      // keep timer cleared; elapsed stays frozen until reset
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      try {
        localStorage.setItem("topbar_lastElapsedMs", String(finalElapsed));
      } catch (e) {
        // ignore
      }
    }
  }, [isRobotRunning, startTimestamp]);

  // Load persisted start timestamp or last elapsed time from localStorage (so duration survives reload)
  useEffect(() => {
    try {
      const savedStart = localStorage.getItem("topbar_startTimestamp");
      const savedLastElapsed = localStorage.getItem("topbar_lastElapsedMs");
      if (savedStart) {
        const n = Number(savedStart);
        if (!Number.isNaN(n) && n > 0) {
          setStartTimestamp(n);
          setElapsedMs(Date.now() - n);
          return;
        }
      }
      if (savedLastElapsed) {
        const e = Number(savedLastElapsed);
        if (!Number.isNaN(e) && e >= 0) {
          setStartTimestamp(null);
          setElapsedMs(e);
        }
      }
    } catch (e) {
      // ignore
    }
  }, []);

  // Keep current clock updated every second
  useEffect(() => {
    const id = setInterval(() => {
      setCurrentTimeStr(
        new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
      );
    }, 1000);
    return () => clearInterval(id);
  }, []);

  // Polling for backend assignment status (only to recover timer if page reloaded while run already in progress)
  useEffect(() => {
    let mounted = true;
    const doPoll = async () => {
      try {
        const res = await fetch("/api/v1/orchestration/assignment/status");
        if (!mounted || !res.ok) return;
        const data = await res.json();
        if (data && data.in_progress) {
          if (startTimestamp === null) {
            const ts = Date.now();
            try {
              localStorage.setItem("topbar_startTimestamp", String(ts));
            } catch (e) {}
            setStartTimestamp(ts);
            setElapsedMs(0);
          }
        }
      } catch (e) {
        // ignore polling errors
      }
    };

    doPoll();
    pollRef.current = setInterval(doPoll, 2000);
    return () => {
      mounted = false;
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [startTimestamp]);

  const handleStartClick = async () => {
    const ts = Date.now();
    try {
      localStorage.setItem("topbar_startTimestamp", String(ts));
      localStorage.removeItem("topbar_lastElapsedMs");
    } catch (e) {}
    setStartTimestamp(ts);
    setElapsedMs(0);
    try {
      if (typeof startRobot === "function") await startRobot();
    } catch (e) {
      // on failure, reset timer state
      setStartTimestamp(null);
      setElapsedMs(0);
      try {
        localStorage.removeItem("topbar_startTimestamp");
      } catch (er) {}
      throw e;
    }
  };

  const handleResetClick = async () => {
    setStartTimestamp(null);
    setElapsedMs(0);
    try {
      localStorage.removeItem("topbar_startTimestamp");
      localStorage.removeItem("topbar_lastElapsedMs");
    } catch (e) {}
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (typeof handleResetAfterRun === "function") handleResetAfterRun();
  };

  const elapsedDisplay = formatElapsed(elapsedMs);
  
  console.log("[TopBar] robotReady:", robotReady, "isRobotRunning:", isRobotRunning, 
  "isAllocationIdle:", isAllocationIdle, "participantSavedFlag:", participantSavedFlag,
  "canPressStartAllocation:", canPressStartAllocation,
  "allocationMeasurementState:", allocationMeasurementState);

  return (
    <div
      className="top-bar"
      style={{
        position: "sticky",
        top: 0,
        zIndex: 50,
        boxShadow: "0 2px 6px rgba(0,0,0,0.08)",
        flexShrink: 0,
        flexGrow: 0,
        flexBasis: "auto",
        display: "flex",
        flexDirection: "column",
        gap: "0.3vw",
        background: "#f0fcf0ff",
        padding: "0.5vw",
        borderBottom: "0.1vw solid #ccc",
        marginBottom: "0.5vw",
        fontSize: "0.9vw"
      }}
    >
      {/* Configuration toggle */}
      <div style={{ display: "flex", justifyContent: "flex-start", marginBottom: "0.3vw" }}>
        <button
          type="button"
          onClick={() => setShowConfiguration((prev) => !prev)}
          style={{
            backgroundColor: "#6c757d",
            color: "white",
            border: "none",
            padding: "0.3vw 0.7vw",
            borderRadius: "0.3vw",
            cursor: "pointer",
            fontWeight: "bold"
          }}
        >
          {showConfiguration ? "Hide Configuration" : "Show Configuration"}
        </button>
      </div>

      {/* Configuration section: file uploads + upload button + Robot Targets */}
      {showConfiguration && (
        <div
          className="configuration-panel"
          style={{
            border: "1px solid #ccc",
            borderRadius: "0.4vw",
            padding: "0.4vw 0.6vw",
            marginBottom: "0.4vw",
            background: "#ffffff"
          }}
        >
          <div
            style={{
              display: "flex",
              gap: "0.6vw",
              alignItems: "center",
              flexWrap: "wrap",
              marginBottom: "0.2vw"
            }}
          >
            <strong style={{ marginRight: "0.8vw" }}>Configuration</strong>

            <label style={{ fontWeight: "bold" }}>Tasks CSV:</label>
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => onTasksFileChange(e.target.files && e.target.files[0])}
              disabled={isUploadingFiles}
              title="Upload tasks CSV"
            />
            <span style={{ fontSize: "0.8vw", color: "#444" }}>
              {tasksFile ? tasksFile.name : ""}
            </span>

            <label style={{ fontWeight: "bold", marginLeft: "1vw" }}>Boards CSV:</label>
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => onBoardsFileChange(e.target.files && e.target.files[0])}
              disabled={isUploadingFiles}
              title="Upload boards CSV"
            />
            <span style={{ fontSize: "0.8vw", color: "#444" }}>
              {boardsFile ? boardsFile.name : ""}
            </span>

            <button
              onClick={async () => {
                onLogAction &&
                  onLogAction("upload_csv", null, {
                    hasTasks: !!tasksFile,
                    hasBoards: !!boardsFile
                  });
                if (typeof uploadFiles === "function") await uploadFiles();
              }}
              disabled={isUploadingFiles || (!tasksFile || !boardsFile)}
              style={{
                marginLeft: "0.5vw",
                backgroundColor: isUploadingFiles ? "#ffa500" : "#007bff",
                color: "white",
                border: "none",
                padding: "0.3vw 0.6vw",
                borderRadius: "0.3vw",
                cursor: isUploadingFiles ? "not-allowed" : "pointer",
                fontWeight: "bold"
              }}
            >
              {isUploadingFiles ? "Uploading…" : "Upload CSVs"}
            </button>

            <span
              style={{
                marginLeft: "0.6vw",
                fontSize: "0.85vw",
                color: fileUploadMessage?.startsWith("✅") ? "green" : "red"
              }}
            >
              {fileUploadMessage}
            </span>

            {/* Robot Targets Button */}
            <button
              onClick={fetchRobotTargets}
              style={{
                marginLeft: "1vw",
                backgroundColor: "#6c63ff",
                color: "white",
                border: "none",
                padding: "0.3vw 0.6vw",
                borderRadius: "0.3vw",
                cursor: "pointer",
                fontWeight: "bold"
              }}
              title="Show robot target positions"
            >
              🤖 Robot Targets
            </button>
            {targetsLoading && (
              <span
                style={{
                  marginLeft: "0.4vw",
                  fontSize: "0.85vw",
                  color: "#666"
                }}
              >
                Loading…
              </span>
            )}
            {targetsError && (
              <span
                style={{
                  marginLeft: "0.4vw",
                  fontSize: "0.85vw",
                  color: "red"
                }}
              >
                Error: {targetsError}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Controls arranged as columns left-to-right: Participant (ID above, Mode below) | Initialize | Allocation | Start | Save */}
      <div
        style={{
          display: "flex",
          flexDirection: "row",
          gap: "1vw",
          alignItems: "flex-start",
          width: "100%",
          flexWrap: "wrap"
        }}
      >
        {/* Column: Participant fields (ID above, Mode below) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.4vw", minWidth: "18vw" }}>
          <div style={{ display: "flex", gap: "0.6vw", alignItems: "center" }}>
            <label style={{ fontWeight: "bold" }}>Participant ID:</label>
            <input type="text" value={participantId || ""} onChange={(e) => onParticipantIdChange(e.target.value)} placeholder="e.g., P1" style={{ padding: "0.35vw", borderRadius: "0.25vw", border: "1px solid #ccc", minWidth: "10vw" }} />
          </div>
          <div style={{ display: "flex", gap: "0.6vw", alignItems: "center" }}>
            <label style={{ fontWeight: "bold" }}>Mode:</label>
            <select
              value={participantMode || ""}
              onChange={(e) => onParticipantModeChange(e.target.value)}
              style={{ padding: "0.35vw", borderRadius: "0.25vw", border: "1px solid #ccc", background: "white", minWidth: "10vw" }}
          >
            <option value="">-- select --</option>
            <option value="practice_human">Phase 1 — Human Practice</option>
            <option value="robot_demo">Phase 2 — Robot Demo</option>
            <option value="practice_collab">Phase 3 — Collab Practice</option>
            <option value="ergo_measurement">Ergo Measurements</option>
            <option value="experiment_time">Block A — Time Experiment</option>
            <option value="experiment_ergo">Block B — Ergo Experiment</option>
            <option value="experiment_user">Block C — User Experiment</option>
          </select>
          </div>
        </div>

        {/* Column: Save (between Participant and Initialize) */}
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "center", minWidth: "6vw" }}>
          <button
            onClick={async () => { if (typeof saveParticipant === "function") await saveParticipant(); }}
            disabled={participantSaved || participantSaving || !participantId || !participantMode}
            style={{ backgroundColor: participantSaved ? "gray" : participantSaving ? "#ffa500" : "#28a745", color: "white", border: "none", padding: "0.6vw 0.9vw", borderRadius: "0.3vw", cursor: participantSaved ? "not-allowed" : "pointer", fontWeight: "bold" }}
          >
            {participantSaving ? "Saving…" : "Save"}
          </button>
          <div style={{ marginTop: "0.25vw", fontWeight: "bold", color: participantSaved ? "green" : "red", fontSize: "0.85vw" }}>{participantSaved ? "Saved" : "Unsaved"}</div>
        </div>

        {/* Column: Initialize */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.4vw", minWidth: "10vw" }}>
          <label style={{ fontWeight: "bold" }}>Initialize</label>
          <button onClick={handleInitializeRobot} disabled={!canInitialize} style={{ backgroundColor: robotInitialized ? "green" : isInitializingRobot ? "#ffa500" : canInitialize ? "#007bff" : "gray", color: "white", border: "none", padding: "0.45vw 0.9vw", borderRadius: "0.3vw", cursor: !canInitialize ? "not-allowed" : "pointer", fontWeight: "bold" }}>⚙️ Initialize</button>
          {isInitializingRobot && <div style={{ color: "#666", fontSize: "0.8vw" }}>Initializing…</div>}
        </div>

        {/* Column: Task Allocation */}
      {participantMode !== "experiment_time" && (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.4vw", minWidth: "12vw" }}>
          <label style={{ fontWeight: "bold" }}>Task Allocation</label>
          <button onClick={() => { if (isAllocationIdle && canPressStartAllocation && typeof onStartAllocationMeasurement === "function") { onStartAllocationMeasurement(); } else if (isAllocationRunning && typeof onStopAllocationMeasurement === "function") { onStopAllocationMeasurement(); } }} disabled={(!isAllocationRunning && !canPressStartAllocation) || isAllocationStopping} style={{ backgroundColor: isAllocationRunning ? "#6c757d" : canPressStartAllocation ? "#17a2b8" : "gray", color: "white", border: "none", padding: "0.45vw 0.9vw", borderRadius: "0.3vw", cursor: (!isAllocationRunning && !canPressStartAllocation) || isAllocationStopping ? "not-allowed" : "pointer", fontWeight: "bold" }}>{isAllocationStopping ? "Stopping Allocation…" : isAllocationRunning ? "Allocation Running" : "Start Allocation"}</button>
          <div style={{ color: "#444", fontSize: "0.75vw" }}>{isRobotRunning ? "Task assignment editing is locked while execution is running." : isAllocationRunning ? "Editing enabled" : "Press Start Allocation to enable editing"}</div>
        </div>
      )}

        {/* Column: Start */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.4vw", minWidth: "10vw" }}>
          <label style={{ fontWeight: "bold" }}>Start</label>
          <button onClick={handleStartClick} disabled={!canPressRegularStart} style={{ backgroundColor: canPressRegularStart ? "#007bff" : "gray", color: "white", border: "none", padding: "0.45vw 0.9vw", borderRadius: "0.3vw", cursor: canPressRegularStart ? "pointer" : "not-allowed", fontWeight: "bold" }}>▶️ Start</button>
          <div style={{ color: "#666", fontSize: "0.75vw" }}>
            {!participantSaved ? "Save participant first" :
            !robotInitialized ? "Initialize robot" :
            !isAllocationRunning ? "Start Allocation first" :
            participantMode === "experiment_ergo" && !allocationAConfirmed ? "Confirm ergonomic assignment first" :
            participantMode === "experiment_user" ? (isAllocationRunning ? "Ready — participant selects tasks" : "Start Allocation first") :
            isRobotRunning ? "Robot running" : "Ready"}
          </div>
      </div>
    </div>
      {/* Timer Display (top right): elapsed since Start pressed, sin reloj ni etiqueta */}
      <div style={{ position: "absolute", top: "1vw", right: "1vw", textAlign: "right", color: "#333" }}>
        <div style={{ fontSize: "1.1vw", fontWeight: "bold" }}>{elapsedDisplay}</div>
        <button onClick={handleResetClick} style={{ backgroundColor: "#ff4500", color: "white", border: "none", padding: "0.3vw 0.7vw", borderRadius: "0.3vw", cursor: "pointer", fontWeight: "bold", marginTop: "0.3vw" }} title={"Reset tasks and enable editing"}>🔄 Reset</button>
      </div>

      {/* Modal: Robot Targets */}
      {showTargetsModal && (
        <div
          role="dialog"
          aria-modal="true"
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.4)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 100
          }}
          onClick={() => setShowTargetsModal(false)}
        >
          <div
            style={{
              background: "#fff",
              minWidth: "50vw",
              maxWidth: "80vw",
              maxHeight: "70vh",
              overflow: "auto",
              borderRadius: "0.5vw",
              boxShadow: "0 6px 24px rgba(0,0,0,0.2)",
              padding: "1vw"
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.8vw" }}>
              <h3 style={{ margin: 0 }}>Robot Targets</h3>
              <button
                onClick={() => setShowTargetsModal(false)}
                style={{
                  background: "#e0e0e0",
                  border: "none",
                  borderRadius: "0.3vw",
                  padding: "0.2vw 0.6vw",
                  cursor: "pointer"
                }}
              >
                ✖ Close
              </button>
            </div>
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse" }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: "left", borderBottom: "1px solid #ddd", padding: "0.4vw" }}>Task ID</th>
                    <th style={{ textAlign: "left", borderBottom: "1px solid #ddd", padding: "0.4vw" }}>Part</th>
                    <th style={{ textAlign: "left", borderBottom: "1px solid #ddd", padding: "0.4vw" }}>Board</th>
                    <th style={{ textAlign: "left", borderBottom: "1px solid #ddd", padding: "0.4vw" }}>X</th>
                    <th style={{ textAlign: "left", borderBottom: "1px solid #ddd", padding: "0.4vw" }}>Y</th>
                  </tr>
                </thead>
                <tbody>
                  {targets && targets.length > 0 ? (
                    targets.map((t, idx) => (
                      <tr key={idx}>
                        <td style={{ borderBottom: "1px solid #f0f0f0", padding: "0.4vw" }}>{t.task_id ?? ""}</td>
                        <td style={{ borderBottom: "1px solid #f0f0f0", padding: "0.4vw" }}>{t.part ?? ""}</td>
                        <td style={{ borderBottom: "1px solid #f0f0f0", padding: "0.4vw" }}>{t.pick_location?.board ?? ""}</td>
                        <td style={{ borderBottom: "1px solid #f0f0f0", padding: "0.4vw" }}>{t.pick_location?.x ?? ""}</td>
                        <td style={{ borderBottom: "1px solid #f0f0f0", padding: "0.4vw" }}>{t.pick_location?.y ?? ""}</td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={5} style={{ padding: "0.6vw", color: "#666" }}>No data</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
      
      {sessionStatus && sessionStatus.block_finished && (
        <div style={{
          position: "absolute",
          top: "1vw",
          left: "50%",
          transform: "translateX(-50%)",
          background: "#4caf50",
          color: "white",
          padding: "0.3vw 1vw",
          borderRadius: "0.4vw",
          fontSize: "0.85vw",
          fontWeight: "bold",
        }}>
          ✅ {sessionStatus.mode_label} completado
        </div>
      )}
    </div>
  );
}

export default TopBar;
