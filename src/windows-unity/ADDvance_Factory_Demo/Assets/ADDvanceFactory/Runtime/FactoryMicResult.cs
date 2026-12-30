using System;
using System.IO;
using Diagnostics = System.Diagnostics;
using UnityEngine;

namespace ADDvance
{
    public sealed partial class FactoryDemo
    {
        [Serializable]
        sealed class MicInspectionResult
        {
            public string inspection_id;
            public string result;
            public string product_code;
            public int[] failed_slots;
        }

        [Serializable]
        sealed class LiveInspectionStatus
        {
            public string stage;
            public string message;
            public string inspection_id;
            public string sort_command;

            public bool Finished => stage == "DONE" || stage == "HOLD" || stage == "ERROR";
        }

        MicInspectionResult micResult;
        LiveInspectionStatus liveStatus;
        Diagnostics.Process liveProcess;
        bool showMicResult, liveMode;
        float nextMicRead, nextLiveRead;
        string liveStatusPath;
        string micResultStatus = "WAITING FOR RESULT.JSON";

        bool LiveModeAvailable => Application.platform == RuntimePlatform.WindowsEditor ||
            Application.platform == RuntimePlatform.WindowsPlayer;
        string IntegrationPath => Path.Combine(Path.GetDirectoryName(Application.dataPath), "Integration");
        string MicResultPath => Path.Combine(IntegrationPath, "Inbox", "result.json");

        void ToggleLiveMode()
        {
            if (liveProcess != null) return;
            liveMode = !liveMode;
            if (liveMode)
            {
                PauseLine();
                if (vehicleFit) vehicleFit.ResetRoute();
                liveStatus = null;
                showMicResult = true;
                expandFeed = false;
            }
            ReadMicResult();
        }

        void StartLiveInspection()
        {
            if (liveProcess != null || !LiveModeAvailable) return;
            showMicResult = true;
            expandFeed = false;
            micResult = null;
            liveStatus = new LiveInspectionStatus { stage = "STARTING", message = "Starting Windows controller" };
            string runId = Guid.NewGuid().ToString("N");
            liveStatusPath = Path.Combine(IntegrationPath, "Inbox", $"live-{runId}.json");
            try
            {
                string launcher = Path.Combine(IntegrationPath, "Start-Live-Inspection.cmd");
                if (!File.Exists(launcher)) throw new FileNotFoundException("Live inspection launcher is missing.");
                liveProcess = Diagnostics.Process.Start(new Diagnostics.ProcessStartInfo
                {
                    FileName = Environment.GetEnvironmentVariable("ComSpec") ?? "cmd.exe",
                    Arguments = $"/d /c Start-Live-Inspection.cmd {runId}",
                    WorkingDirectory = IntegrationPath,
                    UseShellExecute = true,
                    WindowStyle = Diagnostics.ProcessWindowStyle.Normal
                });
                if (liveProcess == null) throw new InvalidOperationException("Could not start Windows controller.");
                nextLiveRead = 0;
            }
            catch (Exception error)
            {
                FailLiveInspection(error.Message);
            }
        }

        void UpdateLiveInspection()
        {
            if (liveProcess == null || Time.unscaledTime < nextLiveRead) return;
            nextLiveRead = Time.unscaledTime + .25f;
            try
            {
                if (File.Exists(liveStatusPath))
                {
                    var reported = JsonUtility.FromJson<LiveInspectionStatus>(File.ReadAllText(liveStatusPath));
                    if (reported != null && !string.IsNullOrEmpty(reported.stage)) liveStatus = reported;
                }
            }
            catch (Exception error) when (error is IOException || error is UnauthorizedAccessException || error is ArgumentException)
            {
                // Retry at the next poll if the controller is publishing a new snapshot.
                return;
            }
            ReadMicResult();
            if (!liveProcess.HasExited) return;
            if (liveStatus == null || !liveStatus.Finished)
            {
                FailLiveInspection("Controller stopped. Check Python and product position.");
                return;
            }
            ReleaseLiveInspection();
        }

