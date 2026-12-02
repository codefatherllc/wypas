function Get-VerifiedDownload {
    param([string]$Url, [string]$Destination, [string]$Sha256)

    curl.exe --fail --silent --show-error --location --retry 2 --proto '=https' --proto-redir '=https' --output $Destination $Url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $Url" }
    if ((Get-FileHash -LiteralPath $Destination -Algorithm SHA256).Hash -ine $Sha256) {
        throw "SHA-256 mismatch: $Destination"
    }
}

function Invoke-SilentSetup {
    param([string]$Path, [string]$Arguments = '', [string]$Log = '')

    $command = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- $Arguments"
    if ($Log) { $command += ' /LOG="' + $Log + '"' }
    $process = Start-Process -FilePath $Path -ArgumentList $command -PassThru -Wait
    if ($process.ExitCode -ne 0) {
        if ($Log -and (Test-Path -LiteralPath $Log)) { Get-Content -LiteralPath $Log -Tail 100 }
        throw "Setup failed with exit code $($process.ExitCode): $Path"
    }
}
