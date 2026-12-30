using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace ADDvance.Editor
{
    public static class FactoryPortableWindowsBuild
    {
        public static void BuildFromCommandLine()
        {
            if (!BuildPipeline.IsBuildTargetSupported(BuildTargetGroup.Standalone, BuildTarget.StandaloneWindows64))
                throw new InvalidOperationException("Unity 6000.6.7f1 needs Windows Build Support to export this player.");

            string[] args = Environment.GetCommandLineArgs();
            int index = Array.IndexOf(args, "-addvanceOutput");
            if (index < 0 || index + 1 >= args.Length)
                throw new ArgumentException("Pass -addvanceOutput followed by a new build folder.");
            string folder = Path.GetFullPath(args[index + 1]);
            Directory.CreateDirectory(folder);
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { FactoryDemoBuilder.ScenePath },
                locationPathName = Path.Combine(folder, "ADDvance_Factory_Demo.exe"),
                target = BuildTarget.StandaloneWindows64,
                options = BuildOptions.None
            });
            if (report.summary.result != BuildResult.Succeeded)
                throw new InvalidOperationException("Windows build finished with " + report.summary.result);
            File.WriteAllText(Path.Combine(folder, "build-report.txt"),
                $"Result: {report.summary.result}\nUnity: {Application.unityVersion}\n" +
                $"Errors: {report.summary.totalErrors}\nWarnings: {report.summary.totalWarnings}\n");
        }
    }
}
