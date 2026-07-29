import React, { useEffect, useState, useRef } from "react";
import "./ErgonomicsPanel.css";

// Colores por nivel de riesgo REBA
const REBA_COLORS = {
  "Negligible": "#4caf50",
  "Low":           "#8bc34a",
  "Medium":          "#ff9800",
  "High":           "#f44336",
  "Very High":       "#b71c1c",
};
// Colores por nivel de riesgo RULA
const RULA_COLORS = {
  "Acceptable":       "#4caf50",
  "Investigate":      "#ff9800",
  "Change soon":  "#f44336",
  "Change now":      "#b71c1c",
};

function RiskBadge({ score, nivel, colors, label }) {
  const color = colors[nivel] || "#999";
  return (
    <div className="ergo-risk-badge" style={{ borderColor: color }}>
      <div className="ergo-risk-label">{label}</div>
      <div className="ergo-risk-score" style={{ color }}>
        {score ?? "—"}
      </div>
      <div className="ergo-risk-nivel" style={{ backgroundColor: color }}>
        {nivel || "No data"}
      </div>
    </div>
  );
}

function AngleBar({ label, value, max = 90, color = "#1976d2" }) {
  const pct = Math.min(100, Math.abs(value ?? 0) / max * 100);
  return (
    <div className="ergo-angle-row">
      <div className="ergo-angle-label">{label}</div>
      <div className="ergo-angle-bar-bg">
        <div
          className="ergo-angle-bar-fill"
          style={{ width: `${pct}%`, backgroundColor: color }}
        />
      </div>
      <div className="ergo-angle-value">{value != null ? `${value}°` : "—"}</div>
    </div>
  );
}

