param(
    [Parameter(Mandatory=$true)] [string]$ServerName,
    [Parameter(Mandatory=$true)] [string]$DatabaseName,
    [Parameter(Mandatory=$true)] [string]$UserName,
    [Parameter(Mandatory=$true)] [string]$Password,
    [Parameter(Mandatory=$true)] [ValidateSet("--from-folder", "--from-db")] [string]$Direction,
    [string]$OutFile = ".\migrate.sql",
    [string]$SourceDir = (Get-Location).Path
)

$SourceDir = (Resolve-Path $SourceDir).Path
$OutDir = Split-Path -Path $OutFile -Parent
$OutLeaf = Split-Path -Path $OutFile -Leaf

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path

$Password = [uri]::EscapeDataString($Password)
$ConnectionString = "postgresql://${UserName}:${Password}@${ServerName}:5432/${DatabaseName}"

docker run --rm -v "${SourceDir}:/out" -v "${OutDir}:/mig" pg-ext diff $ConnectionString $Direction "/mig/$OutLeaf" "/out"
