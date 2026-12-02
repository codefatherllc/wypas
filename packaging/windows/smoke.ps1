param(
    [Parameter(Mandatory)][string]$Scratch,
    [ValidateSet('install', 'long-profile', 'uninstall')][string]$Phase = 'install',
    [string]$Installer
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\ci-tools.ps1"
. "$PSScriptRoot\launcher.ps1"

$scratchDir = (New-Item -ItemType Directory -Force -Path $Scratch).FullName
$roaming = [Environment]::GetFolderPath('ApplicationData')
$local = [Environment]::GetFolderPath('LocalApplicationData')
$programs = [Environment]::GetFolderPath('Programs')
$desktop = [Environment]::GetFolderPath('DesktopDirectory')

$classicExe = Join-Path $roaming 'Wypas\wypas.exe'
$classicState = Join-Path $local 'Wypas'
$marker = Join-Path $classicState 'cr-coexistence-test.txt'
$classicHashFile = Join-Path $scratchDir 'classic.sha256'
$installed = Join-Path $local 'Programs\Wypas Client'
if ($Phase -eq 'install') {
    $installerPath = (Resolve-Path -LiteralPath $Installer).Path
    # Exercise coexistence with a real classic install and an example of its player data.
    $classicSetup = Join-Path $scratchDir 'classic-setup.exe'
    Get-VerifiedDownload 'https://github.com/codefatherllc/wypas/releases/download/v0.3.22/wypas-setup.exe' $classicSetup 'c7fd0cd5ec626480aa66fd3a27a33976cb415f9f3273b0bd669e60ac29d8c49a'
    Invoke-SilentSetup $classicSetup '/CURRENTUSER' (Join-Path $scratchDir 'classic-install.log')
    Set-Content -LiteralPath $classicHashFile -Value (Get-FileHash -LiteralPath $classicExe).Hash -NoNewline
    New-Item -ItemType Directory -Force -Path $classicState | Out-Null
    Set-Content -LiteralPath $marker -Value 'classic player data' -NoNewline
    Invoke-SilentSetup $installerPath '' (Join-Path $scratchDir 'install.log')

    $obsoleteFiles = @(
        (Join-Path $installed 'bin\obsolete-release-file.test')
        (Join-Path $installed 'runtime\obsolete-release-file.test')
    )
    foreach ($path in $obsoleteFiles) { Set-Content -LiteralPath $path -Value 'obsolete' }
    Invoke-SilentSetup $installerPath '' (Join-Path $scratchDir 'reinstall.log')
    foreach ($path in $obsoleteFiles) {
        if (Test-Path -LiteralPath $path) { throw "Reinstall left $path behind" }
    }
    Write-Output 'Reinstall removed stale program and runtime files.'
}

$client = Join-Path $installed 'bin\wypas-client.exe'
$settings = Get-ClientLaunchSettings $installed
$links = @(
    (Join-Path $programs 'Wypas Client\Wypas Client.lnk')
    (Join-Path $desktop 'Wypas Client.lnk')
)
$scheme = "HKCU:\Software\Classes\$($settings.Scheme)"
if ($Phase -eq 'uninstall') {
    $uninstaller = @(Get-ChildItem -LiteralPath $installed -Filter 'unins*.exe')
    if ($uninstaller.Count -ne 1) { throw 'Expected one new-client uninstaller' }
    Invoke-SilentSetup $uninstaller[0].FullName '' (Join-Path $scratchDir 'uninstall.log')
    foreach ($path in @($client, $scheme) + $links) {
        if (Test-Path -LiteralPath $path) { throw "Uninstall left $path behind" }
    }
    $classicHash = Get-Content -Raw -LiteralPath $classicHashFile
    if ((Get-FileHash -LiteralPath $classicExe).Hash -cne $classicHash -or
        (Get-Content -Raw -LiteralPath $marker) -cne 'classic player data') {
        throw 'Installing or uninstalling the new client changed the classic install or player data'
    }
    Write-Output 'New install and uninstall preserved the classic executable and player-data marker.'
    return
}

$replayCommand = $settings.Command.Replace('%BUNDLE%', "$installed\").Replace('%*', '"%1"')
$shortcutArgs = $replayCommand.Substring($client.Length + 3).Replace(' "%1"', '')
$shell = New-Object -ComObject WScript.Shell
foreach ($link in $links) {
    if (!(Test-Path -LiteralPath $link -PathType Leaf)) { throw "Shortcut missing: $link" }
    $shortcut = $shell.CreateShortcut($link)
    if ($shortcut.TargetPath -ine $client -or $shortcut.WorkingDirectory -ine $installed -or
        $shortcut.Arguments -cne $shortcutArgs) {
        throw "Shortcut target, working directory, or arguments differ from launch.cmd: $link"
    }
}

$command = Get-Item -LiteralPath "$scheme\shell\open\command"
$registration = Get-Item -LiteralPath $scheme
if ($command.GetValue('') -cne $replayCommand -or 'URL Protocol' -notin $registration.GetValueNames()) {
    throw 'The per-user replay command does not match launch.cmd'
}

$copy = Join-Path $scratchDir 'bin'
if ($Phase -eq 'install') {
    # Hosted Windows uses software OpenGL. Leave the installed files and launch arguments intact.
    $mesaArchive = Join-Path $scratchDir 'mesa.7z'
    $mesaDir = Join-Path $scratchDir 'mesa'
    Get-VerifiedDownload 'https://github.com/pal1000/mesa-dist-win/releases/download/25.3.6/mesa3d-25.3.6-release-msvc.7z' $mesaArchive 'ca56d92bb2254a9a25557c95cfe27f02071a77b26daff4cbf9bc125ed3347fb5'
    & "$env:ProgramFiles\7-Zip\7z.exe" x -y "-o$mesaDir" $mesaArchive x64/opengl32.dll x64/libgallium_wgl.dll
    if ($LASTEXITCODE -ne 0) { throw 'Mesa extraction failed' }
    Copy-Item -LiteralPath "$installed\bin" -Destination $copy -Recurse
    Copy-Item -LiteralPath "$mesaDir\x64\opengl32.dll", "$mesaDir\x64\libgallium_wgl.dll" -Destination $copy
}

$env:GALLIUM_DRIVER = 'llvmpipe'
$env:WYPAS_SHORTCUT_ARGS = $shortcut.Arguments
$env:WYPAS_SHORTCUT_CWD = $shortcut.WorkingDirectory
$start = 'start'
$options = @()
if ($Phase -eq 'long-profile') {
    $start = 'long-start'
    $options += '--windows-long-profile'
}
$startDir = Join-Path $scratchDir $start
python "$PSScriptRoot\..\smoke.py" windows "$copy\wypas-client.exe" $startDir @options
if ($LASTEXITCODE -ne 0) { throw 'Installed client failed its start check' }
if (!(Select-String -Quiet -SimpleMatch 'llvmpipe' -LiteralPath "$startDir\client.log")) {
    throw 'The client did not report the software OpenGL renderer'
}