function CalibrationButton({ participantId }) {
  const [phase, setPhase]           = useState("idle");
  // idle | warmup | capturing | done | error
  const [countdown, setCountdown]   = useState(0);
  const [progress, setProgress]     = useState(0);
  const [reference, setReference]   = useState(null);
  const [message, setMessage]       = useState("");
  const pollRef                     = useRef(null);
  const WARMUP_S                    = 5;
  const CAPTURE_S                   = 5;

  // Limpiar polling al desmontar
  useEffect(() => {
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  const handleCalibrate = async () => {
    if (phase === "warmup" || phase === "capturing") return;

    setPhase("warmup");
    setProgress(0);
    setReference(null);
    setCountdown(WARMUP_S);
    setMessage("Stand up and keep your arms relaxed...");

    try {
      await fetch("http://localhost:8000/api/v1/ergonomics/calibration/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          participant_id: participantId || "default",
          warmup_s: WARMUP_S,
        }),
      });
    } catch (e) {
      setPhase("error");
      setMessage("Error initializing calibration");
      return;
    }

    // Polling del estado cada 200ms
    pollRef.current = setInterval(async () => {
      try {
        const resp = await fetch(
          "http://localhost:8000/api/v1/ergonomics/calibration/status"
        );
        const data = await resp.json();

        if (data.phase === "warmup") {
          setPhase("warmup");
          setCountdown(Math.ceil(data.remaining_s));
          setMessage("Stand up and keep your arms relaxed...");
        } else if (data.phase === "capturing") {
          setPhase("capturing");
          setProgress(Math.round(data.progress * 100));
          setCountdown(Math.ceil(data.remaining_s));
          setMessage("Capturing neutral posture...");
        } else if (data.phase === "done" && !data.calibrating) {
          // Finalizar
          clearInterval(pollRef.current);
          const finishResp = await fetch(
            "http://localhost:8000/api/v1/ergonomics/calibration/finish",
            { method: "POST" }
          );
          const finishData = await finishResp.json();
          if (finishData.status === "ok") {
            setReference(finishData.reference_angles);
            setPhase("done");
            setProgress(100);
            setMessage(
              `✅ Calibrated — ${finishData.frames_used} frames`
            );
          } else {
            setPhase("error");
            setMessage("No calibration data available. Please try again.");
          }
        }
      } catch (e) {
        clearInterval(pollRef.current);
        setPhase("error");
        setMessage("Error during the calibration");
      }
    }, 200);
  };

  // Colores y textos según fase
  const btnColor =
    phase === "done"       ? "#4caf50" :
    phase === "warmup"     ? "#ff9800" :
    phase === "capturing"  ? "#1976d2" :
    phase === "error"      ? "#f44336" : "#1976d2";

  const btnText =
    phase === "warmup"    ? `⏳ Get ready... ${countdown}s` :
    phase === "capturing" ? `📐 Capturing ${progress}%` :
    phase === "done"      ? "✅ Calibrated" :
    phase === "error"     ? "❌ Retry" : "📐 Calibrate";

  const isActive = phase === "warmup" || phase === "capturing";

  return (
    <div style={{ marginBottom: "0.5vw" }}>
      {/* Mensaje de instrucción */}
      {message && (
        <div style={{
          fontSize: "0.65vw",
          color: phase === "error" ? "#f44336" : "#555",
          marginBottom: "0.2vw",
          fontStyle: "italic",
          minHeight: "0.8vw",
        }}>
          {message}
        </div>
      )}

      {/* Barra de progreso (solo durante captura) */}
      {phase === "capturing" && (
        <div style={{
          width: "100%",
          height: "0.4vw",
          backgroundColor: "#e0e0e0",
          borderRadius: "0.2vw",
          marginBottom: "0.2vw",
          overflow: "hidden",
        }}>
          <div style={{
            width: `${progress}%`,
            height: "100%",
            backgroundColor: "#1976d2",
            borderRadius: "0.2vw",
            transition: "width 0.2s ease",
          }} />
        </div>
      )}

      {/* Botón principal */}
      <button
        onClick={handleCalibrate}
        disabled={isActive}
        style={{
          width: "100%",
          padding: "0.4vw",
          backgroundColor: btnColor,
          color: "white",
          border: "none",
          borderRadius: "0.3vw",
          fontSize: "0.75vw",
          fontWeight: "bold",
          cursor: isActive ? "not-allowed" : "pointer",
          opacity: isActive ? 0.85 : 1,
        }}
      >
        {btnText}
      </button>

      {/* Resumen de ángulos de referencia */}
      {phase === "done" && reference && (
        <div style={{
          fontSize: "0.6vw",
          color: "#555",
          marginTop: "0.3vw",
          lineHeight: 1.4,
        }}>
          {Object.entries(reference).map(([k, v]) => (
            <div key={k}>
              {k}: <strong>{v}°</strong>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function ErgonomicsPanel({ taskActive, taskId, participantId }) {
  const [data, setData]           = useState(null);
  const [connected, setConnected] = useState(false);
  const [showLateral, setShowLateral] = useState(true);
  const [camerasStarted, setCamerasStarted] = useState(false);
  const [cameraError, setCameraError]       = useState("");
  const wsRef = useRef(null);

  const handleStartCameras = async () => {
    try {
      const res = await fetch("http://localhost:8000/api/v1/ergonomics/start-cameras", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ camera_lateral: 0, camera_frontal: 1 }),
      });
      if (res.ok) {
        setCamerasStarted(true);
        setCameraError("");
      } else {
        setCameraError("Error starting cameras");
      }
    } catch (e) {
      setCameraError("Could not connect to camera service");
    }
  };

  // ── WebSocket para datos en tiempo real ──
  useEffect(() => {
    const connect = () => {
      const ws = new WebSocket("ws://localhost:8000/api/v1/ergonomics/ws");
      wsRef.current = ws;

      ws.onopen = () => {
        setConnected(true);
        console.log("✅ WebSocket ergonomy connected");
      };

      ws.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data);
          if (parsed && Object.keys(parsed).length > 0) {
            setData(parsed);
          }
        } catch (e) {
          console.warn("⚠️ Error parseando datos ergonomía:", e);
        }
      };

      ws.onclose = () => {
        setConnected(false);
        console.warn("🔌 WebSocket ergonomía desconectado. Reconectando...");
        setTimeout(connect, 2000);
      };

      ws.onerror = (e) => {
        console.error("❌ WebSocket ergonomic error:", e);
        ws.close();
      };
    };

    connect();
    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  const reba    = data?.reba    || {};
  const rula    = data?.rula    || {};
  const angles  = data?.angles  || {};
  const frontal = data?.frontal || null;

  // Ángulo de tronco para color de barra
  const getAngleColor = (angle, thresholds) => {
    const a = Math.abs(angle ?? 0);
    if (a < thresholds[0]) return "#4caf50";
    if (a < thresholds[1]) return "#ff9800";
    return "#f44336";
  };

  return (
    <div className="ergo-panel">
      {/* Cabecera */}
      <div className="ergo-header">
        <span className="ergo-title">📐 Real-time Ergonomics</span>
        <span
          className={`ergo-status-dot ${connected ? "connected" : "disconnected"}`}
          title={connected ? "Connected" : "Disconnected"}
        />
      </div>

      {/* Banner calibración / tarea activa */}
      {taskActive && taskId && (
        <div className="ergo-task-banner">
          ⏱ Measuring: <strong>{taskId}</strong>
        </div>
      )} 

        
      {/* Ángulos articulares */}
      <div className="ergo-angles-section">
        <div className="ergo-section-title">Joint Angles</div>
        <AngleBar
          label="Torso"
          value={angles.tronco}
          max={90}
          color={getAngleColor(angles.tronco, [20, 60])}
        />
        <AngleBar
          label="Neck"
          value={angles.cuello}
          max={45}
          color={getAngleColor(angles.cuello, [10, 20])}
        />
        <AngleBar
          label="Arm"
          value={angles.brazo}
          max={180}
          color={getAngleColor(angles.brazo, [45, 90])}
        />
        <AngleBar
          label="Forearm"
          value={angles.antebrazo}
          max={180}
          color={getAngleColor(angles.antebrazo, [60, 100])}
        />
        <AngleBar
          label="Wrist"
          value={angles.muneca}
          max={45}
          color={getAngleColor(angles.muneca, [10, 15])}
        />
      </div>

      {/* Stream de vídeo */}
      <div className="ergo-video-section">
        <div className="ergo-video-tabs">
          <button
            className={`ergo-tab ${showLateral ? "active" : ""}`}
            onClick={() => setShowLateral(true)}
          >
          Lateral
          </button>
          <button
            className={`ergo-tab ${!showLateral ? "active" : ""}`}
            onClick={() => setShowLateral(false)}
          >
            Frontal
          </button>
        </div>
        <img
          key={showLateral ? "lateral" : "frontal"}
          className="ergo-video-stream"
          src={
            showLateral
              ? "http://localhost:8000/api/v1/ergonomics/stream/lateral"
              : "http://localhost:8000/api/v1/ergonomics/stream/frontal"
          }
          alt={showLateral ? "Lateral Camera" : "Frontal Camera"}
        />
      </div>

      {!camerasStarted && (
        <button
              onClick={handleStartCameras}
              style={{
                  width: "100%",
                  padding: "0.4vw",
                  backgroundColor: "#1976d2",
                  color: "white",
                  border: "none",
                  borderRadius: "0.3vw",
                  fontSize: "0.75vw",
                  fontWeight: "bold",
                  cursor: "pointer",
                  marginBottom: "0.5vw",
                }}
          >
                📷 Start cameras
          </button>
      )}
      {camerasStarted && (
          <div style={{ fontSize: "0.65vw", color: "#4caf50", marginBottom: "0.3vw" }}>
              ✅ Cameras running
          </div>
      )}
      {cameraError && (
          <div style={{ fontSize: "0.65vw", color: "#f44336", marginBottom: "0.3vw" }}>
              ⚠️ {cameraError}
          </div>
      )}
      <CalibrationButton participantId={taskId} />
      
      {/* Scores REBA y RULA */}
      <div className="ergo-scores-row">
        <RiskBadge
          label="REBA"
          score={reba.score_reba}
          nivel={reba.nivel_riesgo}
          colors={REBA_COLORS}
        />
        <RiskBadge
          label="RULA"
          score={rula.score_rula}
          nivel={rula.nivel_riesgo}
          colors={RULA_COLORS}
        />
      </div>

      {/* No data */}
      {!data && connected && (
        <div className="ergo-no-data">
          Waiting for camera data...
        </div>
      )}
      {!connected && (
        <div className="ergo-no-data ergo-disconnected">
          ⚠️ Ergonomic service unavailable
        </div>
      )}
    </div>
  );
}

export default ErgonomicsPanel;