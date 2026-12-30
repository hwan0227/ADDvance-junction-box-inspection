param([string] $UnityEditor)
$ErrorActionPreference = 'Stop'
$Project = $PSScriptRoot
if (-not $UnityEditor) {
    $UnityEditor = Join-Path $env:ProgramFiles 'Unity\Hub\Editor\6000.6.7f1\Editor\Unity.exe'
}
if (-not (Test-Path -LiteralPath $UnityEditor -PathType Leaf)) {
    throw 'Unity 6000.6.7f1 not found. Install via Hub or pass -UnityEditor C:\Path\To\Unity.exe.'
}
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$Builds = Join-Path $Project 'Builds'
$Folder = Join-Path $Builds "ADDvance_Windows_$Stamp"
$BuildLog = Join-Path $Builds "UnityBuild_$Stamp.log"
$Archive = "$Folder.zip"
New-Item -ItemType Directory -Path $Builds -Force | Out-Null
$UnityArgs = @(
    '-batchmode', '-nographics', '-quit',
    '-projectPath', ('"{0}"' -f $Project),
    '-buildTarget', 'Win64',
    '-executeMethod', 'ADDvance.Editor.FactoryPortableWindowsBuild.BuildFromCommandLine',
    '-addvanceOutput', ('"{0}"' -f $Folder),
    '-logFile', ('"{0}"' -f $BuildLog)
)
$Process = Start-Process -FilePath $UnityEditor -ArgumentList $UnityArgs -Wait -PassThru
if ($Process.ExitCode -ne 0 -or
    -not (Test-Path -LiteralPath (Join-Path $Folder 'ADDvance_Factory_Demo.exe')) -or
    -not (Test-Path -LiteralPath (Join-Path $Folder 'ADDvance_Factory_Demo_Data') -PathType Container) -or
    -not (Test-Path -LiteralPath (Join-Path $Folder 'UnityPlayer.dll'))) {
    throw "Unity did not produce a complete build. Check $BuildLog."
}
$BuildIntegration = Join-Path $Folder 'Integration'
New-Item -ItemType Directory -Path $BuildIntegration | Out-Null
Copy-Item -LiteralPath (Join-Path $Project 'Integration\Fetch-MIC-Result.ps1') -Destination $BuildIntegration
Copy-Item -LiteralPath (Join-Path $Project 'Integration\Start-Live-Inspection.cmd') -Destination $BuildIntegration
Copy-Item -LiteralPath (Join-Path $Project 'Integration\live_inspection.py') -Destination $BuildIntegration
Copy-Item -LiteralPath (Join-Path $Project 'Integration\Examples') -Destination $BuildIntegration -Recurse
Copy-Item -LiteralPath (Join-Path $Project 'README_MIC_Integration.ko.md') -Destination $Folder
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($Folder, $Archive, [IO.Compression.CompressionLevel]::Optimal, $true)
Write-Output $Archive
