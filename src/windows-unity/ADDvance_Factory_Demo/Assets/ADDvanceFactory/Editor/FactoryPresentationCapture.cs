using System.IO;
using UnityEditor;
using UnityEngine;

namespace ADDvance.Editor
{
    public static class FactoryPresentationCapture
    {
        static int view;
        static double next;
        static FactoryDemo demo;
        static bool captured;
        [MenuItem("Tools/ADDvance/Capture Seven Presentation Views")]
        public static void Capture()
        {
            if(!EditorApplication.isPlaying){Debug.LogWarning("Enter Play mode first.");return;}
            demo=Object.FindFirstObjectByType<FactoryDemo>();
            if(!demo)return;
            demo.ResetLine();demo.StartLine();
            for(int i=0;i<10000&&!(demo.Flow.Occupant(true)!=null&&demo.Flow.Units.Count>=6);i++)demo.AdvanceSimulation(.05f);
            demo.PauseLine();view=0;captured=false;demo.SetView(0);
            Directory.CreateDirectory("PresentationCaptures");
            EditorApplication.update-=Tick;EditorApplication.update+=Tick;
            next=EditorApplication.timeSinceStartup+3;
        }
        static void Tick()
        {
            if(!EditorApplication.isPlaying||!demo){EditorApplication.update-=Tick;return;}
            if(EditorApplication.timeSinceStartup<next)return;
            if(!captured)
            {
                string[] names={"01-factory","02-top","03-edge","04-vlm","05-sorting","06-warehouse","07-tour"};
                ScreenCapture.CaptureScreenshot(Path.GetFullPath("PresentationCaptures/"+names[view]+".png"),2);
                captured=true;next=EditorApplication.timeSinceStartup+1;
            }
            else
            {
                view++;
                if(view<7){demo.SetView(view);captured=false;next=EditorApplication.timeSinceStartup+3;return;}
                EditorApplication.update-=Tick;demo.SetView(0);demo.ResetLine();
                Debug.Log("ADDvance screenshots saved to PresentationCaptures. Simulation reset.");
                return;
            }
        }
    }
}
