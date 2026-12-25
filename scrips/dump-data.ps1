param(
    [Parameter(Mandatory=$true)] [string]$ServerName,
    [Parameter(Mandatory=$true)] [string]$DatabaseName,
    [Parameter(Mandatory=$true)] [string]$UserName,
    [Parameter(Mandatory=$true)] [string]$Password,
    [string]$TargetDir = (Get-Location).Path
)

$TargetDir = (Resolve-Path $TargetDir).Path
$Password = [uri]::EscapeDataString($Password)
$ConnectionString = "postgresql://${UserName}:${Password}@${ServerName}:5432/${DatabaseName}"

docker run --rm -v "${TargetDir}:/out" pg-ext dump-data $ConnectionString "/out/tables.txt" "/out/data"
