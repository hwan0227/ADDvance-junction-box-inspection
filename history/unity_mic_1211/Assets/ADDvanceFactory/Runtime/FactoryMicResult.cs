using System;
using System.IO;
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

        MicInspectionResult micResult;
        bool showMicResult;
        float nextMicRead;
        string micResultStatus = "WAITING FOR RESULT.JSON";

        string MicResultPath => Path.Combine(
            Path.GetDirectoryName(Application.dataPath), "Integration", "Inbox", "result.json");

        void ReadMicResult()
        {
            nextMicRead = Time.unscaledTime + 1f;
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
            Label(1270, 126, 299, "MIC INSPECTION RESULT", body);
            Label(1270, 159, 298, micResultStatus, small);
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

            Label(1270, 585, 296, "Integration / Inbox / result.json", small);
            Label(1270, 615, 296, "File may be from a previous inspection.", small);
            Label(1270, 645, 296, "The START button controls simulation.", small);
            if (GUI.Button(new Rect(1268, 724, 302, 36), "RELOAD MIC RESULT", button)) ReadMicResult();
        }
    }
}
