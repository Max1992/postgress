param(
    [Parameter(Mandatory=$true)] [string]$ServerName,
    [Parameter(Mandatory=$true)] [string]$DatabaseName,
    [Parameter(Mandatory=$true)] [string]$UserName,
    [Parameter(Mandatory=$true)] [string]$Password,
    [string]$OutputDir = (Get-Location).Path
)

New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$OutputDir = (Resolve-Path $OutputDir).Path
$Password = [uri]::EscapeDataString($Password)
$ConnectionString = "postgresql://${UserName}:${Password}@${ServerName}:5432/${DatabaseName}"

docker run --rm -v "${OutputDir}:/out" pg-ext dump $ConnectionString "/out/$DatabaseName"
