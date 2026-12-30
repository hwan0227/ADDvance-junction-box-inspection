using System;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace ADDvance.Editor
{
    // Command-line entry point; exercises the real saved scene across a Play-mode domain reload.
    [InitializeOnLoad]
    public static class FactoryPresentationValidation
    {
        const string Key="ADDvance.PresentationValidation";
        static double deadline;
        static FactoryPresentationValidation() {EditorApplication.update+=Tick;deadline=EditorApplication.timeSinceStartup+180;}
        [MenuItem("Tools/ADDvance/Rebuild and Run Full Validation")]
        public static void Run()
        {
            try
            {
                FactoryDemoBuilder.Build();
                ValidateScene();
                SessionState.SetInt(Key,1);
                EditorApplication.EnterPlaymode();
            }
            catch(Exception e) {Fail(e);}
        }
        [MenuItem("Tools/ADDvance/Validate Presentation Scene")]
        public static void ValidateScene()
        {
            var demo=UnityEngine.Object.FindFirstObjectByType<FactoryDemo>();
            Need(demo!=null,"FactoryDemo exists");
            Need(demo.transform.localScale==Vector3.one,"Functional root is unscaled");
            Need(demo.productTemplate&&demo.scanBar&&demo.pusher&&demo.resultLamp,"All simulation references retained");
            Need(demo.beltMarkers.Length==49,"Original belt marker path retained");
            Need(demo.pusher.localPosition==new Vector3(4.1f,1.48f,-1.18f),"Pusher origin retained");
            Need(demo.productTemplate.Find("Fuse_5")!=null,"Visible missing-fuse sample retained");
            Need(GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset,"URP active");
            Need(demo.presentationCamera.GetUniversalAdditionalCameraData().renderPostProcessing,"Presentation post processing enabled");
            Need(demo.GetComponentsInChildren<Collider>(true).Length==0,"Decorations cannot introduce physics collisions");
            int missing=0;
            foreach(var t in demo.GetComponentsInChildren<Transform>(true))missing+=GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(t.gameObject);
            Need(missing==0,"No missing scripts");
            Debug.Log("ADDvance PRESENTATION STRUCTURE PASSED");
        }
        static void Tick()
        {
            int step=SessionState.GetInt(Key,0);
            if(step==0)return;
            if(EditorApplication.timeSinceStartup>deadline){Fail(new Exception("Play validation timed out"));return;}
            if(step==1&&EditorApplication.isPlaying&&!EditorApplication.isCompiling)
            {
                try
                {
                    var d=UnityEngine.Object.FindFirstObjectByType<FactoryDemo>();
                    if(!d)return;
                    FactoryDemoBuilder.Verify();
                    ValidateScene();
                    for(int i=0;i<3;i++)d.SetView(i);
                    d.SetView(0);
                    File.WriteAllText("Assets/ADDvanceFactory/PresentationValidation.txt",
                        "PASS\nUnity "+Application.unityVersion+"\n"+DateTime.UtcNow.ToString("O")+
                        "\nReal Play mode: 10-sample VLM on/off routing, Pause, Reset.\nSaved-scene references, original coordinates, 49 belt markers, URP post-processing, missing scripts, decorative colliders checked.\nCamera selection APIs exercised; smoothness and UI require visual inspection.\n");
                    SessionState.SetInt(Key,2);EditorApplication.ExitPlaymode();
                }
                catch(Exception e){Fail(e);}
            }
            else if(step==2&&!EditorApplication.isPlayingOrWillChangePlaymode)
            {
                SessionState.SetInt(Key,0);AssetDatabase.Refresh();AssetDatabase.SaveAssets();
                Debug.Log("ADDvance PRESENTATION VALIDATION PASSED");
                if(Application.isBatchMode)EditorApplication.Exit(0);
            }
        }
        static void Need(bool value,string message){if(!value)throw new Exception(message);}
        static void Fail(Exception e)
        {
            SessionState.SetInt(Key,0);Debug.LogException(e);
            if(Application.isBatchMode)EditorApplication.Exit(1);
        }
    }
}
