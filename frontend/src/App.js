// javascript
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import TaskSequenceView from "./components/TaskSequenceView";
import HumanInstruction from "./components/HumanInstruction";
import axios from "axios";
import "./App.css";
import TopBar from "./components/TopBar";
import RobotCommunicator from "./components/RobotCommunicator";
import ErgonomicsPanel from "./components/ErgonomicsPanel";
import AssignmentProposalPanel from "./components/AssignmentProposalPanel";

function App() {
    const [tasks, setTasks] = useState([]);
    const [currentHumanStep, setCurrentHumanStep] = useState(0);
    const [finished, setFinished] = useState(false);
    const [currentRobotTask, setCurrentRobotTask] = useState(null);
    const [executedRobotTasks, setExecutedRobotTasks] = useState([]);
    const [isRobotRunning, setIsRobotRunning] = useState(false);
    const [robotStarted, setRobotStarted] = useState(false);
    const [allocationTime, setAllocationTime] = useState(null);
    const [startTime, setStartTime] = useState(null);
    const [participantId, setParticipantId] = useState(null);
    const [taskOrder, setTaskOrder] = useState("");
    const [showTaskPopup, setShowTaskPopup] = useState(false);
    const [currentTask, setCurrentTask] = useState(null);
    const [userAnswer, setUserAnswer] = useState("");
    const [startPressed, setStartPressed] = useState(false);
    const [robotPaused, setRobotPaused] = useState(false);
    const [robotFinished, setRobotFinished] = useState(false);
    const [robotMessage, setRobotMessage] = useState("");
    const [robotExecutionMessage, setRobotExecutionMessage] = useState("");
    const [currentTaskBlocked, setCurrentTaskBlocked] = useState(false);
    const [blockedTaskMessage, setBlockedTaskMessage] = useState("");
    const [currentTaskOrder, setCurrentTaskOrder] = useState([]);
    const [currentBlockOrder, setCurrentBlockOrder] = useState([]);
    const [taskBlockMapping, setTaskBlockMapping] = useState({});
    const [savedBlockOrder, setSavedBlockOrder] = useState([]);
    const [sessionStatus, setSessionStatus] = useState(null);

    const [showAssignmentProposal, setShowAssignmentProposal] = useState(false);
    // NEW: shared selection between graph and list
    const [selectedTaskId, setSelectedTaskId] = useState(null);

    const [isInitializingRobot, setIsInitializingRobot] = useState(false);
    const [robotInitialized, setRobotInitialized] = useState(false);
    const [finishedTasks, setFinishedTasks] = useState({
        human_finished: [],
        robot_finished: [],
        all_finished: []
    });

    // NEW: allocation measurement state (for task assignment timing)
    const [allocationMeasurementState, setAllocationMeasurementState] = useState("idle"); // "idle" | "running" | "stopping" | "error"
    const [allocationMeasurementError, setAllocationMeasurementError] = useState(null);

    // Flags für laufende Pause/Resume-Requests
    const [isPausing, setIsPausing] = useState(false);
    const [isResuming, setIsResuming] = useState(false);
    

    const [pendingHuman1, setPendingHuman1] = useState([]);

    const skipAllocationModes = ["practice_collab", "experiment_time"];
    // NEW: blocked-info from pending-tasks endpoint (only used when there is no pending task)
    const [blockedInfoHuman1, setBlockedInfoHuman1] = useState(null);

    const activeHuman = "HUMAN1";
    // ── Ergonomía ──
    const [ergoTaskActive, setErgoTaskActive] = useState(false);
    const [ergoTaskId, setErgoTaskId]         = useState(null);
    
    const areAllTasksFinished = useMemo(() => {
        const currentPart = sessionStatus?.sequence_label || sessionStatus?.sequence 
            ? `Assembly-seq${sessionStatus?.sequence}` 
            : null;
    
        const relevantTasks = currentPart 
            ? tasks.filter((t) => t.part === currentPart)
            : tasks;
    
        if (relevantTasks.length === 0) return false;
    
        const humanTasks = relevantTasks.filter((t) => t.actor?.toUpperCase() === "HUMAN1");
        const robotTasks = relevantTasks.filter((t) => t.actor?.toUpperCase() === "ROBOT");
        const humanDone  = humanTasks.length === 0 || finishedTasks.human_finished.filter(id => 
            humanTasks.some(t => t.name === id)).length >= humanTasks.length;
        const robotDone  = robotTasks.length === 0 || finishedTasks.robot_finished.filter(id => 
            robotTasks.some(t => t.name === id)).length >= robotTasks.length;
    
        return humanDone && robotDone && relevantTasks.length > 0;
    }, [tasks, finishedTasks, sessionStatus]);

    // Neu: participant mode (statt Toggle) – default to 'not relevant'
    const [participantMode, setParticipantMode] = useState(() => {
        const stored = localStorage.getItem("participantMode");
        return stored && stored.trim() !== "" ? stored : "not relevant";
    });

    // Status für explizites Speichern
    const [participantSaved, setParticipantSaved] = useState(true);
    const [participantSaving, setParticipantSaving] = useState(false);

    // Neue States für CSV Upload
    const [tasksFile, setTasksFile] = useState(null);
    const [boardsFile, setBoardsFile] = useState(null);
    const [isUploadingFiles, setIsUploadingFiles] = useState(false);
    const [fileUploadMessage, setFileUploadMessage] = useState("");

    const isAdvancingSequenceRef = useRef(false);
    const [allocationAConfirmed, setAllocationAConfirmed] = useState(false);

    const secondaryTasks = useMemo(
        () => [
            { image: "Q1.png",  options: [1,2,3,4,5,6], answer: "5" },
            { image: "Q2.png",  options: [1,2,3,4,5,6], answer: "5" },
            { image: "Q3.png",  options: [1,2,3,4,5,6], answer: "6" },
            { image: "Q4.png",  options: [1,2,3,4,5,6], answer: "1" },
            { image: "Q5.png",  options: [1,2,3,4,5,6], answer: "3" },
            { image: "Q6.png",  options: [1,2,3,4,5,6], answer: "5" },
            { image: "Q7.png",  options: [1,2,3,4,5,6], answer: "4" },
            { image: "Q8.png",  options: [1,2,3,4,5,6], answer: "3" },
            { image: "Q9.png",  options: [1,2,3,4,5,6], answer: "4" },
            { image: "Q10.png", options: [1,2,3,4,5,6], answer: "6" },
            { image: "Q11.png", options: [1,2,3,4,5,6], answer: "3" },
            { image: "Q12.png", options: [1,2,3,4,5,6], answer: "1" },
            { image: "Q13.png", options: [1,2,3,4,5,6], answer: "6" },
            { image: "Q14.png", options: [1,2,3,4,5,6], answer: "2" },
            { image: "Q15.png", options: [1,2,3,4,5,6], answer: "4" },
            { image: "Q16.png", options: [1,2,3,4,5,6], answer: "6" },
        ],
        []
    );

    const logEvent = useCallback(
        async (event, details = {}) => {
            if (!participantId) return;
            try {
                await axios.post("http://127.0.0.1:8000/log-event", {participantId, event, details});
            } catch (error) {
                console.error("Failed to log event:", error);
            }
        },
        [participantId]
    );

    // Centralized action logger for backend
    const logAction = useCallback(async (event_type, task_name = null, details = {}) => {
        try {
            const payload = {
                participant_id: participantId || "",
                event_type,
                task_name,
                timestamp: new Date().toISOString(),
                details: details || {}
            };
            await axios.post("http://127.0.0.1:8000/api/v1/log/action", payload, { headers: { "Content-Type": "application/json" } });
        } catch (error) {
            console.warn("[log/action] failed:", error?.response?.data || error.message);
        }
    }, [participantId]);

    const participantSavedRef = useRef(true);

    useEffect(() => {
        participantSavedRef.current = participantSaved;
    }, [participantSaved]);

    // NEW: fetch allocation measurement status from backend so state survives reloads
    const fetchAllocationMeasurementStatus = useCallback(async () => {
        try {
            const res = await axios.get("http://127.0.0.1:8000/api/v1/orchestration/assignment/status");
            const data = res.data || {};
            // support different possible field names from backend
            const inProgress =
                typeof data.in_progress === "boolean" ? data.in_progress :
                typeof data.running === "boolean" ? data.running :
                false;
            setAllocationMeasurementState(inProgress ? "running" : "idle");
            setAllocationMeasurementError(null);
        } catch (error) {
            console.error("Failed to fetch allocation measurement status:", error);
            setAllocationMeasurementState((prev) => prev === "running" ? "running" : "idle");
            setAllocationMeasurementError(error?.message || "Status fetch failed");
        }
    }, []);

    // on mount, load current assignment measurement status
    useEffect(() => {
        fetchAllocationMeasurementStatus();
    }, [fetchAllocationMeasurementStatus]);

    // optional: poll status while running to detect backend-side stop
    useEffect(() => {
        if (allocationMeasurementState !== "running") return;
        const interval = setInterval(() => {
            fetchAllocationMeasurementStatus();
        }, 2000);
        return () => clearInterval(interval);
    }, [allocationMeasurementState, fetchAllocationMeasurementStatus]);

    // Check for allocation A confirmation status (specific to person_allocation mode)
    useEffect(() => {
        if (participantMode !== "experiment_ergo") return;
        const check = async () => {
            try {
                const res = await axios.get(
                    "http://localhost:8000/api/v1/ergonomics-assignment/status"
                );
                setAllocationAConfirmed(res.data?.confirmed || false);
            } catch (e) {
            // silencioso
            }
        };
        check();
        const interval = setInterval(check, 1000);
        return () => clearInterval(interval);
    }, [participantMode]);
    
    const startAllocationMeasurement = useCallback(async () => {
        await logAction("allocation_measurement_start", null, { source: "topbar" });
        setAllocationMeasurementError(null);
        try {
            const res = await axios.post("http://127.0.0.1:8000/api/v1/orchestration/assignment/start", {});
            console.log("[assignment/start] response:", res.data);
            // Nach Start ist die Zuweisung erlaubt, Start-Button bleibt aber noch disabled
            setAllocationMeasurementState("running");
            // refresh snapshot from backend
            fetchAllocationMeasurementStatus();
        } catch (error) {
            console.error("Failed to start allocation measurement:", error);
            setAllocationMeasurementState("error");
            setAllocationMeasurementError(error?.response?.data?.detail || error?.message || "Start failed");
        }
    }, [fetchAllocationMeasurementStatus, logAction]);

    const stopAllocationMeasurement = useCallback(async () => {
        await logAction("allocation_measurement_stop", null, { source: "auto_start" });
        setAllocationMeasurementState("stopping");
        try {
            const res = await axios.post("http://127.0.0.1:8000/api/v1/orchestration/assignment/stop", {});
            console.log("[assignment/stop] response:", res.data);
        } catch (error) {
            console.error("Failed to stop allocation measurement:", error);
            setAllocationMeasurementState("error");
            setAllocationMeasurementError(error?.response?.data?.detail || error?.message || "Stop failed");
            return;
        }
        // after stop, refresh status; backend is source of truth
        fetchAllocationMeasurementStatus();
    }, [fetchAllocationMeasurementStatus, logAction]);

    const handlePause = async () => {
        logEvent("Pause Button Pressed");
        await logAction("pause", null, { source: "topbar" });
        setIsPausing(true);
        try {
            const res = await axios.post("http://127.0.0.1:8000/api/v1/orchestration/pause");
            console.log("✅ Pause response:", res.data);
            // Nur nach erfolgreichem Request: setze paused = true (Resume aktiv)
            setRobotPaused(true);
        } catch (error) {
            console.error("❌ Pause failed:", error);
            // optional: zeige Fehler im UI
        } finally {
            setIsPausing(false);
        }
    };

    const handleResume = async () => {
        logEvent("Resume Button Pressed");
        await logAction("resume", null, { source: "topbar" });
        setIsResuming(true);
        try {
            const res = await axios.post("http://127.0.0.1:8000/api/v1/orchestration/resume");
            console.log("✅ Resume response:", res.data);
            // Nur nach erfolgreichem Request: resume -> paused = false (Pause wieder aktiv)
            setRobotPaused(false);
        } catch (error) {
            console.error("❌ Resume failed:", error);
        } finally {
            setIsResuming(false);
        }
    };

    const handleInitializeRobot = async () => {
        logEvent("Initialize Robot Button Pressed");
        await logAction("initialize_robot", null, { source: "topbar" });
        setIsInitializingRobot(true);
        setRobotMessage("Initializing robot...");
        try {
            const response = await axios.post("http://127.0.0.1:8000/api/v1/robot/initialize", {});
            console.log("✅ Initialize robot response:", response.data);
            if (response.data.status === "success") {
                setRobotMessage("✅ Robot initialized");
                setRobotInitialized(true);
                setParticipantSaved(prev => true); // forzar recheck de condiciones
                setRobotInitialized(prev => !prev ? true : true);
            } else {
                setRobotMessage(`❌ Failed to initialize robot: ${response.data.message}`);
            }
        } catch (error) {
            console.error("❌ Initialize robot failed:", error);
            setRobotMessage("❌ Failed to initialize robot - connection error");
        } finally {
            setTimeout(() => setIsInitializingRobot(false), 2000);
        }
    };

    const findTaskBlock = (taskName) => taskBlockMapping[taskName] || taskName;

    const allTasksAssigned = tasks.every((t) => ["ROBOT", "HUMAN1", "HUMAN2"].includes((t.actor || "").toUpperCase()));

    const fetchNextParticipantId = async () => {
        try {
            const res = await axios.get("http://127.0.0.1:8000/participant-count");
            return `P${res.data.count + 1}`;
        } catch {
            console.error("Failed to get participant count. Defaulting to P1");
            return "P1";
        }
    };

    // Handler für Feld-Änderungen (markieren als unsaved)
    const handleParticipantIdChange = (val) => {
        setParticipantId(val);
        setParticipantSaved(false);
    };
    const handleParticipantModeChange = async (val) => {
        setParticipantMode(val);
        setParticipantSaved(false);
    // Sincronizar con el servicio de sesión
        try {
            await axios.post("http://localhost:8000/api/v1/session/mode", { mode: val });
        } catch (e) {
            console.warn("No se pudo sincronizar el modo de sesión:", e.message);
        }
        // Resetear orquestador al cambiar de modo
        try {
            await axios.post("http://localhost:8000/api/v1/orchestration/reset-for-next-run");
        } catch (e) {
            console.warn("No se pudo resetear el orquestador:", e.message);
        }
    };

    // Explizite Save-Funktion (wird von TopBar aufgerufen)
    const saveParticipant = async () => {
        if (!participantId || !participantMode) {
            setRobotMessage("❌ Please fill Participant ID and Mode before saving.");
            return false;
        }
        await logAction("save_participant", null, { participantId, participantMode });
        setParticipantSaving(true);
        try {
            const payload = { participant_id: participantId, participant_mode: participantMode };
            const res = await axios.post("http://127.0.0.1:8000/api/v1/participant/update", payload);
            console.log("Participant save response:", res.data);
            setParticipantSaved(true);
            localStorage.setItem("participantMode", participantMode);

            // Aplicar asignación de tareas según el modo recién guardado
            try {
                await axios.post("http://localhost:8000/api/v1/orchestration/apply-mode", {
                    mode: participantMode
                });
                console.log("[MODE] Assignment applied for mode:", participantMode);
            } catch (e) {
                console.warn("[MODE] Could not apply mode assignment:", e.message);
            }

            // Resetear flag de confirmación para que no arrastre del bloque anterior
            setAllocationAConfirmed(false);

            setRobotMessage("✅ Participant saved");
            return true;
        } catch (err) {
            console.error("Failed to update participant:", err?.response?.data || err.message);
            setRobotMessage(`❌ Participant update failed: ${err?.response?.data?.message || err?.message || "error"}`);
            return false;
        } finally {
            setParticipantSaving(false);
        }
    };
    
    useEffect(() => {
        const fetchSession = async () => {
            try {
                const res = await axios.get("http://localhost:8000/api/v1/session/status");
                setSessionStatus(res.data);
            } catch (e) {
            // silencioso
            }
        };
        fetchSession();
        const interval = setInterval(fetchSession, 1000);
        return () => clearInterval(interval);
    }, []);

    // Beim Mount: aktuelle Participant-Info vom Backend holen (GET /participant/current)
    useEffect(() => {
        let mounted = true;
        const fetchCurrentParticipant = async () => {
            try {
                const res = await axios.get("http://127.0.0.1:8000/api/v1/participant/current");
                const p = res.data || {};
                // flexible Feldnamenbehandlung
                const id = p.participant_id ?? p.participantId ?? p.id ?? null;
                let mode = p.participant_mode ?? p.participantMode ?? p.mode ?? null;
                if (!mode || String(mode).trim() === "") mode = "not relevant";

                // Solo sobrescribir si no hay cambios pendientes
                if (participantSavedRef.current) {
                    if (id) setParticipantId(id);
                    setParticipantMode(mode);
                    localStorage.setItem("participantMode", mode);
                    setParticipantSaved(true);
                }
                console.log("Fetched current participant:", {id, mode});
            } catch (err) {
                if (err?.response?.status === 404) {
                    console.log("No active participant (404). Setting default mode 'not relevant'.");
                    setParticipantMode((prev) => {
                        const next = prev && prev.trim() !== "" ? prev : "not relevant";
                        localStorage.setItem("participantMode", next);
                        return next;
                    });
                } else {
                    console.warn("Failed to fetch current participant:", err?.response?.data || err.message);
                }
            } finally {
                setParticipantSaved((s) => s);
            }
        };

        fetchCurrentParticipant();

        // Polling alle 3 Sekunden
        const interval = setInterval(() => {
            if (!mounted) return;
            fetchCurrentParticipant();
        }, 8000);
        return () => {
            mounted = false;
        };
    }, []);

    const humanTasks = useMemo(() => tasks.filter((t) => (t.actor || "").toUpperCase().startsWith("HUMAN")), [tasks]);

    const currentInstruction = useMemo(() => {
        const item = pendingHuman1[0];
        if (!item) return null;
        return {
            id:                    item.task_id,
            name:                  item.task_id,
            description:           item.description,
            actor:                 "HUMAN1",
            isLast:                pendingHuman1.length <= 1,
            instruction_image:     item.instruction_image,
            instruction_image_url: item.instruction_image_url,
            piece_image:           item.piece_image,
            piece_image_url:       item.piece_image_url,
        };
    }, [pendingHuman1]);

    const activeHumanBlockedInfo = blockedInfoHuman1;

    // Ersetze den einmaligen Fetch der Tasks durch fortlaufendes Polling (1s)
    useEffect(() => {
        let mounted = true;

        const normalizeAndSetTasks = (rawList) => {
                const updatedTasks = rawList.map((t, idx) => {
                // actor aus API (falls vorhanden) normalisieren
                const apiActor = (t.actor || "").toString();
                const actorUpper = apiActor.toUpperCase();
                const isHuman = actorUpper.startsWith("HUMAN");
                const isRobot = actorUpper === "ROBOT";

                // flexible Erkennung von "fixed" Feldern aus verschiedenen Backend-Konventionen
                const fixedFlag = Boolean(
                    t.fixed_to_human ?? t.fixedToHuman ?? t.fixed_to ?? t.fixedTo ?? false
                );

                // mögliche Felder, die den festgelegten Actor enthalten könnten
                const fixedActorField =
                    t.fixed_actor ??
                    t.fixedActor ??
                    t.fixed_to_actor ??
                    t.fixedToActor ??
                    t.fixed_to ??
                    t.fixedTo ??
                    null;

                const fixedActor = fixedActorField ? String(fixedActorField).toUpperCase() : null;

                // aufgelöster Actor: erst Backend-Angabe, sonst fixedActor, sonst Fallback
                const resolvedActor = isRobot ? "ROBOT" : isHuman ? actorUpper : (fixedActor || "HUMAN1");

                // fixedToHuman ist true wenn Backend ein fixed-Flag liefert oder ein fixedActor ein Human ist
                const fixedToHuman = Boolean(
                    fixedFlag ||
                    (fixedActor && fixedActor.startsWith("HUMAN")) ||
                    (typeof t.fixed_to_human === "string" && t.fixed_to_human.toLowerCase() === "true")
                );

                return {
                    id: idx + 1,
                    name: t.task_id ?? t.name ?? `Task_${idx + 1}`,
                    description: t.description ?? "",
                    // jetzt basierend auf Backend-Feedback
                    fixedToHuman,
                    // optional: welches Ziel ist fixiert (HUMAN1/HUMAN2/ROBOT) — hilfreich zur Anzeige/Debug
                    fixedActor: fixedActor || null,
                    part: t.part,
                    sliderValue: resolvedActor.startsWith("HUMAN") ? 0 : 5,
                    dependencies: Array.isArray(t.dependencies) ? t.dependencies : [],
                    status: (t.status || "PENDING").toUpperCase(),
                    completed: (t.status || "").toUpperCase() === "COMPLETED",
                    actor: resolvedActor
                };
            });
            if (mounted) setTasks(updatedTasks);
        };

        const fetchTasksOnce = async () => {
            try {
                const res = await axios.get("http://localhost:8000/api/v1/orchestration/tasks");
                const data = res.data || {};
                const rawTasksObj = data?.tasks || {};
                const rawList = Array.isArray(rawTasksObj)
                    ? rawTasksObj
                    : Object.entries(rawTasksObj).map(([taskId, t]) => ({task_id: taskId, ...t}));
                normalizeAndSetTasks(rawList);
                console.log("[fetchTasks] Primera tarea:", rawList[0]?.task_id, "actor:", rawList[0]?.actor);
            } catch (err) {
                console.error("❌ Error fetching tasks:", err);
                if (mounted) setTasks([]);
            }
        };

        // initial load
        fetchTasksOnce();

        // polling every 1s
        const interval = setInterval(() => {
            fetchTasksOnce();
        }, 1000);

        return () => {
            mounted = false;
            clearInterval(interval);
        };
    }, []);

    const fetchExecutionState = useCallback(async () => {
        try {
            const response = await axios.get("http://127.0.0.1:8000/api/v1/orchestration/get-execution-state");
            const running = Boolean(response.data?.running);
            const paused = Boolean(response.data?.paused);
            setIsRobotRunning(running);
            setRobotPaused(paused);
            if (!running && !isAdvancingSequenceRef.current) {
                setStartPressed(false);
                setRobotStarted(false);
            }

            const tasksObj = response.data.tasks || {};
            const entries = Object.entries(tasksObj);

            const allFinishedTasks = entries
                .filter(([, t]) => (t.status || "").toUpperCase() === "COMPLETED")
                .map(([taskId]) => taskId);

            const humanFinishedTasks = entries
                .filter(([, t]) => (t.actor || "").toUpperCase().startsWith("HUMAN") && (t.status || "").toUpperCase() === "COMPLETED")
                .map(([taskId]) => taskId);

            const robotFinishedTasks = entries
                .filter(([, t]) => (t.actor || "").toUpperCase() === "ROBOT" && (t.status || "").toUpperCase() === "COMPLETED")
                .map(([taskId]) => taskId);

            setFinishedTasks({
                human_finished: humanFinishedTasks,
                robot_finished: robotFinishedTasks,
                all_finished: allFinishedTasks
            });
        } catch (error) {
            console.error("Failed to fetch execution state:", error);
        }
    }, []);

    const fetchPendingTasksForHuman = useCallback(async (humanId) => {
        try {
            const res = await axios.get(`http://localhost:8000/api/v1/orchestration/pending-tasks/${humanId}`);

            // Backend now returns: { pending: [...], blocked: {...} }
            // Keep backward compatibility: old formats (array / pending_tasks)
            const pendingRaw =
                (Array.isArray(res.data) ? res.data : null) ??
                res.data?.pending ??
                res.data?.pending_tasks ??
                [];

            const blockedRaw = !Array.isArray(res.data) ? (res.data?.blocked ?? null) : null;

            const pending = Array.isArray(pendingRaw) ? pendingRaw : [];
            const normalized = pending.map((t) => ({
                task_id: t.task_id ?? t.name ?? "",
                description: t.description ?? "",
                status: (t.status || "PENDING").toUpperCase(),
                dependencies: Array.isArray(t.dependencies) ? t.dependencies : [],
                actor: (t.actor || t.human_id || humanId).toUpperCase(),
                instruction_image: t.instruction_image ?? null,
                instruction_image_url: t.instruction_image_url ?? null,
                piece_image: t.piece_image ?? null,
                piece_image_url: t.piece_image_url ?? null
            }));

            if (humanId === "HUMAN1") {
                setPendingHuman1(normalized);
                // only show blocked reasons when there's no pending work
                setBlockedInfoHuman1(normalized.length === 0 ? blockedRaw : null);
            } 
        } catch (e) {
            console.error(`❌ Failed to fetch pending tasks for ${humanId}:`, e);
            setPendingHuman1([]);
            setBlockedInfoHuman1(null);
        }
    }, []);

    const confirmHumanTask = useCallback(
        async (taskId, humanId) => {
            try {
                await axios.post(`http://localhost:8000/api/v1/orchestration/confirm-human-task/${encodeURIComponent(taskId)}`);
                await fetchPendingTasksForHuman(humanId);
                await fetchExecutionState();
                console.log(`✅ Confirmed ${humanId} task:`, taskId);
            } catch (e) {
                console.error(`❌ Failed to confirm ${humanId} task ${taskId}:`, e);
            }
        },
        [fetchPendingTasksForHuman, fetchExecutionState]
    );

    const updateTaskActor = useCallback(async (taskId, newActor) => {
        await logAction("change_task_actor", taskId, { newActor });
        try {
            await axios.patch(
                `http://localhost:8000/api/v1/orchestration/tasks/${encodeURIComponent(taskId)}/actor`,
                {actor: newActor}
            );

            setTasks((prev) =>
                prev.map((t) =>
                    t.name === taskId
                        ? {
                            ...t,
                            actor: (newActor || "").toUpperCase(),
                            fixedToHuman: false
                        }
                        : t
                )
            );
        } catch (e) {
            console.error("❌ Fehler beim Aktualisieren des Actors:", e);
        }
    }, [logAction]);


    useEffect(() => {
        if (areAllTasksFinished) return;
        fetchExecutionState();
        fetchPendingTasksForHuman("HUMAN1");

        const interval = setInterval(() => {
            fetchExecutionState();
            fetchPendingTasksForHuman("HUMAN1");
        }, 500);

        return () => clearInterval(interval);
    }, [areAllTasksFinished, fetchExecutionState, fetchPendingTasksForHuman]);

    const questionTimeoutRef = useRef(null);
    const QUESTION_INTERVAL_MS = 90 * 1000;

    const playBeep = useCallback(() => {
        try {
            const AudioContextClass = window.AudioContext || window.webkitAudioContext;
            const audioCtx = new AudioContextClass();
            const oscillator = audioCtx.createOscillator();
            const gainNode = audioCtx.createGain();
            oscillator.type = "sine";
            oscillator.frequency.setValueAtTime(880, audioCtx.currentTime);
            gainNode.gain.setValueAtTime(0.0001, audioCtx.currentTime);
            gainNode.gain.exponentialRampToValueAtTime(0.2, audioCtx.currentTime + 0.01);
            gainNode.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.2);
            oscillator.connect(gainNode);
            gainNode.connect(audioCtx.destination);
            oscillator.start();
            oscillator.stop(audioCtx.currentTime + 0.22);
            oscillator.onended = () => {
                try {
                    audioCtx.close();
                } catch {
                }
            };
        } catch {
        }
    }, []);

    const questionQueueRef = useRef([]);

    const showQuestion = useCallback(() => {
        // Rellenar cola si está vacía
        if (questionQueueRef.current.length === 0) {
            const shuffled = [...secondaryTasks].sort(() => Math.random() - 0.5);
            questionQueueRef.current = shuffled;
        }
        const randomTask = questionQueueRef.current.shift();
        setCurrentTask(randomTask);
        setUserAnswer("");
        setShowTaskPopup(true);
        playBeep();
        logEvent("Question Popup Shown", { image: randomTask.image });
    }, [logEvent, secondaryTasks, playBeep]);

    const startQuestionTimer = useCallback(() => {
        if (questionTimeoutRef.current) clearTimeout(questionTimeoutRef.current);
        questionTimeoutRef.current = setTimeout(() => {
            showQuestion();
        }, QUESTION_INTERVAL_MS);
    }, [showQuestion]);

    const stopQuestionTimer = useCallback(() => {
        if (questionTimeoutRef.current) {
            clearTimeout(questionTimeoutRef.current);
            questionTimeoutRef.current = null;
        }
    }, []);

    useEffect(() => {
        if (areAllTasksFinished) return;
        if (humanTasks.length > 0 && currentHumanStep >= humanTasks.length) {
            setCurrentHumanStep(Math.max(0, humanTasks.length - 1));
        }
    }, [humanTasks, currentHumanStep, areAllTasksFinished]);

    useEffect(() => {
        const isQuestionMode = ["experiment_time", "experiment_ergo", "experiment_user"].includes(participantMode);
        if (isQuestionMode && robotStarted && !finished) startQuestionTimer();
        else stopQuestionTimer();
    }, [taskOrder, robotStarted, finished, startQuestionTimer, stopQuestionTimer]);

    // Robot-Polling über /get-execution-state
    useEffect(() => {
        const interval = setInterval(async () => {
            if (areAllTasksFinished) return;
            if (robotStarted && !robotFinished) {
                try {
                    const res = await axios.get("http://127.0.0.1:8000/api/v1/orchestration/get-execution-state");
                    const data = res.data || {};

                    const currentTaskFromApi = data.current_task || data.current_robot_task || null;
                    const executedTasksFromApi = Array.isArray(data.executed_tasks) ? data.executed_tasks : [];
                    const allCompletedFromApi = Boolean(data.all_completed || data.robot_all_completed);

                    setCurrentRobotTask(currentTaskFromApi);
                    setExecutedRobotTasks(executedTasksFromApi);
                    if (allCompletedFromApi) setRobotFinished(true);
                } catch (e) {
                    console.error("❌ Polling get-execution-state failed:", e);
                }
            }
        }, 2000);

        return () => clearInterval(interval);
    }, [robotStarted, robotFinished, areAllTasksFinished]);

    // Kombinierte Logik: Robot execution message + Abhängigkeitslage aus execution-state/tasks
    useEffect(() => {

        let isMounted = true;
        const interval = setInterval(async () => {
            try {

                // 2) Tasks/Execution-State laden
                let tasksData;
                try {
                    const execRes = await fetch("http://127.0.0.1:8000/api/v1/orchestration/get-execution-state");
                    const execJson = await execRes.json();
                    tasksData = execJson.tasks || {};
                } catch {
                    const tasksRes = await fetch("http://127.0.0.1:8000/api/v1/orchestration/tasks");
                    const tasksJson = await tasksRes.json();
                    const raw = tasksJson.tasks || {};
                    tasksData = Array.isArray(raw)
                        ? Object.fromEntries(raw.map((t) => [t.task_id || t.name, t]))
                        : raw;
                }

                if (!isMounted) return;

                // Aktuellen Pending-Task des aktiven Humans prüfen
                const pendingList = pendingHuman1;
                const currentPending = pendingList[0] || null;

                let allowed = true;
                let message = "";

                if (currentPending) {
                    const key = currentPending.task_id || currentPending.name;
                    const taskInfo = tasksData[key] || {};

                    const unmet = taskInfo.unmet_dependencies ?? taskInfo.unmetDependencies ?? [];
                    const depsMet =
                        typeof taskInfo.dependencies_met === "boolean"
                            ? taskInfo.dependencies_met
                            : typeof taskInfo.dependenciesMet === "boolean"
                                ? taskInfo.dependenciesMet
                                : Array.isArray(unmet)
                                    ? unmet.length === 0
                                    : true;

                    allowed = depsMet;

                    const backendMsg = taskInfo.dependency_message ?? taskInfo.dependencyMessage ?? "";
                    message =
                        backendMsg ||
                        (Array.isArray(unmet) && unmet.length > 0
                            ? `Folgende Abhängigkeiten fehlen: ${unmet.join(", ")}`
                            : "");
                }

                // UI-Zustand für Blockierung setzen
                setCurrentTaskBlocked(!allowed);
                setBlockedTaskMessage(message);

                // Robot-Display-Meldung stabil updaten
                const nextRobotMsg = !allowed
                    ? `⚠️ ${message || "Task blocked by dependencies"}`
                    : "✅ All dependencies are met";

                setRobotMessage((prev) => (prev === nextRobotMsg ? prev : nextRobotMsg));
            } catch (err) {
                console.error("Error fetching messages/state:", err);
            }
        }, 3000);

        return () => {
            isMounted = false;
            clearInterval(interval);
        };
        // WICHTIG: robotMessage nicht als Dependency aufnehmen
    }, [robotStarted, activeHuman, pendingHuman1]);

    // javascript
    useEffect(() => {
      let isMounted = true;

      const interval = setInterval(async () => {
        if (!isMounted) return;

        try {
          const robotMsgRes = await fetch("http://127.0.0.1:8000/api/v1/robot/state_detail", { cache: "no-store" });
          const nextExecMsg = robotMsgRes.ok ? await robotMsgRes.text() : "Error loading robot status";
          setRobotExecutionMessage((prev) => (prev === nextExecMsg ? prev : nextExecMsg)); // nur bei Änderung updaten
          console.log("[robot/state_detail] status:", robotMsgRes.status);
        } catch (err) {
          console.error("[robot/state_detail] fetch error:", err);
        }
      }, 3000); // regelmäßiges Polling

      return () => {
        isMounted = false;
        clearInterval(interval);
      };
    }, []);

    useEffect(() => {
        console.log("[advanceEffect] sequence:", sessionStatus?.sequence,
        "sequence_finished:", sessionStatus?.sequence_finished,
        "block_finished:", sessionStatus?.block_finished);
        if (!sessionStatus) return;
        if (!sessionStatus.block_started) return;
        if (sessionStatus.block_finished) return;
        if (!sessionStatus.sequence_finished) return;

        const restartForNewSequence = async () => {
            try {
                isAdvancingSequenceRef.current = true;
                console.log("[advanceEffect] sequence_finished detectado, reiniciando frontend...");
                setFinished(false);
                setIsRobotRunning(false);
                setRobotStarted(false);
                setRobotFinished(false);
                setExecutedRobotTasks([]);
                setCurrentRobotTask(null);
                setFinishedTasks({ human_finished: [], robot_finished: [], all_finished: [] });
                const startRes = await axios.post("http://localhost:8000/api/v1/orchestration/start");
                console.log("[advanceEffect] Start response:", startRes.data);
                setStartPressed(true);
                setIsRobotRunning(true);
                setRobotStarted(true);
            } catch (e) {
                console.error("[advanceEffect] Error:", e);
            } finally {
                isAdvancingSequenceRef.current = false;
            }
        };

        restartForNewSequence();
    }, [sessionStatus]);

    // Alte Implementierung ersetzen: setze UI‑States erst nach erfolgreichem POST
    const startRobot = async () => {
        // Validar que el Bloque A tenga asignación confirmada
        if (participantMode === "experiment_ergo" && !allocationAConfirmed) {
            alert("Please confirm the ergonomic assignment proposal before starting Block B.");
            return;
        }

        // Bloque A: generar y aplicar la propuesta automáticamente, sin intervención manual
        if (participantMode === "experiment_time" && !allocationAConfirmed) {
            try {
                const proposalRes = await axios.get(
                    `http://localhost:8000/api/v1/time-allocation/propose/${participantId}`
                );
                console.log("[DEBUG] Propuesta completa recibida:", proposalRes.data);
                const proposedTasks = (proposalRes.data?.tasks || []).map((t) => ({
                    task_id: t.task_id,
                    actor: t.proposed_actor,
                }));
                console.log("[DEBUG] proposedTasks enviados:", proposedTasks);
                const confirmRes = await axios.post("http://localhost:8000/api/v1/time-allocation/confirm", {
                    participant_id: participantId,
                    tasks: proposedTasks,
                });
                console.log("[DEBUG] Respuesta de confirm:", confirmRes.data);
                setAllocationAConfirmed(true);
                logAction("assignment_confirmed", null, { tasks: proposedTasks, source: "auto" });
            } catch (e) {
                console.error("❌ Failed to auto-apply time allocation:", e);
                setRobotMessage("❌ Failed to apply time allocation proposal automatically.");
                return;
            }
        }
        

        logEvent("Start Button Pressed");
        await logAction("start_orchestration", null, { taskOrder, initialized: robotInitialized, allocation_running_before_start: isAllocationRunning });
        // Iniciar bloque en el servicio de sesión
        try {
            await axios.post("http://localhost:8000/api/v1/session/start");
        } catch (e) {
            console.warn("No se pudo iniciar sesión:", e.message);
        }
        if (!robotInitialized) {
            setRobotMessage("❌ Please initialize the robot before starting.");
            return;
        }
        if (!isAllocationRunning && !skipAllocationModes.includes(participantMode)) {
            setRobotMessage("❌ Please press 'Start Allocation' before starting the execution.");
            return;
        }
        if (isRobotRunning || startPressed) {
            console.log("Start skipped: already running or start pressed.");
            return;
        }
        
        // Si el modo es tester, asignar todas las tareas al humano
        // Aplicar asignación automática según el modo
        const autoModes = ["robot_demo", "practice_human", "ergo_measurement", "tester"];
        if (autoModes.includes(participantMode)) {
            try {
                await axios.post("http://localhost:8000/api/v1/orchestration/apply-mode", {
                    mode: participantMode
                });
            } catch (e) {
                console.warn("Could not apply mode:", e.message);
            }
        }

        setRobotMessage("Starting orchestration...");
        try {
            const res = await axios.post("http://127.0.0.1:8000/api/v1/orchestration/start", tasks);
            // Erfolg: 2xx
            const success = res.status >= 200 && res.status < 300 && (res.data?.status === "success" || true);
            if (success) {
                // Direkt nach erfolgreichem Start: Assignment-Messung stoppen
                try {
                    await stopAllocationMeasurement();
                } catch (e) {
                    console.warn("Failed to auto-stop allocation measurement after start:", e);
                }

                setRobotFinished(false);
                questionQueueRef.current = [];
                setStartPressed(true);
                const now = Date.now();
                setStartTime(now);
                setIsRobotRunning(true);
                setRobotStarted(true);
                if (taskOrder === "Question") startQuestionTimer();
                setRobotMessage("✅ Orchestration started");
                console.log("✅ Start response:", res.data);
            } else {
                // Defensive: falls Backend 2xx zurückgibt aber semantisch fehlschlägt
                const msg = res.data?.message || `Start failed with status ${res.status}`;
                setRobotMessage(`❌ Start failed: ${msg}`);
                console.error("Start reported failure:", res.data);
            }
        } catch (err) {
            const status = err?.response?.status;

            // Robuste Extraktion der Fehlermeldung (Text oder Objekt)
            let payloadMessage = "";
            if (err?.response) {
                const data = err.response.data;
                if (typeof data === "string") {
                    payloadMessage = data;
                } else if (data && typeof data === "object") {
                    payloadMessage = data.message || JSON.stringify(data);
                } else {
                    payloadMessage = String(data);
                }
            } else {
                payloadMessage = err?.message || "Unknown error";
            }

            const userMessage = status === 400
                ? `❌ Start canceled: ${payloadMessage}`
                : `❌ Start failed - ${payloadMessage}`;

            // Setze Nachricht sichtbar im UI
            setRobotMessage(userMessage);
            // Zusätzlich dem User als Alert zeigen, falls UI-Komponente die Nachricht nicht anzeigt
            try {
                alert(userMessage);
            } catch {
                // ignore if alerts are blocked
            }

            if (status === 400) {
                console.error("❌ Start canceled (400):", payloadMessage);
            } else {
                console.error("❌ Start failed:", err);
            }
            // WICHTIG: Keine UI-Flags ändern => Zustand bleibt unverändert
        }
    };

    const handleAnswerSubmit = () => {
        const isQuestionMode = ["experiment_time", "experiment_ergo", "experiment_user"].includes(participantMode);
        if (userAnswer === currentTask.answer) {
            logEvent("Question Answered", { image: currentTask.image, answer: userAnswer });
            setShowTaskPopup(false);
            if (isQuestionMode && robotStarted) startQuestionTimer();
        } else {
           logEvent("Question Wrong Answer", { image: currentTask.image, answer: userAnswer });
            alert("❌ Incorrect! Try again.");
        }
    };

    const nextHumanTask = async () => {
        const current = pendingHuman1[0];
        if (!current || currentTaskBlocked) return;
        try {
            await fetchPendingTasksForHuman("HUMAN1");
            logEvent("Next Button Pressed", { taskId: current.task_id });
        } catch (e) {
            console.error("❌ Next failed:", e);
            return;
        }
        setCurrentTaskBlocked(false);
        setBlockedTaskMessage("");
    };

    // Berechnung, ob Reset-Button angezeigt/aktiv sein soll
    const canReset = useMemo(() => {
        return robotFinished || finished || areAllTasksFinished;
    }, [robotFinished, finished, areAllTasksFinished]);

    // Hinweis: handleResetAfterRun bleibt unverändert für expliziten Reset.
    // Alle Fetch-/Polling-Effekte (Tasks, Pending-Tasks, Execution-State, Robot-Status, Participant)
    // bleiben bestehen und laden die notwendigen Daten ohne Reset.
    const handleResetAfterRun = useCallback(async () => {
        logEvent("Reset Button Pressed");
        await logAction("reset_after_run", null, {});
        // Lokale UI-Zustände zurücksetzen
        setIsRobotRunning(false);
        setRobotStarted(false);
        setRobotFinished(false);
        setStartPressed(false);
        setExecutedRobotTasks([]);
        setCurrentRobotTask(null);
        setFinishedTasks({human_finished: [], robot_finished: [], all_finished: []});
        setCurrentTaskBlocked(false);
        setBlockedTaskMessage("");
        setShowTaskPopup(false);
        setCurrentTask(null);
        setUserAnswer("");
        setFinished(false); // Reset the finished state
        // Backend zurücksetzen
        try {
            await axios.post("http://127.0.0.1:8000/api/v1/orchestration/reset-for-next-run");
        } catch (err) {
            console.error("❌ Reset endpoint failed:", err);
        }

        // Optimistisch Tasks auf PENDING
        setTasks((prev) => prev.map((t) => ({...t, status: "PENDING", completed: false})));

        // Frische Daten laden
        await Promise.all([
            fetchExecutionState().catch(() => {}),
            fetchPendingTasksForHuman("HUMAN1").catch(() => {}),
        ]);
    }, [fetchExecutionState, fetchPendingTasksForHuman, logEvent, logAction]);

    useEffect(() => {
        if (pendingHuman1.length === 0 && areAllTasksFinished) setFinished(true);
    }, [pendingHuman1.length, areAllTasksFinished]);

    useEffect(() => {
        const last = localStorage.getItem("lastTaskOrder");
        if (last === "Question" || last === "Free") setTaskOrder(last);
        else setTaskOrder("");
    }, []);

    const restartTasks = () => {
        setCurrentHumanStep(0);
        setFinished(false);
        setIsRobotRunning(false);
        setRobotStarted(false);
        setRobotInitialized(false);
        setCurrentTaskBlocked(false);
        setBlockedTaskMessage("");
        const last = localStorage.getItem("lastTaskOrder");
        if (last === "Question" || last === "Free") setTaskOrder(last);
        else setTaskOrder("");
    };

    // Neuer Effekt: Beim Laden still prüfen/initialisieren über den initialize-Endpunkt
    useEffect(() => {
        let isMounted = true;

        const silentInitializeCheck = async () => {
            // kurz markieren, dass ein Check läuft (UI kann dies anzeigen, falls gewünscht)
            setIsInitializingRobot(true);
            try {
                // POST wie handleInitializeRobot - viele Backends sind idempotent und liefern Erfolg wenn bereits initialisiert
                const res = await axios.post("http://127.0.0.1:8000/api/v1/robot/initialize", {}, { timeout: 5000 });
                if (!isMounted) return;

                // Erfolg: 2xx -> wir betrachten den Roboter als initialisiert
                if (res.status >= 200 && res.status < 300) {
                    // Falls Backend eine explizite Struktur liefert, kann das geprüft werden:
                    // if (res.data?.status === "success" || res.data?.initialized === true) { ... }
                    setRobotInitialized(true);
                    console.log("Silent initialize check: robot considered initialized.", res.data);
                }
            } catch (err) {
                // Fehler nicht sichtbar machen — nur loggen. Zustand bleibt unverändert (robotInitialized bleibt false).
                console.warn("Silent initialize check failed or robot not initialized:", err?.response?.data || err.message);
            } finally {
                if (isMounted) setIsInitializingRobot(false);
            }
        };

        silentInitializeCheck();

        return () => {
            isMounted = false;
        };
    }, []);

    // Handler für Dateiänderungen (TopBar ruft diese)
    const handleTasksFileChange = (file) => {
        setTasksFile(file || null);
        setFileUploadMessage("");
    };
    const handleBoardsFileChange = (file) => {
        setBoardsFile(file || null);
        setFileUploadMessage("");
    };

    // Upload-Funktion: POST multipart/form-data an /upload-tasks-csv
    const uploadTasksAndBoards = async () => {
        if (!tasksFile || !boardsFile) {
            setFileUploadMessage("❌ Bitte sowohl Tasks- als auch Boards-CSV auswählen.");
            return false;
        }
        setIsUploadingFiles(true);
        setFileUploadMessage("Uploading CSV files...");
        try {
            const form = new FormData();
            // Feldnamen müssen mit Backend-Parameter-Namen übereinstimmen
            form.append("tasks_file", tasksFile);
            form.append("boards_file", boardsFile);

            // Versuche mehrere mögliche Endpoints (Fallbacks), ohne Content-Type manuell zu setzen
            const endpoints = [
                "http://127.0.0.1:8000/api/v1/orchestration/upload-tasks-csv",
                "http://127.0.0.1:8000/api/v1/upload-tasks-csv",
                "http://localhost:8000/api/v1/orchestration/upload-tasks-csv",
                "http://localhost:8000/api/v1/upload-tasks-csv"
            ];

            let res = null;
            let lastErr = null;
            for (const url of endpoints) {
                try {
                    res = await axios.post(url, form, { timeout: 120000 }); // axios setzt Content-Type + Boundary automatisch
                    // Wenn wir hier sind, war der Upload erfolgreich (2xx)
                    break;
                } catch (err) {
                    lastErr = err;
                    const status = err?.response?.status;
                    // Bei 404 -> probiere nächsten Endpoint
                    if (status === 404) {
                        console.warn(`Upload endpoint not found (404): ${url} — trying next fallback.`);
                        continue;
                    }
                    // Für andere Fehler brechen wir ab und zeigen die Fehlermeldung
                    throw err;
                }
            }

            if (!res) throw lastErr || new Error("No upload endpoint responded.");

            const taskCount = res.data?.task_count ?? "n/a";
            const boardCount = res.data?.board_count ?? "n/a";
            setFileUploadMessage(`✅ Upload erfolgreich: ${taskCount} tasks, ${boardCount} boards.`);
            // optional: trigger immediate tasks refresh (polling sollte ohnehin nach kurzer Zeit greifen)
            setTimeout(() => {
                // allow existing polling to fetch new tasks
            }, 200);
            return true;
        } catch (err) {
            const status = err?.response?.status;
            let payloadMessage = "";
            if (err?.response?.data) {
                const data = err.response.data;
                payloadMessage = typeof data === "string" ? data : data.detail || data.message || JSON.stringify(data);
            } else {
                payloadMessage = err?.message || "Unknown error";
            }
            const userMessage = status === 400 ? `❌ Upload failed: ${payloadMessage}` : `❌ Upload error: ${payloadMessage}`;
            setFileUploadMessage(userMessage);
            console.error("Upload error:", err);
            return false;
        } finally {
            setIsUploadingFiles(false);
        }
    };

    // derive whether task allocation editing is enabled
    const isAllocationRunning = allocationMeasurementState === "running";
    const manualModes = ["experiment_user", "practice_collab"];
    const allocationEditingEnabled = isAllocationRunning || manualModes.includes(participantMode);

    const bottomPanelRef = useRef(null);
    const humanToggleRef = useRef(null);
    const humanInstructionRef = useRef(null);
    const robotCommunicatorRef = useRef(null);
    const [bottomPanelHeight, setBottomPanelHeight] = useState("auto");

    useEffect(() => {
        function updateHeight() {
            const h1 = humanToggleRef.current?.offsetHeight || 0;
            const h2 = humanInstructionRef.current?.offsetHeight || 0;
            const h3 = robotCommunicatorRef.current?.offsetHeight || 0;
            const maxH = Math.max(h1, h2, h3);
            setBottomPanelHeight(maxH ? `${maxH}px` : "auto");
        }

        updateHeight();

        const ro = new ResizeObserver(() => updateHeight());
        [humanToggleRef.current, humanInstructionRef.current, robotCommunicatorRef.current]
          .forEach(el => { if (el) ro.observe(el); });

        window.addEventListener("resize", updateHeight);
        return () => {
          window.removeEventListener("resize", updateHeight);
          ro.disconnect();
        };
    }, [/* optional: add deps that change child content, z.B. activeHuman */]);

    // helper to normalize ids
    const normalizeId = (val) => (val || "").toString().trim();

    const handleSelectTask = useCallback((task) => {
        if (!task) {
            setSelectedTaskId(null);
            return;
        }
        const id = task.task_id || task.name || task.id;
        setSelectedTaskId(normalizeId(id));
    }, []);

    return (
        <div className="container">
          <div className="main-panel">
            <div className="left-panel">
              <div
                className="top-left-panel"
                style={{
                  display: "flex",
                  flexDirection: "column" // TopBar + scrollable area stacked vertically
                }}
              >
                <TopBar
                  sessionStatus={sessionStatus}
                  tasks={tasks}
                  setTasks={setTasks}
                  startRobot={startRobot}
                  robotInitialized={robotInitialized}
                  handleInitializeRobot={handleInitializeRobot}
                  handlePause={handlePause}
                  handleResume={handleResume}
                  robotPaused={robotPaused}
                  robotFinished={robotFinished}
                  startPressed={startPressed}
                  // removed: saveEnabled, handleSaveToggle
                  taskOrder={taskOrder}
                  setTaskOrder={setTaskOrder}
                  allTasksAssigned={allTasksAssigned}
                  participantId={participantId}
                  participantMode={participantMode}
                  onParticipantIdChange={handleParticipantIdChange}
                  onParticipantModeChange={handleParticipantModeChange}
                  saveParticipant={saveParticipant}
                  participantSaved={participantSaved}
                  participantSaving={participantSaving}
                  resetEnabled={canReset}
                  handleResetAfterRun={handleResetAfterRun}
                  isInitializingRobot={isInitializingRobot}
                  isPausing={isPausing}
                  isResuming={isResuming}
                  // NEW: file upload props
                  tasksFile={tasksFile}
                  boardsFile={boardsFile}
                  onTasksFileChange={handleTasksFileChange}
                  onBoardsFileChange={handleBoardsFileChange}
                  uploadFiles={uploadTasksAndBoards}
                  isUploadingFiles={isUploadingFiles}
                  fileUploadMessage={fileUploadMessage}
                  // NEU: laufender Status an TopBar
                  isRobotRunning={isRobotRunning}
                  // NEW: allocation measurement props
                  allocationMeasurementState={allocationMeasurementState}
                  onStartAllocationMeasurement={startAllocationMeasurement}
                  onStopAllocationMeasurement={stopAllocationMeasurement}
                  // pass logger so TopBar can log
                  onLogAction={logAction}
                  finished={areAllTasksFinished}
                  allocationAConfirmed={allocationAConfirmed}
                />

                {/* MAIN AREA: dos columnas — izquierda (instrucciones + robot), derecha (ergonomía, más larga) */}
                <div style={{ display: "flex", flexDirection: "row", flex: 1, overflow: "hidden", gap: "0.6vw" }}>

                 {/* Columna izquierda: HumanInstruction arriba, RobotCommunicator abajo (más corto) */}
                    <div style={{ display: "flex", flexDirection: "column", flex: 1, minWidth: 0, overflow: "hidden", gap: "0.6vw" }}>
                        <div ref={humanInstructionRef} className="instruction-content" style={{ minHeight: 0, flexShrink: 0 }}>
                           {participantMode === "experiment_ergo" && !startPressed && (
                                <div style={{ marginBottom: "0.5vw" }}>
                                    <AssignmentProposalPanel
                                        participantId={participantId}
                                        participantMode={participantMode}
                                        onConfirmed={(tasks) => {
                                            setAllocationAConfirmed(true);
                                            console.log("✅ Asignación confirmada:", tasks);
                                            logAction("assignment_confirmed", null, { tasks });
                                        }}
                                    />
                                </div>
                            )}
                            <HumanInstruction
                                currentInstruction={currentInstruction}
                                nextHumanTask={nextHumanTask}
                                blocked={currentTaskBlocked}
                                blockedMessage={blockedTaskMessage}
                                blockedInfo={activeHumanBlockedInfo}
                                finished={finished}
                                startPressed={startPressed}
                                robotInitialized={robotInitialized}
                                onLogAction={logAction}
                                onTaskStarted={(taskId) => {
                                    setErgoTaskActive(true);
                                    setErgoTaskId(taskId);
                                }}
                                onTaskFinished={(taskId, summary) => {
                                 setErgoTaskActive(false);
                                 setErgoTaskId(null);
                                 console.log("📊 Ergonomic summary received in App:", summary);
                             }}
                        />
                    </div>

                        <div style={{ overflow: "auto", flex: "0 0 auto", maxHeight: "12vh" }} ref={robotCommunicatorRef}>
                         <RobotCommunicator
                               message={robotMessage}
                               robotExecutionMessage={robotExecutionMessage}
                               robotPaused={robotPaused}
                               handlePause={handlePause}
                               handleResume={handleResume}
                               isRobotRunning={isRobotRunning}
                               isPausing={isPausing}
                               isResuming={isResuming}
                          />
                        </div>
                    </div>

                 {/* Columna derecha: ErgonomicsPanel, ocupa toda la altura disponible */}
                    <div style={{ flex: "0 0 18vw", overflow: "auto" }}>
                       <ErgonomicsPanel
                           taskActive={ergoTaskActive}
                           taskId={ergoTaskId}
                            participantId={participantId}
                    />
                    </div>
                </div>
             </div>
            </div>

            <div className="right-panel" style={{ display: "flex", flexDirection: "column", gap: "0.5vw", overflow: "hidden" }}>
                <div style={{ flex: 1, minHeight: 0, overflowY: "auto" }}>
                    <TaskSequenceView
                        tasks={tasks}
                        editable={!isRobotRunning
                            && allocationEditingEnabled
                            && participantMode !== "static"
                            && participantMode !== "training-human"
                            && participantMode !== "training-robot"}
                        onActorChange={updateTaskActor}
                        onLogAction={logAction}
                        selectedTaskId={selectedTaskId}
                        onSelectTask={handleSelectTask}
                    />
                </div>
            </div>

            {showTaskPopup && currentTask && (
                <>
                    <div className="question-popup-overlay"></div>
                    <div className="question-popup">
                        <div className="question-title">Which comes next in the sequence?</div>

                        {/* Imagen del patrón */}
                        <div style={{ display: "flex", justifyContent: "center", margin: "0.8vw 0" }}>
                            <img
                                src={`http://localhost:8000/static/questions/${currentTask.image}`}
                                alt="Patrón de razonamiento abstracto"
                                style={{
                                    maxWidth: "100%",
                                    maxHeight: "30vh",
                                    borderRadius: "0.4vw",
                                    border: "1px solid #ddd",
                                }}
                            />
                        </div>

                        {/* Desplegable de opciones */}
                        <div style={{ margin: "0.6vw 0", textAlign: "center" }}>
                          <label style={{ fontWeight: "bold", marginRight: "0.5vw" }}>
                            Select your answer:
                          </label>
                          <select
                            value={userAnswer}
                            onChange={(e) => setUserAnswer(e.target.value)}
                            style={{
                                padding: "0.4vw 0.8vw",
                                fontSize: "1vw",
                                borderRadius: "0.3vw",
                                border: "1px solid #ccc",
                                cursor: "pointer",
                            }}
                         >
                            <option value="">-- select --</option>
                            {currentTask.options.map((opt) => (
                              <option key={opt} value={String(opt)}>
                               {opt}
                              </option>
                            ))}
                        </select>
                    </div>

                    <div className="question-actions">
                      <button
                        onClick={handleAnswerSubmit}
                        disabled={!userAnswer}
                        style={{
                          backgroundColor: userAnswer ? "#007bff" : "gray",
                          color: "white",
                          border: "none",
                          padding: "0.4vw 0.8vw",
                          borderRadius: "0.3vw",
                          cursor: userAnswer ? "pointer" : "not-allowed",
                          fontWeight: "bold",
                        }}
                      >
                        Confirm
                      </button>
                    </div>
                  </div>
                </>
            )}

          </div>
        </div>
    );
}

export default App;

