using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Networking;

public sealed class ADDvanceResultViewer : MonoBehaviour
{
    [Serializable]
    private sealed class InspectionResult
    {
        public string inspection_id;
        public string result;
        public string product_code;
        public int[] failed_slots;
    }

    [SerializeField] private string resultUrl = "http://127.0.0.1:18765/result.json";
    [SerializeField, Min(0.25f)] private float pollIntervalSeconds = 1f;

    private InspectionResult latest;
    private string status = "Waiting for MIC";
    private Coroutine poll;

    private void OnEnable()
    {
        poll = StartCoroutine(PollResults());
    }

    private void OnDisable()
    {
        if (poll != null)
        {
            StopCoroutine(poll);
            poll = null;
        }
    }

    private IEnumerator PollResults()
    {
        while (true)
        {
            using (UnityWebRequest request = UnityWebRequest.Get(resultUrl))
            {
                request.timeout = 3;
                UnityWebRequestAsyncOperation operation = null;
                try
                {
                    operation = request.SendWebRequest();
                }
                catch (InvalidOperationException error)
                {
                    status = error.Message;
                }

                if (operation == null)
                {
                    yield break;
                }
                yield return operation;

                if (request.result == UnityWebRequest.Result.Success)
                {
                    ReadResult(request.downloadHandler.text);
                }
                else
                {
                    status = request.responseCode == 404
                        ? "Waiting for camera_pair/result.json"
                        : "MIC request failed: " + request.error;
                }
            }
            yield return new WaitForSecondsRealtime(pollIntervalSeconds);
        }
    }

    private void ReadResult(string json)
    {
        InspectionResult result;
        try
        {
            result = JsonUtility.FromJson<InspectionResult>(json);
        }
        catch (ArgumentException)
        {
            status = "Waiting for a complete inspection result";
            return;
        }

        if (result == null || string.IsNullOrWhiteSpace(result.inspection_id) ||
            string.IsNullOrWhiteSpace(result.result))
        {
            status = "Missing inspection_id or result";
            return;
        }

        if (latest == null || latest.inspection_id != result.inspection_id)
        {
            Debug.Log($"[ADDvance] {result.inspection_id} {result.result} {result.product_code}");
        }
        latest = result;
        status = "Connected to MIC";
    }

    private void OnGUI()
    {
        GUILayout.BeginArea(new Rect(12, 12, Mathf.Max(100f, Mathf.Min(460f, Screen.width - 24f)), 155));
        GUILayout.BeginVertical(GUI.skin.box);
        GUILayout.Label(status);
        if (latest != null)
        {
            GUILayout.Label("Last inspection: " + latest.inspection_id);
            GUILayout.Label("Result: " + latest.result);
            if (!string.IsNullOrWhiteSpace(latest.product_code))
            {
                GUILayout.Label("Product code: " + latest.product_code);
            }
            string slots = latest.failed_slots == null || latest.failed_slots.Length == 0
                ? "None"
                : string.Join(", ", latest.failed_slots);
            GUILayout.Label("Failed slots: " + slots);
        }
        GUILayout.EndVertical();
        GUILayout.EndArea();
    }
}
