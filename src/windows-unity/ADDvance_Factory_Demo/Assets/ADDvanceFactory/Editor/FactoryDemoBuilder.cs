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
        const string BodyShopPath = Folder + "/Scenery/AutomotiveBodyShop.prefab";
        [MenuItem("Tools/ADDvance/Build Factory Demo")]
        public static void Build()
        {
            if(EditorApplication.isPlayingOrWillChangePlaymode) {Debug.LogWarning("Stop Play mode before building the factory.");return;}
            if(!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())return;
            Directory.CreateDirectory(Folder+"/Scenes");Directory.CreateDirectory(Folder+"/Generated");
            AssetDatabase.Refresh();
            var pipeline=GraphicsSettings.currentRenderPipeline;
            Debug.Log("ADDvance pipeline: "+(pipeline?pipeline.name+" / "+pipeline.GetType().Name:"Built-in"));
            if(File.Exists(ScenePath)&&!File.Exists(Folder+"/Scenes/ADDvance_Factory_Demo.before-expanded.unity"))File.Copy(ScenePath,Folder+"/Scenes/ADDvance_Factory_Demo.before-expanded.unity");
            var bodyShop = AssetDatabase.LoadAssetAtPath<GameObject>(BodyShopPath);
            if (!bodyShop) throw new FileNotFoundException("Automotive body shop prefab is missing.", BodyShopPath);
            var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
            var demo=FactoryGeometry.Build();
            PrefabUtility.InstantiatePrefab(bodyShop, demo.transform);
            for(int i=0;i<FactoryGeometry.Textures.Count;i++)
                Persist(FactoryGeometry.Textures[i],Folder+"/Generated/Surface_"+i+".asset");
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
                var color=profile.Add<ColorAdjustments>();color.postExposure.Override(.15f);color.contrast.Override(10);color.saturation.Override(-4);
                var bloom=profile.Add<Bloom>();bloom.intensity.Override(.035f);bloom.threshold.Override(1.5f);
                v.sharedProfile=Persist(profile,Folder+"/Generated/FactoryVolume.asset");
                foreach(var component in v.sharedProfile.components)
                    if(!AssetDatabase.Contains(component))AssetDatabase.AddObjectToAsset(component,v.sharedProfile);
            }
            var environment=demo.transform.Find("Static factory architecture");
            foreach(var renderer in environment.GetComponentsInChildren<MeshRenderer>())
                GameObjectUtility.SetStaticEditorFlags(renderer.gameObject,StaticEditorFlags.BatchingStatic|StaticEditorFlags.OccludeeStatic);
            EditorSceneManager.SaveScene(scene,ScenePath);
            var scenes=EditorBuildSettings.scenes.ToList();
            if(!scenes.Any(s=>s.path==ScenePath)) {scenes.Insert(0,new EditorBuildSettingsScene(ScenePath,true));EditorBuildSettings.scenes=scenes.ToArray();}
            AssetDatabase.SaveAssets();Selection.activeGameObject=demo.gameObject;
            if(SceneView.lastActiveSceneView)SceneView.lastActiveSceneView.LookAt(new Vector3(0,1.5f,2),Quaternion.Euler(40,-38,0),65);
            Debug.Log("ADDvance factory built and saved: "+ScenePath+". Press Play, then START in Game view. All AI decisions are simulated.");
        }
        static T Persist<T>(T generated,string path) where T : UnityEngine.Object
        {
            var previous=AssetDatabase.LoadAssetAtPath<UnityEngine.Object>(path);
            if(previous)
            {
                // Preserve GUIDs and existing scene references on repeat builds.
                if(generated is Mesh source && previous is Mesh target)
                {
                    // CopySerialized alone can leave the old native GPU buffer alive
                    // when a generated asset changes from a small housing to a hall sector.
                    target.Clear();target.indexFormat=source.indexFormat;
                    target.vertices=source.vertices;target.normals=source.normals;
                    target.uv=source.uv;target.triangles=source.triangles;target.RecalculateBounds();
                    target.name=source.name;
                }
                else EditorUtility.CopySerialized(generated,previous);
                EditorUtility.SetDirty(previous);
                if(generated is Texture)
                    foreach(var material in FactoryGeometry.Materials)if(material.mainTexture==generated)material.mainTexture=(Texture)previous;
                if(generated is Material)
                {
                    foreach(var renderer in UnityEngine.Object.FindObjectsByType<Renderer>(FindObjectsInactive.Include,FindObjectsSortMode.None))
                        if(renderer.sharedMaterial==generated)renderer.sharedMaterial=(Material)previous;
                    var d=UnityEngine.Object.FindFirstObjectByType<FactoryDemo>();
                    if(d.passMaterial==generated)d.passMaterial=(Material)previous;
                    if(d.failMaterial==generated)d.failMaterial=(Material)previous;
                    if(d.recheckMaterial==generated)d.recheckMaterial=(Material)previous;
                    if(d.idleMaterial==generated)d.idleMaterial=(Material)previous;
                    if(d.fuseMaterials!=null)for(int j=0;j<d.fuseMaterials.Length;j++)if(d.fuseMaterials[j]==generated)d.fuseMaterials[j]=(Material)previous;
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
                string result=FactoryFlowVerification.Run();
                foreach(bool vlm in new[]{true,false})
                {
                    d.ResetLine();d.UseVlm=vlm;d.Flow.FeedLimit=10;d.StartLine();
                    for(int i=0;i<20000&&d.SortedPass+d.SortedFail<10;i++){d.AdvanceSimulation(.05f);d.Flow.Validate();}
                    Require(d.Inspected==10&&d.SortedPass==(vlm?7:6)&&d.SortedFail==(vlm?3:4),"rendered agents / transport");
                    Require(d.Rechecked==(vlm?2:0),"selective VLM");
                    d.PauseLine();float clock=d.Clock;d.AdvanceSimulation(3);Require(d.Clock==clock,"Pause");
                }
                File.WriteAllText(Folder+"/Verification.txt",result+"\nUnity "+Application.unityVersion+"\n"+DateTime.UtcNow.ToString("O"));
                Debug.Log("ADDvance VERIFICATION "+result);
            }
            finally {d.ResetLine();d.UseVlm=true;}
        }
        static void Require(bool condition,string label) {if(!condition)throw new Exception("ADDvance verification failed: "+label);}
    }
}
