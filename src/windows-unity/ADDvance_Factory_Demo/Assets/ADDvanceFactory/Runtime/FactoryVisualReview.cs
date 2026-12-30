using System;
using System.Collections;
using System.IO;
using UnityEngine;

namespace ADDvance
{
    // Separate from the frame benchmark: these are visual-review stills in High.
    public sealed class FactoryVisualReview : MonoBehaviour
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Initialize()
        {
            if(!Application.isEditor&&Array.IndexOf(Environment.GetCommandLineArgs(),"-addvance-visual-review")>=0)
                new GameObject("Opt-in visual review").AddComponent<FactoryVisualReview>();
        }
        IEnumerator Start()
        {
            Application.runInBackground=true;
            yield return null;
            string output=Path.GetFullPath(Path.Combine(Application.dataPath,"../VisualReview"));Directory.CreateDirectory(output);
            var demo=UnityEngine.Object.FindFirstObjectByType<FactoryDemo>();
            if(!demo){Application.Quit(1);yield break;}
            string result;
            try { result=FactoryFlowVerification.Run(); }
            catch(Exception e){File.WriteAllText(Path.Combine(output,"review.txt"),e.ToString());Application.Quit(1);yield break;}
            demo.ResetLine();demo.SetQuality(false);demo.UseVlm=true;demo.StartLine();
            for(int i=0;i<10000&&!(demo.Flow.Occupant(true)!=null&&demo.Flow.Units.Count>=6);i++)demo.AdvanceSimulation(.05f);
            demo.AdvanceSimulation(.3f);demo.PauseLine();
            string[] names={"overview","top","edge","vlm","sorting","warehouse"};
            for(int i=0;i<names.Length;i++)
            {
                demo.SetView(i);yield return new WaitForSecondsRealtime(3);
                ScreenCapture.CaptureScreenshot(Path.Combine(output,(i+1)+"-"+names[i]+".png"));
                yield return new WaitForSecondsRealtime(1);
            }
            File.WriteAllText(Path.Combine(output,"review.txt"),result+"\nUnity "+Application.unityVersion+"\nGPU "+SystemInfo.graphicsDeviceName+"\n"+Screen.width+" x "+Screen.height+" / HIGH / 1.15 render scale\nSix rendered stills; not an FPS benchmark.\n"+DateTime.UtcNow.ToString("O"));
            Debug.Log("ADDvance VISUAL REVIEW CAPTURE COMPLETE");Application.Quit(0);
        }
    }
}
