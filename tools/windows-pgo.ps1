$ErrorActionPreference = 'Stop'
$root = (Get-Location).Path
$recipe = Join-Path $PSScriptRoot 'windows-pgo.cmake'
$profileDirectory = New-Item -ItemType Directory -Force (Join-Path $root 'build/pgo')
$env:NXEMUP_PGO_PROFILE = Join-Path $profileDirectory.FullName 'nxemu.pgd'
$env:VCPROFILE_PATH = $profileDirectory.FullName
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$installation = & $vswhere -latest -version '[17.0,18.0)' -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $installation) { throw 'Visual Studio 2022 C++ tools were not found' }
& (Join-Path $installation 'Common7/Tools/Launch-VsDevShell.ps1') -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Host
$exe = Join-Path $root 'bin/x64/Release/nxemu.exe'
$arguments = @(
    '-DCMAKE_CONFIGURATION_TYPES=Release',
    '-DNXEMU_USE_SCCACHE=OFF',
    '-DNXEMU_USE_CCACHE=ON',
    '-DNXEMU_BUILD_UI_SETTINGS_TESTS=ON',
    "-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=$recipe"
)

if (-not ((Test-Path $env:NXEMUP_PGO_PROFILE) -and (Get-ChildItem $profileDirectory -Filter '*.pgc'))) {
    $env:NXEMUP_PGO_MODE = 'GENPROFILE'
    ./src/script/build_windows.ps1 Release -CMakeArguments $arguments
    # Train the executable on its startup/argument paths using no game or firmware.
    foreach ($options in @('--help', '--version')) {
        $process = Start-Process -FilePath $exe -ArgumentList $options -PassThru -NoNewWindow
        if (-not $process.WaitForExit(30000)) {
            $process.Kill()
            throw "PGO training did not exit for $options"
        }
        if ($process.ExitCode -ne 0) { throw "PGO training failed for $options" }
    }
    if (-not (Get-ChildItem $profileDirectory -Filter '*.pgc')) {
        throw 'No runtime PGO counters were collected'
    }
} else {
    Write-Output 'Reusing PGO counters for the same sources and toolchain.'
}

$env:NXEMUP_PGO_MODE = 'USEPROFILE'
./src/script/build_windows.ps1 Release -CMakeArguments $arguments
if (-not (Test-Path $env:NXEMUP_PGO_PROFILE)) { throw 'PGO profile is missing' }
