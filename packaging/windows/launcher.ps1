function Get-ClientLaunchSettings {
    param([string]$Bundle)

    $manifest = Get-Content -Raw -LiteralPath (Join-Path $Bundle 'bundle-manifest.json') | ConvertFrom-Json
    $scheme = $manifest.environment.replayScheme
    if ($scheme -cnotmatch '^[a-z][a-z0-9+.-]*$') {
        throw 'Bundle manifest is missing a valid replay scheme'
    }

    $expectedOrigin = 'https://wypas.eu/appearances/v1'
    $expectedCatalog = 'https://wypas.eu/creator/api/appearance-catalog'
    if ($manifest.appearanceContent.contentOrigin -cne $expectedOrigin -or
        $manifest.appearanceContent.catalog -cne $expectedCatalog) {
        throw 'Bundle is missing the production appearance endpoints'
    }

    $command = '"%BUNDLE%bin\wypas-client.exe" "--asset-root=%BUNDLE%runtime" %* "--appearance-content-origin={0}" "--appearance-catalog={1}"' -f $expectedOrigin, $expectedCatalog
    $launcher = @(Get-Content -LiteralPath (Join-Path $Bundle 'launch.cmd') |
        Where-Object { $_.StartsWith('"%BUNDLE%bin\wypas-client.exe"') })
    if ($launcher.Count -ne 1 -or $launcher[0] -cne $command) {
        throw 'launch.cmd changed. Update the installer shortcut and replay arguments to match.'
    }
    [pscustomobject]@{
        Scheme = $scheme
        ContentOrigin = $expectedOrigin
        Catalog = $expectedCatalog
        Command = $command
    }
}
