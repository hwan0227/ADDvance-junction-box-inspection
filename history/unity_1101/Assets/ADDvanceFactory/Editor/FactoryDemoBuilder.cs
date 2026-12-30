using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace ADDvance.Editor
{
    public static class FactoryDemoBuilder
    {
        const string Folder="Assets/ADDvanceFactory";
        public const string ScenePath=Folder+"/Scenes/ADDvance_Factory_Demo.unity";
        [MenuItem("Tools/ADDvance/Build Factory Demo")]
        public static void Build()
        {
            if(EditorApplication.isPlayingOrWillChangePlaymode) {Debug.LogWarning("Stop Play mode before building the factory.");return;}
            if(!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())return;
            Directory.CreateDirectory(Folder+"/Scenes");Directory.CreateDirectory(Folder+"/Generated");
            AssetDatabase.Refresh();
            var pipeline=GraphicsSettings.currentRenderPipeline;
            Debug.Log("ADDvance pipeline: "+(pipeline?pipeline.name+" / "+pipeline.GetType().Name:"Built-in"));
            var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
            var demo=FactoryGeometry.Build();
            for(int i=0;i<FactoryGeometry.Materials.Count;i++)
                Persist(FactoryGeometry.Materials[i],Folder+"/Generated/Material_"+i.ToString("D2")+".mat");
            for(int i=0;i<FactoryGeometry.Meshes.Count;i++)
                Persist(FactoryGeometry.Meshes[i],Folder+"/Generated/Housing_"+i.ToString("D2")+".asset");
            if(pipeline is UniversalRenderPipelineAsset)
            {
                var data=demo.presentationCamera.GetUniversalAdditionalCameraData();
                data.renderPostProcessing=true;data.antialiasing=AntialiasingMode.SubpixelMorphologicalAntiAliasing;
                data.antialiasingQuality=AntialiasingQuality.High;
                demo.presentationCamera.allowHDR=true;
                var feedData=demo.inspectionCamera.GetUniversalAdditionalCameraData();
                feedData.antialiasing=AntialiasingMode.SubpixelMorphologicalAntiAliasing;
                feedData.antialiasingQuality=AntialiasingQuality.High;
                var v=new GameObject("Factory color grading").AddComponent<Volume>();v.isGlobal=true;
                var profile=ScriptableObject.CreateInstance<VolumeProfile>();
                var tone=profile.Add<Tonemapping>();tone.mode.Override(TonemappingMode.ACES);
                var color=profile.Add<ColorAdjustments>();color.postExposure.Override(.15f);color.contrast.Override(4);color.saturation.Override(-8);
                var bloom=profile.Add<Bloom>();bloom.intensity.Override(.07f);bloom.threshold.Override(1.5f);
                v.sharedProfile=Persist(profile,Folder+"/Generated/FactoryVolume.asset");
                foreach(var component in v.sharedProfile.components)
                    if(!AssetDatabase.Contains(component))AssetDatabase.AddObjectToAsset(component,v.sharedProfile);
            }
            EditorSceneManager.SaveScene(scene,ScenePath);
            var scenes=EditorBuildSettings.scenes.ToList();
            if(!scenes.Any(s=>s.path==ScenePath)) {scenes.Insert(0,new EditorBuildSettingsScene(ScenePath,true));EditorBuildSettings.scenes=scenes.ToArray();}
            AssetDatabase.SaveAssets();Selection.activeGameObject=demo.gameObject;
            if(SceneView.lastActiveSceneView)SceneView.lastActiveSceneView.LookAt(new Vector3(0,1.5f,2),Quaternion.Euler(28,-38,0),26);
            Debug.Log("ADDvance factory built and saved: "+ScenePath+". Press Play, then START in Game view. All AI decisions are simulated.");
        }
        static T Persist<T>(T generated,string path) where T : UnityEngine.Object
        {
            var previous=AssetDatabase.LoadAssetAtPath<UnityEngine.Object>(path);
            if(previous)
            {
                // Preserve GUIDs and existing scene references on repeat builds.
                EditorUtility.CopySerialized(generated,previous);
                EditorUtility.SetDirty(previous);
                if(generated is Material)
                {
                    foreach(var renderer in UnityEngine.Object.FindObjectsByType<Renderer>(FindObjectsInactive.Include,FindObjectsSortMode.None))
                        if(renderer.sharedMaterial==generated)renderer.sharedMaterial=(Material)previous;
                    var d=UnityEngine.Object.FindFirstObjectByType<FactoryDemo>();
                    if(d.passMaterial==generated)d.passMaterial=(Material)previous;
                    if(d.failMaterial==generated)d.failMaterial=(Material)previous;
                    if(d.recheckMaterial==generated)d.recheckMaterial=(Material)previous;
                    if(d.idleMaterial==generated)d.idleMaterial=(Material)previous;
                }
                if(generated is Mesh)
                    foreach(var filter in UnityEngine.Object.FindObjectsByType<MeshFilter>(FindObjectsInactive.Include,FindObjectsSortMode.None))
                        if(filter.sharedMesh==generated)filter.sharedMesh=(Mesh)previous;
                return (T)previous;
            }
            AssetDatabase.CreateAsset(generated,path);
            return generated;
        }
        [MenuItem("Tools/ADDvance/Open Factory Demo")]
        public static void Open()
        {
            if(EditorApplication.isPlayingOrWillChangePlaymode)return;
            if(!File.Exists(ScenePath)){Build();return;}
            if(EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())EditorSceneManager.OpenScene(ScenePath);
        }
        [MenuItem("Tools/ADDvance/Run Simulation Verification")]
        public static void Verify()
        {
            if(!EditorApplication.isPlaying) {Debug.LogWarning("Enter Play mode in the generated factory scene, then run verification.");return;}
            var d=UnityEngine.Object.FindFirstObjectByType<FactoryDemo>();
            if(!d)throw new Exception("FactoryDemo missing");
            try
            {
                d.ResetLine();d.UseVlm=true;d.StartLine();
                for(int i=0;i<20000&&d.SortedPass+d.SortedFail<10;i++)d.AdvanceSimulation(.05f);
                Require(d.Inspected==10,"10 inspections");Require(d.Failed==3,"3 missing-fuse failures");
                Require(d.Rechecked==2,"2 selective VLM reviews");Require(d.Rescued==1,"1 glare sample rescued");
                Require(d.SortedPass==7&&d.SortedFail==3,"7 pass / 3 reject routed");
                d.PauseLine();float clock=d.Clock;d.AdvanceSimulation(3);Require(d.Clock==clock,"Pause freezes simulation");
                d.ResetLine();Require(d.Inspected==0&&d.Sequence==0&&!d.Running,"Reset clears counters and stops");
                d.UseVlm=false;d.StartLine();
                for(int i=0;i<20000&&d.SortedPass+d.SortedFail<10;i++)d.AdvanceSimulation(.05f);
                Require(d.Inspected==10&&d.Rechecked==0,"VLM bypass");
                Require(d.SortedPass==6&&d.SortedFail==4,"uncertain samples safely rejected without VLM");
                File.WriteAllText(Folder+"/Verification.txt","PASS\nUnity "+Application.unityVersion+"\n"+DateTime.Now.ToString("s")+"\n10 samples: 7 PASS, 3 FAIL, 2 RECHECK, 1 rescued.\nVLM disabled: 6 PASS, 4 FAIL, 0 RECHECK.\nPause and Reset passed.\nScripted state-machine verification, not real AI or measured hardware performance.\n");
                Debug.Log("ADDvance VERIFICATION PASSED: inspection, VLM on/off, sorting, pause, reset.");
            }
            finally {d.ResetLine();d.UseVlm=true;}
        }
        static void Require(bool condition,string label) {if(!condition)throw new Exception("ADDvance verification failed: "+label);}
    }
}