        void FailLiveInspection(string message)
        {
            string inspectionId = liveStatus?.inspection_id;
            liveStatus = new LiveInspectionStatus { stage = "ERROR", message = message, inspection_id = inspectionId };
            Debug.LogError("[ADDvance Live] " + message);
            ReleaseLiveInspection();
        }

        void ReleaseLiveInspection()
        {
            liveProcess?.Dispose();
            liveProcess = null;
        }

        void ReadMicResult()
        {
            nextMicRead = Time.unscaledTime + 1f;
            if (liveMode && string.IsNullOrEmpty(liveStatus?.inspection_id))
            {
                micResult = null;
                return;
            }
            try
            {
                if (!File.Exists(MicResultPath))
                {
                    micResult = null;
                    micResultStatus = "WAITING FOR RESULT.JSON";
                    return;
                }

                var sample = JsonUtility.FromJson<MicInspectionResult>(File.ReadAllText(MicResultPath));
                if (sample == null || string.IsNullOrWhiteSpace(sample.inspection_id) ||
                    (sample.result != "PASS" && sample.result != "FAIL" && sample.result != "REVIEW"))
                {
                    micResult = null;
                    micResultStatus = "MISSING ID OR INVALID RESULT FIELD";
                    return;
                }

                if (liveMode && sample.inspection_id != liveStatus.inspection_id)
                {
                    micResult = null;
                    return;
                }
                micResult = sample;
                micResultStatus = "MIC FILE / READ ONLY";
            }
            catch (Exception error) when (error is IOException || error is UnauthorizedAccessException || error is ArgumentException)
            {
                micResult = null;
                micResultStatus = "CANNOT READ RESULT.JSON";
            }
        }

        void DrawMicResultPanel(Color border)
        {
            Label(1270, 126, 299, liveMode ? "LIVE MIC INSPECTION" : "MIC INSPECTION RESULT", body);
            Label(1270, 159, 298, liveMode ? liveStatus?.stage ?? "READY" : micResultStatus, small);
            Panel(new Rect(1268, 195, 302, 1), border);

            if (micResult != null)
            {
                Color status = micResult.result == "PASS" ? green :
                    micResult.result == "FAIL" ? new Color(.98f,.34f,.4f) : amber;
                Panel(new Rect(1270, 216, 4, 36), status);
                Label(1282, 214, 277, micResult.result, number);
                Label(1270, 273, 296, "INSPECTION ID", small);
                Label(1270, 296, 296, micResult.inspection_id, body);
                Label(1270, 351, 296, "PRODUCT CODE", small);
                Label(1270, 374, 296, micResult.product_code ?? "-", body);
                Label(1270, 429, 296, "FAILED / HELD SLOTS", small);
                string slots = micResult.failed_slots == null ? "Not reported" :
                    micResult.failed_slots.Length == 0 ? "None" : string.Join(", ", micResult.failed_slots);
                Label(1270, 454, 296, slots, body);
            }

            if (liveMode)
            {
                GUIStyle details = new GUIStyle(small) { wordWrap = true };
                GUI.Label(new Rect(1270, 555, 296, 65), liveStatus?.message ?? "Place one product at the start.", details);
                if (liveStatus?.sort_command != null)
                    Label(1270, 625, 296, "ESP SORT: " + liveStatus.sort_command, small);
                if (liveProcess != null)
                    Label(1270, 655, 296, "Check CMD for SSH or sudo prompts.", small);
            }
            else
            {
                Label(1270, 585, 296, "Integration / Inbox / result.json", small);
                Label(1270, 615, 296, "File may be from a previous inspection.", small);
                if (GUI.Button(new Rect(1268, 724, 302, 36), "RELOAD MIC RESULT", button)) ReadMicResult();
            }
        }
    }
}
