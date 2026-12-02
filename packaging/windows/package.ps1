param(
    [Parameter(Mandatory)][string]$Tag,
    [string]$BundleDirectory = '.',
    [string]$OutputDirectory = 'output',
    [string]$Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\launcher.ps1"

$source = (Resolve-Path -LiteralPath $BundleDirectory).Path
$output = [IO.Path]::GetFullPath($OutputDirectory, (Get-Location).Path)
$work = Join-Path ([IO.Path]::GetTempPath()) "wypas-install-$([guid]::NewGuid())"
$root = "wypas-client-$Tag-windows-x86_64"
try {
    python "$PSScriptRoot\..\bundle.py" unpack windows $Tag $source $work
    if ($LASTEXITCODE -ne 0) { throw 'Bundle verification failed' }

    $bundle = Join-Path $work $root
    $settings = Get-ClientLaunchSettings $bundle
    $numericVersion = $Tag.Substring(1).Split('-')[0]
    New-Item -ItemType Directory -Force -Path $output | Out-Null
    & $Iscc "/DAppVersion=$Tag" "/DNumericVersion=$numericVersion" "/DBundleDir=$bundle" `
        "/DReplayScheme=$($settings.Scheme)" "/DContentOrigin=$($settings.ContentOrigin)" `
        "/DCatalog=$($settings.Catalog)" "/O$output" "$PSScriptRoot\setup.iss"
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed' }
    Copy-Item -LiteralPath (Join-Path $source "$root.zip") -Destination "$output\wypas-client-windows-x86_64.zip"
} finally {
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
}
