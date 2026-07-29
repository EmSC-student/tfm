import React, { useState } from "react";
import axios from "axios";

function AssignmentProposalPanel({ participantId, participantMode, onConfirmed }) {
  const [proposal, setProposal]   = useState(null);
  const [loading, setLoading]     = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError]         = useState("");
  const [edits, setEdits]         = useState({});

  const fetchProposal = async () => {
    if (!participantId) {
      setError("Introduce el Participant ID antes de generar la propuesta.");
      return;
    }
    setLoading(true);
    setError("");
    setEdits({});
    try {
      const res = await axios.get(
        `http://localhost:8000/api/v1/ergonomics-assignment/propose/${participantId}`
      );
      setProposal(res.data);
    } catch (e) {
      setError(
        e?.response?.data?.detail || "Error al obtener la propuesta"
      );
    } finally {
      setLoading(false);
    }
    const endpoint = participantMode === "experiment_ergo"
      ? `http://localhost:8000/api/v1/ergonomics-assignment/propose/${participantId}`
      : `http://localhost:8000/api/v1/time-allocation/propose/${participantId}`;
    
    const res = await axios.get(endpoint);
    setProposal(res.data);
  };

  const handleActorChange = (taskId, newActor) => {
    setEdits((prev) => ({ ...prev, [taskId]: newActor }));
  };

  const getActor = (task) =>
    edits[task.task_id] ?? task.proposed_actor;

  const handleConfirm = async () => {
    if (!proposal) return;
    setConfirming(true);
    setError("");
    try {
      const tasks = proposal.tasks
        .filter((t) => t.task_id && t.task_id.trim() !== "")  // ← añadir esto
        .map((t) => ({
          task_id: t.task_id,
          actor:   getActor(t),
      }));

      const confirmEndpoint = participantMode === "experiment_ergo"
        ? "http://localhost:8000/api/v1/ergonomics-assignment/confirm"
        : "http://localhost:8000/api/v1/time-allocation/confirm";

      await axios.post(confirmEndpoint, { participant_id: participantId, tasks });
      onConfirmed && onConfirmed(tasks);
      setProposal(null);
      setEdits({});
    } catch (e) {
      setError(
        e?.response?.data?.detail || "Error al confirmar la asignación"
      );
    } finally {
      setConfirming(false);
    }
  };

  const robotCount = proposal
    ? proposal.tasks.filter((t) => getActor(t) === "ROBOT").length
    : 0;

  return (
    <div style={{
      border: "1px solid #1976d2",
      borderRadius: "0.4vw",
      padding: "0.8vw",
      background: "#f0f7ff",
      marginBottom: "0.5vw",
      fontSize: "0.85vw",
    }}>
      <div style={{ fontWeight: "bold", color: "#1976d2", marginBottom: "0.5vw" }}>
        {participantMode === "experiment_ergo"
          ? "🤖 Assignment proposal — Block B"
          : "🤖 Assignment proposal — Block A"}
      </div>

      {error && (
        <div style={{ color: "#f44336", marginBottom: "0.4vw", fontSize: "0.8vw" }}>
          ⚠️ {error}
        </div>
      )}

      <button
        onClick={fetchProposal}
        disabled={loading}
        style={{
          backgroundColor: loading ? "#ccc" : "#1976d2",
          color: "white",
          border: "none",
          padding: "0.35vw 0.7vw",
          borderRadius: "0.3vw",
          cursor: loading ? "not-allowed" : "pointer",
          fontWeight: "bold",
          marginBottom: "0.5vw",
        }}
      >
        {loading ? "Generating..." : "📊 Generate proposal"}
      </button>

      {proposal && (
        <>
          {/* Resumen */}
          <div style={{
            background: "white",
            border: "1px solid #ddd",
            borderRadius: "0.3vw",
            padding: "0.4vw",
            marginBottom: "0.5vw",
            fontSize: "0.78vw",
          }}>
            <strong>Summary:</strong> {proposal.total_tasks} total tasks —{" "}
            {proposal.fixed_tasks} fixed to human —{" "}
            {proposal.eligible_tasks} eligible —{" "}
            max. robot: {proposal.max_robot_tasks} |{" "}
            <span style={{ color: "#1976d2" }}>
              Robot asignado: {robotCount}
            </span>
          </div>

          {/* Tabla de tareas */}
          <div style={{ maxHeight: "30vh", overflowY: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.78vw" }}>
              <thead>
                <tr style={{ background: "#e3f2fd" }}>
                  <th style={thStyle}>Tarea</th>
                  <th style={thStyle}>Descripción</th>
                  <th style={thStyle}>Score</th>
                  <th style={thStyle}>Actor</th>
                </tr>
              </thead>
              <tbody>
                {proposal.tasks.map((task) => {
                  const actor      = getActor(task);
                  const isFixed    = task.fixed_to_human;
                  const isRobot    = actor === "ROBOT";
                  const rowBg      = isRobot ? "#e8f5e9" : isFixed ? "#fff3e0" : "white";

                  return (
                    <tr key={task.task_id} style={{ background: rowBg }}>
                      <td style={tdStyle}>
                        {task.task_id}
                        {isFixed && (
                          <span style={{ color: "#f44336", marginLeft: 4 }}>🔒</span>
                        )}
                      </td>
                      <td style={{ ...tdStyle, maxWidth: "12vw", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {task.description || "—"}
                      </td>
                      <td style={{ ...tdStyle, textAlign: "center" }}>
                        {participantMode === "experiment_ergo"
                          ? (task.has_ergo_data
                            ? <span style={{ background: scoreColor(task.normalized_score), color: "white", padding: "0.1vw 0.3vw", borderRadius: "0.2vw", fontSize: "0.72vw" }}>
                                {(task.normalized_score * 100).toFixed(0)}%
                              </span>
                            : <span style={{ color: "#999" }}>sin datos</span>)
                          : (task.finish_time_s != null
                            ? <span style={{ fontSize: "0.72vw" }}>{task.finish_time_s}s</span>
                            : <span style={{ color: "#999" }}>sin datos</span>)
                        }
                      </td>
                      <td style={tdStyle}>
                        {isFixed ? (
                          <span style={{ color: "#f57c00", fontWeight: "bold" }}>
                            HUMAN1 🔒
                          </span>
                        ) : (
                          <select
                            value={actor}
                            onChange={(e) =>
                              handleActorChange(task.task_id, e.target.value)
                            }
                            style={{
                              fontSize: "0.75vw",
                              padding: "0.1vw 0.2vw",
                              borderRadius: "0.2vw",
                              border: "1px solid #ccc",
                              background: isRobot ? "#c8e6c9" : "#fff9c4",
                            }}
                          >
                            <option value="HUMAN1">HUMAN1</option>
                            <option value="ROBOT">ROBOT</option>
                          </select>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Botón confirmar */}
          <div style={{ marginTop: "0.5vw", display: "flex", gap: "0.4vw", alignItems: "center" }}>
            <button
              onClick={handleConfirm}
              disabled={confirming}
              style={{
                backgroundColor: confirming ? "#ccc" : "#4caf50",
                color: "white",
                border: "none",
                padding: "0.4vw 0.8vw",
                borderRadius: "0.3vw",
                cursor: confirming ? "not-allowed" : "pointer",
                fontWeight: "bold",
              }}
            >
              {confirming ? "Confirmando..." : "✅ Confirmar asignación"}
            </button>
            <button
              onClick={() => { setProposal(null); setEdits({}); }}
              style={{
                backgroundColor: "#f5f5f5",
                border: "1px solid #ccc",
                padding: "0.4vw 0.8vw",
                borderRadius: "0.3vw",
                cursor: "pointer",
              }}
            >
              Cancelar
            </button>
          </div>
        </>
      )}
    </div>
  );
}

const thStyle = {
  padding: "0.3vw 0.4vw",
  textAlign: "left",
  borderBottom: "1px solid #ddd",
  fontWeight: "bold",
};

const tdStyle = {
  padding: "0.25vw 0.4vw",
  borderBottom: "1px solid #f0f0f0",
};

function scoreColor(score) {
  if (score >= 0.7) return "#f44336";
  if (score >= 0.4) return "#ff9800";
  return "#4caf50";
}

export default AssignmentProposalPanel;