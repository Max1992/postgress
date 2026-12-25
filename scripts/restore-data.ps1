param(
    [Parameter(Mandatory=$true)] [string]$ServerName,
    [Parameter(Mandatory=$true)] [string]$DatabaseName,
    [Parameter(Mandatory=$true)] [string]$UserName,
    [Parameter(Mandatory=$true)] [string]$Password,
    [string]$SourceDir = (Get-Location).Path
)

$SourceDir = (Resolve-Path $SourceDir).Path
$Password = [uri]::EscapeDataString($Password)
$ConnectionString = "postgresql://${UserName}:${Password}@${ServerName}:5432/${DatabaseName}"

docker run --rm -v "${SourceDir}:/out" pg-ext restore-data $ConnectionString "/out/tables.txt" "/out/data"
