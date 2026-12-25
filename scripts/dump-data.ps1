param(
    [Parameter(Mandatory=$true)] [string]$ServerName,
    [Parameter(Mandatory=$true)] [string]$DatabaseName,
    [Parameter(Mandatory=$true)] [string]$UserName,
    [Parameter(Mandatory=$true)] [string]$Password,
    [string]$TargetDir = (Get-Location).Path,
    [string]$TablesFile = "tables.txt"
)

New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
$TargetDir = (Resolve-Path $TargetDir).Path

$FullTablesFile = (Resolve-Path $TablesFile).Path
$TablesDir = Split-Path -Path $FullTablesFile -Parent
$TablesLeaf = Split-Path -Path $FullTablesFile -Leaf

$Password = [uri]::EscapeDataString($Password)
$ConnectionString = "postgresql://${UserName}:${Password}@${ServerName}:5432/${DatabaseName}"

docker run --rm -v "${TargetDir}:/out" -v "${TablesDir}:/cfg:ro" pg-ext dump-data $ConnectionString "/cfg/$TablesLeaf" "/out"
