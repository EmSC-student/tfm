import React, { useMemo, useState, useEffect, useRef } from "react";
import axios from "axios";
import "./HumanInstruction.css";

function HumanInstruction({
  currentInstruction,
  nextHumanTask,
  finished,
  blocked,
  blockedMessage,
  blockedInfo,
  startPressed,
  robotInitialized,
  onLogAction,
  onTaskStarted,
  onTaskFinished,
}) {
  const instructionText =
    currentInstruction?.description || currentInstruction?.name || "";

  const [taskState, setTaskState] = useState("idle"); // "idle" | "running"
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const intervalRef = useRef(null);

  // Reiniciar e iniciar automáticamente cuando cambia la tarea
  useEffect(() => {
    setElapsedSeconds(0);
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }

    if (!currentInstruction) {
      setTaskState("idle");
      return;
    }

    const isBlocked = blocked || !startPressed || !robotInitialized;
    if (isBlocked) {
      setTaskState("idle");
      return;
    }

    const taskId = currentInstruction?.name || currentInstruction?.id;

    const startMeasurement = async () => {
      try {
        await axios.post("http://localhost:8000/api/v1/ergonomics/task/start", {
          task_id: taskId,
        });
      } catch (e) {
        console.warn("⚠️ Failed to start ergonomic measurement:", e.message);
      }
      setTaskState("running");
      intervalRef.current = setInterval(() => {
        setElapsedSeconds((prev) => prev + 1);
      }, 1000);
      onTaskStarted && onTaskStarted(taskId);
    };

    startMeasurement();

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentInstruction?.id, blocked, startPressed, robotInitialized]);

  useEffect(() => {
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, []);

  const formatTime = (secs) => {
    const m = Math.floor(secs / 60).toString().padStart(2, "0");
    const s = (secs % 60).toString().padStart(2, "0");
    return `${m}:${s}`;
  };

  const handleNext = async () => {
    if (!currentInstruction) return;
    if (taskState !== "running") return;

    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }

    const taskId = currentInstruction?.name || currentInstruction?.id;
    let ergoSummary = null;

    try {
      const resp = await axios.post("http://localhost:8000/api/v1/ergonomics/task/stop");
      ergoSummary = resp.data;
    } catch (e) {
      console.warn("⚠️ Failed to obtain ergonomic summary:", e.message);
    }

    try {
      const encoded = encodeURIComponent(taskId);
      await axios.post(`http://localhost:8000/api/v1/orchestration/confirm-human-task/${encoded}`);
      onLogAction && onLogAction("confirm_human_task", taskId, {
        ergo_summary: ergoSummary,
        elapsed_s: elapsedSeconds,
      });
    } catch (e) {
      console.error("❌ Confirm failed:", e);
    }

    onTaskFinished && onTaskFinished(taskId, ergoSummary);
    nextHumanTask && nextHumanTask();
  };

  const piecePath =
    currentInstruction?.piece_image_url ||
    currentInstruction?.piece_image ||
    null;
  const pieceImgSrc = piecePath
    ? piecePath.startsWith("http")
      ? piecePath
      : `${window.location.protocol}//${window.location.hostname}:8000${
          piecePath.startsWith("/") ? piecePath : "/" + piecePath
        }`
    : null;

  const assemblyPath =
    currentInstruction?.instruction_image_url ||
    currentInstruction?.instruction_image ||
    null;
  const assemblyImgSrc = assemblyPath
    ? assemblyPath.startsWith("http")
      ? assemblyPath
      : `${window.location.protocol}//${window.location.hostname}:8000${
          assemblyPath.startsWith("/") ? assemblyPath : "/" + assemblyPath
        }`
    : null;

  const timerColor = taskState === "running" ? "#2e7d32" : "#666";
  const isBlocked = blocked || !startPressed || !robotInitialized;

  return (
    <div className="instruction-panel">
      {finished ? (
        <div className="completion-message">
          <h2>🎉 All tasks completed!</h2>
        </div>
      ) : currentInstruction ? (
        <>
          <div className="instruction-text">
            <h4>👤 Human task instruction</h4>

            <div
              style={{
                fontSize: "0.8vw",
                color: "#666",
                marginBottom: "0.5vw",
                fontStyle: "italic",
              }}
            >
              {currentInstruction.id}
            </div>

            <p>{instructionText}</p>

            {blocked && (
              <div className="blocked-message">
                <div className="blocked-icon">⚠️</div>
                <div className="blocked-text">{blockedMessage}</div>
              </div>
            )}
            {!startPressed && !blocked && robotInitialized && (
              <div className="blocked-message">
                <div className="blocked-icon">⏸️</div>
                <div className="blocked-text">
                  Press Start to begin the sequence
                </div>
              </div>
            )}
            {!robotInitialized && !blocked && (
              <div className="blocked-message">
                <div className="blocked-icon">🤖</div>
                <div className="blocked-text">
                  Robot not initialized. Please initialize first.
                </div>
              </div>
            )}

            <div className="controls-row">
              <button
                onClick={handleNext}
                disabled={isBlocked || taskState !== "running"}
                style={{
                  backgroundColor: (!isBlocked && taskState === "running") ? "#1976d2" : undefined,
                  color: (!isBlocked && taskState === "running") ? "white" : undefined,
                  padding: "0.6vw 1.5vw",
                  fontSize: "1vw",
                  fontWeight: "bold",
                  border: "none",
                  borderRadius: "0.3vw",
                  cursor: (!isBlocked && taskState === "running") ? "pointer" : "not-allowed",
                }}
                className={(isBlocked || taskState !== "running") ? "blocked-button" : ""}
              >
                Next ➡
              </button>
            </div>
          </div>

          <div className="instruction-image instruction-image-row">
            {pieceImgSrc && (
              <img
                src={pieceImgSrc}
                alt={currentInstruction?.name ? `${currentInstruction.name} - pieza` : "pieza"}
                className="instruction-image-item piece-image"
              />
            )}
            {pieceImgSrc && assemblyImgSrc && (
              <div className="instruction-arrow">→</div>
            )}
            {assemblyImgSrc && (
              <img
                src={assemblyImgSrc}
                alt={currentInstruction?.name ? `${currentInstruction.name} - montaje` : "montaje"}
                className="instruction-image-item main-image"
              />
            )}
          </div>
        </>
      ) : (
        <div>
          <h3>No pending tasks.</h3>
        </div>
      )}
    </div>
  );
}

export default HumanInstruction;