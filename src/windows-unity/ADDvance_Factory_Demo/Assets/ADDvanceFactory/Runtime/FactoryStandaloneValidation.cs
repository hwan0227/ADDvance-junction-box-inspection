using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Profiling;

namespace ADDvance
{
    // Opt-in test harness. Normal presentation launches do not create this component.
    public sealed class FactoryStandaloneValidation : MonoBehaviour
    {
        [Serializable] public class ViewResult
        {
            public string view;
            public int frames;
            public float seconds, averageFps, p95FrameMs, p99FrameMs;
            public long peakUnityAllocatedBytes;
        }
        [Serializable] public class Report
        {
            public string status="RUNNING", utc, unity, cpu, gpu, operatingSystem;
            public int width,height,systemMemoryMB;
            public string measurement="Rendered Windows player, VSync off, uncapped. CPU-observed frame interval; Unity allocation excludes driver and OS memory. Not a GPU profiler or long-duration soak.";
            public bool vlmOn,vlmOff,pauseReset;
            public List<ViewResult> views=new List<ViewResult>();
            public List<string> errors=new List<string>();
        }
        Report report=new Report();
        string output;
        FactoryDemo demo;
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Initialize()
        {
            if(Application.isEditor||Array.IndexOf(Environment.GetCommandLineArgs(),"-addvance-benchmark")<0)return;
            new GameObject("Opt-in standalone verification").AddComponent<FactoryStandaloneValidation>();
        }
        void OnEnable(){Application.logMessageReceived+=Log;}
        void OnDisable(){Application.logMessageReceived-=Log;}
        void Log(string message,string trace,LogType type)
        {
            if(type==LogType.Error||type==LogType.Exception||type==LogType.Assert)report.errors.Add(message);
        }
        IEnumerator Start()
        {
            output=Path.GetFullPath(Path.Combine(Application.dataPath,"../Validation"));
            Directory.CreateDirectory(output);
            QualitySettings.vSyncCount=0;Application.targetFrameRate=-1;Application.runInBackground=true;
            report.utc=DateTime.UtcNow.ToString("O");report.unity=Application.unityVersion;
            report.cpu=SystemInfo.processorType;report.gpu=SystemInfo.graphicsDeviceName;
            report.operatingSystem=SystemInfo.operatingSystem;report.systemMemoryMB=SystemInfo.systemMemorySize;
            yield return null;
            report.width=Screen.width;report.height=Screen.height;
            demo=UnityEngine.Object.FindFirstObjectByType<FactoryDemo>();
            if(!demo){report.errors.Add("FactoryDemo missing");Finish();yield break;}
            try { FactoryFlowVerification.Run(); } catch(Exception e) { report.errors.Add(e.ToString()); }
            Save();
            yield return Verify(true);
            yield return Verify(false);
            demo.ResetLine();demo.UseVlm=true;demo.StartLine();
            string[] names={"factory","top","edge","vlm","sorting","warehouse","tour"};
            for(int v=0;v<7;v++)
            {
                demo.SetView(v);
                yield return new WaitForSecondsRealtime(3);
                var intervals=new List<float>();
                var r=new ViewResult{view=names[v]};
                float begin=Time.realtimeSinceStartup;
                while(Time.realtimeSinceStartup-begin<12)
                {
                    yield return null;
                    intervals.Add(Time.unscaledDeltaTime*1000);
                    r.peakUnityAllocatedBytes=Math.Max(r.peakUnityAllocatedBytes,Profiler.GetTotalAllocatedMemoryLong());
                }
                r.seconds=Time.realtimeSinceStartup-begin;r.frames=intervals.Count;r.averageFps=r.frames/r.seconds;
                intervals.Sort();
                if(intervals.Count>0)
                {
                    r.p95FrameMs=intervals[Mathf.Clamp(Mathf.CeilToInt(intervals.Count*.95f)-1,0,intervals.Count-1)];
                    r.p99FrameMs=intervals[Mathf.Clamp(Mathf.CeilToInt(intervals.Count*.99f)-1,0,intervals.Count-1)];
                }
                report.views.Add(r);Save();
                ScreenCapture.CaptureScreenshot(Path.Combine(output,(v+1)+"-"+names[v]+".png"));
                yield return new WaitForSecondsRealtime(.5f);
            }
            demo.ResetLine();Finish();
        }
        IEnumerator Verify(bool vlm)
        {
            demo.ResetLine();demo.UseVlm=vlm;demo.Flow.FeedLimit=10;demo.StartLine();
            for(int i=0;i<20000&&demo.SortedPass+demo.SortedFail<10;i++)
            {
                demo.AdvanceSimulation(.05f);
                if(i%100==0){demo.PauseLine();yield return null;demo.StartLine();}
            }
            bool okay=demo.Inspected==10&&demo.SortedPass==(vlm?7:6)&&demo.SortedFail==(vlm?3:4)&&demo.Rechecked==(vlm?2:0);
            if(vlm)okay&=demo.Rescued==1&&demo.Failed==3;
            if(vlm)report.vlmOn=okay;else report.vlmOff=okay;
            if(!okay)report.errors.Add("Standalone routing failed, VLM="+vlm);
            demo.PauseLine();float clock=demo.Clock;demo.AdvanceSimulation(3);bool paused=demo.Clock==clock;
            demo.ResetLine();bool reset=demo.Inspected==0&&demo.Sequence==0&&!demo.Running;
            report.pauseReset=paused&&reset&&(vlm||report.pauseReset);
            if(!paused||!reset)report.errors.Add("Pause/reset failed");
            Save();yield return null;
        }
        void Save(){File.WriteAllText(Path.Combine(output,"standalone-validation.json"),JsonUtility.ToJson(report,true));}
        void Finish()
        {
            report.status=report.errors.Count==0&&report.vlmOn&&report.vlmOff&&report.pauseReset&&report.views.Count==7?"PASS":"FAIL";
            Save();Debug.Log("ADDvance STANDALONE VALIDATION "+report.status);Application.Quit(report.status=="PASS"?0:1);
        }
    }
}
