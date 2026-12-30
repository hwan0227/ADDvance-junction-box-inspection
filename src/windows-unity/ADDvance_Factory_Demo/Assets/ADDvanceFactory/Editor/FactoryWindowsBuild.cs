using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace ADDvance.Editor
{
    public static class FactoryWindowsBuild
    {
        [MenuItem("Tools/ADDvance/Rebuild Visual Presentation and Windows")]
        public static void BuildVisualPresentation()
        {
            if(EditorApplication.isPlayingOrWillChangePlaymode){Debug.LogWarning("Stop Play first.");return;}
            FactoryDemoBuilder.Build();
            FactoryPresentationValidation.ValidateScene();
            Debug.Log(FactoryFlowVerification.Run());
            Build();
        }
        [MenuItem("Tools/ADDvance/Build Windows Presentation")]
        public static void Build()
        {
            if(EditorApplication.isPlayingOrWillChangePlaymode){Debug.LogWarning("Stop Play before building Windows presentation.");return;}
            if(!UnityEditor.SceneManagement.EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())return;
            FactoryPresentationValidation.ValidateScene();
            Directory.CreateDirectory("Builds/WindowsExpanded");
            var report=BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes=new[]{FactoryDemoBuilder.ScenePath},
                locationPathName="Builds/WindowsExpanded/ADDvance_Factory_Demo.exe",
                target=BuildTarget.StandaloneWindows64,
                options=BuildOptions.None
            });
            var s=report.summary;
            File.WriteAllText("Builds/WindowsExpanded/build-report.txt",
                "Result: "+s.result+"\nUnity: "+Application.unityVersion+"\nUTC: "+DateTime.UtcNow.ToString("O")+
                "\nScene: "+FactoryDemoBuilder.ScenePath+"\nTarget: Windows x64\nErrors: "+s.totalErrors+
                "\nWarnings: "+s.totalWarnings+"\nDuration: "+s.totalTime+"\nBytes: "+s.totalSize+"\n");
            if(s.result!=BuildResult.Succeeded)throw new Exception("Windows build failed: "+s.result+". See build-report.txt and Console.");
            Debug.Log("ADDvance WINDOWS BUILD PASSED: Builds/WindowsExpanded/ADDvance_Factory_Demo.exe");
        }
    }
}
